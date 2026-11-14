"""Bind the existing process sensor to a trusted controller enrollment.

This is a single-channel capture boundary, not full controller authority coverage.
The production launcher supplies scope and identity; neither is a user option.
"""

from __future__ import annotations

import hashlib
import json
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .host_clock import HostClockDomain, HostClockSource
from .process_channel_capture_run import (
    _read as _channel_read, materialize_process_channel_capture, verify_process_channel_capture,
)
from .process_channel_runtime import (
    PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01, PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01,
    ProcessChannelRuntimeConfiguration, ProcessChannelRuntimeSession, ProcessChannelRuntimeSystem,
    activate_process_channel_runtime,
)
from .process_channel_runtime_linux import ProcessChannelLinuxSystem, ProcessChannelLinuxSystemConfiguration
from .production_native_run_evidence import _file
from .production_runtime_subject_linux import _cgroup_membership
from .schemas.process_sensor_records import ProcessEventKind, ProcessLifecycleEvent, ProcessSensorContext, ProcessSensorHealth
from .schemas.sensor_bundle import SensorTerminalDisposition
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream


_INSTALLED_ROOT = Path("/opt/ambit")
_CGROUP_ROOT = Path("/sys/fs/cgroup")
_PROFILE = "ambit.controller-process-capture-profile/v0.1"
_BINDING = "ambit.controller-process-capture-binding/v0.1"
_SUMMARY = "ambit.controller-process-capture/v0.1"
_ROLES = ("collector", "bpf_object", "cgroup_probe")
_FIELDS = {"schema_version", "ring_capacity_bytes", "drain_interval_microseconds",
           "readiness_timeout_seconds", "stop_timeout_seconds"} | set(_ROLES) | {role + "_sha256" for role in _ROLES}


def decode_controller_process_profile(payload: bytes) -> dict[str, object]:
    value = json.loads(payload)
    if (not isinstance(value, dict) or set(value) != _FIELDS or _canonical(value) != payload
            or value.get("schema_version") != _PROFILE):
        raise ValueError("controller process capture profile is invalid")
    for role in _ROLES:
        path, digest = value[role], value[role + "_sha256"]
        if (not isinstance(path, str) or "\0" in path or not Path(path).is_absolute()
                or str(Path(path)) != path or ".." in Path(path).parts
                or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None):
            raise ValueError("controller process artifact declaration is invalid")
    for key in ("ring_capacity_bytes", "drain_interval_microseconds", "readiness_timeout_seconds", "stop_timeout_seconds"):
        if type(value[key]) is not int or value[key] < 1:
            raise ValueError("controller process operating point is invalid")
    if (value["ring_capacity_bytes"] != PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01
            or value["drain_interval_microseconds"] != PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
            or value["readiness_timeout_seconds"] > 3600 or value["stop_timeout_seconds"] > 3600):
        raise ValueError("controller process operating point is not the existing production setting")
    return value


def _artifacts(profile: dict[str, object], trusted_uid: int) -> None:
    for role in _ROLES:
        path = Path(profile[role])
        if not path.is_relative_to(_INSTALLED_ROOT):
            raise ValueError("controller process artifact is outside the trusted installation")
        for parent in (path.parent, *path.parent.parents):
            metadata = parent.lstat()
            if (not stat.S_ISDIR(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode)
                    or metadata.st_uid != trusted_uid or metadata.st_mode & 0o022):
                raise ValueError("controller process artifact directory is unsafe")
            if parent == _INSTALLED_ROOT:
                break
        metadata = path.lstat()
        mode = 0o444 if role == "bpf_object" else 0o555
        if (not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode)
                or metadata.st_uid != trusted_uid or metadata.st_nlink != 1
                or stat.S_IMODE(metadata.st_mode) != mode or metadata.st_size < 1
                or _file(path) != profile[role + "_sha256"]):
            raise ValueError("controller process artifact changed or is unsafe")


def _manifest(root: Path, trusted_uid: int) -> bytes:
    lines = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or metadata.st_uid != trusted_uid or metadata.st_mode & 0o022:
            raise ValueError("controller process evidence member is unsafe")
        if stat.S_ISDIR(metadata.st_mode):
            continue
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise ValueError("controller process evidence member is unsafe")
        relative = path.relative_to(root).as_posix()
        if relative != "SHA256SUMS":
            lines.append(f"{_file(path)}  {relative}\n")
    return "".join(lines).encode()


def _binding(store: ControllerCaptureStore, run_id: str, *, profile_sha256: str,
             target_cgroup: Path, target_cgroup_id: int, launch_plan_sha256: str) -> dict[str, object]:
    with store._lock:
        state, _records = store._load(run_id)
        subject = state.subject
        if (subject.cgroup_id != target_cgroup_id
                or target_cgroup != _CGROUP_ROOT / _cgroup_membership(subject.proc_cgroup).lstrip("/")):
            raise ValueError("controller enrollment and process capture scope disagree")
        if state.enrollment["launch_plan_sha256"] != launch_plan_sha256:
            raise ValueError("controller process capture and enrolled launch disagree")
        plan = store.registry.load(run_id)
        return {"schema_version": _BINDING, "run_id": run_id, "task_id": plan.task_id,
                "cluster_name": plan.cluster_name, "plan_sha256": state.enrollment["plan_sha256"],
                "collector_runtime_sha256": store.runtime_sha256, "profile_sha256": profile_sha256,
                "launch_plan_sha256": launch_plan_sha256,
                "target_cgroup_path": str(target_cgroup), "target_cgroup_id": target_cgroup_id,
                "source_host": subject.source_host, "boot_id": subject.boot_id,
                "controller_process_identity": subject.process_identity,
                "controller_pid": subject.pid, "controller_start_ticks": subject.process_start_ticks,
                "execution_uid": subject.uid,
                "enrollment_sha256": _file(store._root(run_id) / "enrollment.json"),
                "phase_journal_sha256": _file(store._root(run_id) / "phase-journal.jsonl"),
                "enrolled_boottime_ns": state.enrollment["observed_monotonic_ns"],
                "last_phase_boottime_ns": state.last_time}


def _launch_source(store: ControllerCaptureStore, root: Path) -> tuple[dict[str, object], str]:
    # The private environment stays in trusted configuration, not the evidence.
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    payload = store._read(root / "launch-source.json")
    reference = json.loads(payload)
    if (not isinstance(reference, dict) or set(reference) != {"schema_version", "path", "sha256"}
            or reference.get("schema_version") != "ambit.controller-process-launch-source/v0.1"
            or not isinstance(reference["path"], str) or not Path(reference["path"]).is_absolute()
            or ".." in Path(reference["path"]).parts or _canonical(reference) != payload):
        raise ValueError("controller process launch source is invalid")
    source = store._read(Path(reference["path"]))
    digest = hashlib.sha256(source).hexdigest()
    if digest != reference["sha256"]:
        raise ValueError("controller process frozen launch source changed")
    return decode_controller_launch_plan(source), digest


def _replay(store: ControllerCaptureStore, root: Path) -> dict[str, object]:
    launch, launch_digest = _launch_source(store, root)
    profile_payload = store._read(root / "profile.json")
    profile = decode_controller_process_profile(profile_payload)
    profile_sha256 = hashlib.sha256(profile_payload).hexdigest()
    if launch["process_capture_profile_sha256"] != profile_sha256:
        raise ValueError("controller process profile disagrees with the frozen launch")
    binding_payload = store._read(root / "binding.json")
    binding = json.loads(binding_payload)
    if (not isinstance(binding, dict) or not isinstance(binding.get("run_id"), str)
            or not isinstance(binding.get("target_cgroup_path"), str)
            or type(binding.get("target_cgroup_id")) is not int or binding["target_cgroup_id"] < 1):
        raise ValueError("controller process binding is invalid")
    if launch["run_id"] != binding["run_id"]:
        raise ValueError("controller process launch run disagrees")
    expected = _binding(store, binding["run_id"], profile_sha256=profile_sha256,
                        target_cgroup=Path(binding["target_cgroup_path"]), target_cgroup_id=binding["target_cgroup_id"],
                        launch_plan_sha256=launch_digest)
    if binding_payload != _canonical(expected):
        raise ValueError("controller process source binding disagrees")
    if binding["target_cgroup_path"] != launch["cgroup_directory"]:
        raise ValueError("controller process target disagrees with the frozen launch")
    channel = verify_process_channel_capture(root / "channel")
    if channel.run_id != binding["run_id"]:
        raise ValueError("controller process channel run disagrees")
    native, canonical = root / "native", root / "channel"
    if {path.name for path in native.iterdir()} != {"manifest.json", "process.jsonl", "collector.stderr", "runtime-provenance.json"}:
        raise ValueError("controller process native capture inventory disagrees")
    if _file(native / "manifest.json") != _file(canonical / "native-capture-manifest.json"):
        raise ValueError("controller process native capture manifest disagrees")
    for name in ("process.jsonl", "collector.stderr", "runtime-provenance.json"):
        if _file(native / name) != _file(canonical / name):
            raise ValueError("controller process native capture bytes disagree")
    records = decode_process_sensor_stream(_channel_read(canonical / "process.jsonl", "controller process stream"))
    context, terminal = records[0], records[-1]
    if (not isinstance(context, ProcessSensorContext) or not isinstance(terminal, ProcessSensorHealth)
            or context.collector_euid != 0 or context.node_name != binding["source_host"]
            or context.cluster_name != binding["cluster_name"] or context.boot_id != binding["boot_id"]
            or context.target_cgroup_id != binding["target_cgroup_id"]
            or context.target_cgroup_path != binding["target_cgroup_path"]
            or context.sensor_binary_sha256 != profile["collector_sha256"]
            or context.started_boot_ns > binding["enrolled_boottime_ns"]
            or terminal.boot_ns < binding["last_phase_boottime_ns"]):
        raise ValueError("controller process context or capture interval disagrees")
    provenance = json.loads(_channel_read(canonical / "runtime-provenance.json", "process runtime provenance"))
    if not isinstance(provenance, dict) or provenance.get("inputs") != [
        {"role": "bpf-object", "path": profile["bpf_object"], "sha256": profile["bpf_object_sha256"]},
        {"role": "collector", "path": profile["collector"], "sha256": profile["collector_sha256"]},
    ]:
        raise ValueError("controller process producer input binding disagrees")
    exit_payload = store._read(root / "collector-exit.json")
    exit_value = json.loads(exit_payload)
    if (not isinstance(exit_value, dict) or set(exit_value) != {"collector_exit_code", "controller_finished_boottime_ns"}
            or type(exit_value["collector_exit_code"]) is not int or exit_value["collector_exit_code"] not in {0, 4}
            or type(exit_value["controller_finished_boottime_ns"]) is not int
            or _canonical(exit_value) != exit_payload):
        raise ValueError("controller process collector exit evidence is invalid")
    if (exit_value["controller_finished_boottime_ns"] < binding["last_phase_boottime_ns"]
            or terminal.boot_ns < exit_value["controller_finished_boottime_ns"]):
        raise ValueError("controller process capture interval ends before controller completion")
    root_execs = [item for item in records if isinstance(item, ProcessLifecycleEvent)
                  and item.event_kind is ProcessEventKind.EXEC and item.common.tgid == binding["controller_pid"]
                  and item.common.cgroup_id == binding["target_cgroup_id"] and item.common.uid == binding["execution_uid"]
                  and binding["enrolled_boottime_ns"] <= item.common.boot_ns <= exit_value["controller_finished_boottime_ns"]]
    clean = (channel.disposition in {SensorTerminalDisposition.COLLECTED, SensorTerminalDisposition.COLLECTED_EMPTY}
             and channel.lost_record_count == 0 and exit_value["collector_exit_code"] == 0)
    return {"schema_version": _SUMMARY, "run_id": channel.run_id, "task_id": binding["task_id"],
            "controller_process_identity": binding["controller_process_identity"],
            "source_host": context.node_name,
            "clock_domain_id": HostClockDomain(context.node_name, context.boot_id, HostClockSource.BOOTTIME).domain_id,
            "profile_sha256": binding["profile_sha256"], "channel_manifest_sha256": channel.manifest_sha256,
            "event_count": channel.event_count, "lost_record_count": channel.lost_record_count,
            "capture_started_boottime_ns": context.started_boot_ns, "capture_stopped_boottime_ns": terminal.boot_ns,
            "controller_finished_boottime_ns": exit_value["controller_finished_boottime_ns"],
            "controller_exec_observation_count": len(root_execs),
            "disposition": channel.disposition.value, "collector_exit_code": exit_value["collector_exit_code"],
            "process_channel_clean": clean and bool(root_execs),
            "failure_code": "process-channel-incomplete" if not clean else "controller-exec-not-observed" if not root_execs else None,
            "full_workflow_qualified": False, "coverage": "controller-process-channel-only", "verification": "pass"}


def verify_controller_process_capture(*, store: ControllerCaptureStore, directory: Path,
                                      expected_manifest_sha256: str) -> dict[str, object]:
    """Replay the process channel and its still-pinned trusted enrollment."""
    if store.runtime_sha256 is None:
        raise ValueError("controller process replay requires a pinned runtime")
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != {
        "native", "channel", "profile.json", "launch-source.json", "binding.json", "collector-exit.json", "summary.json", "SHA256SUMS",
    }:
        raise ValueError("controller process capture is not sealed")
    marker = store._read(directory / "SHA256SUMS")
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller process capture manifest disagrees")
    report = _replay(store, directory)
    if store._read(directory / "summary.json") != _canonical(report):
        raise ValueError("controller process summary semantic replay disagrees")
    if marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller process capture changed during replay")
    return {**report, "manifest_sha256": expected_manifest_sha256}


@dataclass
class ControllerProcessCaptureSession:
    store: ControllerCaptureStore
    root: Path
    profile: dict[str, object]
    profile_sha256: str
    runtime: ProcessChannelRuntimeSession

    @property
    def is_active(self) -> bool:
        return self.runtime.is_active

    def require_live(self) -> None:
        self.runtime.require_live()

    def stop(self, *, controller_finished_boottime_ns: int) -> dict[str, object]:
        native = self.runtime.stop()
        _artifacts(self.profile, self.store.trusted_uid)
        configuration = self.runtime.configuration
        self.store._write(self.root / "binding.json", _canonical(_binding(
            self.store, native.run_id, profile_sha256=self.profile_sha256,
            target_cgroup=configuration.target_cgroup, target_cgroup_id=configuration.target_cgroup_id,
            launch_plan_sha256=_launch_source(self.store, self.root)[1],
        )))
        self.store._write(self.root / "collector-exit.json", _canonical({"collector_exit_code": native.collector_exit_code,
                                                                       "controller_finished_boottime_ns": controller_finished_boottime_ns}))
        materialize_process_channel_capture(native.output_directory, self.root / "channel")
        report = _replay(self.store, self.root)
        self.store._write(self.root / "summary.json", _canonical(report))
        marker = _manifest(self.root, self.store.trusted_uid)
        for path in self.root.rglob("*"):
            if path.is_file():
                path.chmod(0o400)
        self.store._write(self.root / "SHA256SUMS", marker)
        self.store._sync_directories(self.root / "native", self.root / "channel", self.root, self.root.parent)
        return verify_controller_process_capture(store=self.store, directory=self.root,
                                                  expected_manifest_sha256=hashlib.sha256(marker).hexdigest())

    def abort(self, reason: str) -> None:
        self.runtime.abort(reason)


def activate_controller_process_capture(*, store: ControllerCaptureStore, run_id: str,
                                        profile_path: Path, profile_sha256: str,
                                        launch_plan_path: Path, launch_plan_sha256: str,
                                        target_cgroup: Path, target_cgroup_id: int,
                                        output_directory: Path,
                                        system: ProcessChannelRuntimeSystem | None = None) -> ControllerProcessCaptureSession:
    """Return only after the existing native collector's readiness barrier."""
    if store.runtime_sha256 is None:
        raise ValueError("controller process capture requires a pinned runtime")
    payload = store._read(profile_path)
    if hashlib.sha256(payload).hexdigest() != profile_sha256:
        raise ValueError("controller process profile digest disagrees")
    profile = decode_controller_process_profile(payload)
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    launch_plan_payload = store._read(launch_plan_path)
    if hashlib.sha256(launch_plan_payload).hexdigest() != launch_plan_sha256:
        raise ValueError("controller process launch plan digest disagrees")
    launch = decode_controller_launch_plan(launch_plan_payload)
    if (launch["run_id"] != run_id or launch["process_capture_profile_sha256"] != profile_sha256
            or launch["process_capture_profile"] != str(profile_path)
            or launch["cgroup_directory"] != str(target_cgroup)
            or output_directory != Path(launch["output_directory"]) / "process-capture"):
        raise ValueError("controller process profile or scope disagrees with the frozen launch")
    _artifacts(profile, store.trusted_uid)
    plan = store.registry.load(run_id)
    store._directory(output_directory.parent)
    output_directory.mkdir(mode=0o700)
    store._write(output_directory / "profile.json", payload)
    store._write(output_directory / "launch-source.json", _canonical({
        "schema_version": "ambit.controller-process-launch-source/v0.1",
        "path": str(launch_plan_path), "sha256": launch_plan_sha256,
    }))
    configuration = ProcessChannelRuntimeConfiguration(
        run_id=run_id, output_directory=output_directory / "native", cluster_name=plan.cluster_name,
        target_cgroup=target_cgroup, target_cgroup_id=target_cgroup_id,
        collector=Path(profile["collector"]), bpf_object=Path(profile["bpf_object"]),
        ring_capacity_bytes=profile["ring_capacity_bytes"], drain_interval_microseconds=profile["drain_interval_microseconds"],
        readiness_timeout_seconds=profile["readiness_timeout_seconds"], stop_timeout_seconds=profile["stop_timeout_seconds"],
    )
    runtime = activate_process_channel_runtime(configuration, system=system if system is not None else ProcessChannelLinuxSystem(
        ProcessChannelLinuxSystemConfiguration(cgroup_probe=Path(profile["cgroup_probe"])),
    ))
    return ControllerProcessCaptureSession(store, output_directory, profile, profile_sha256, runtime)
