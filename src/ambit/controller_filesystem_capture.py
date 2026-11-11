"""Bind the existing filesystem producer to trusted controller launch/enrollment."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _artifacts, _binding as _process_binding, _manifest
from .filesystem_channel_capture_run import materialize_filesystem_channel_capture, verify_filesystem_channel_capture
from .filesystem_channel_runtime import (
    FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01, FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01,
    FilesystemChannelRuntimeConfiguration, FilesystemChannelRuntimeSession, FilesystemChannelRuntimeSystem,
    activate_filesystem_channel_runtime,
)
from .filesystem_channel_runtime_linux import FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration
from .host_clock import HostClockDomain, HostClockSource
from .production_native_run_evidence import _file
from .schemas.filesystem_sensor_records import FilesystemSensorContext, FilesystemSensorScopeMatch, FilesystemSensorScopeType
from .schemas.sensor_bundle import SensorTerminalDisposition
from .storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record


_PROFILE = "ambit.controller-filesystem-capture-profile/v0.1"
_SCHEMA = "ambit.controller-filesystem-capture/v0.1"
_BINDING = "ambit.controller-filesystem-capture-binding/v0.1"
_LAUNCH_SOURCE = "ambit.controller-filesystem-launch-source/v0.1"
_ROLES = ("collector", "bpf_object", "cgroup_probe")
_FIELDS = {"schema_version", "ring_capacity_bytes", "drain_interval_microseconds", "readiness_timeout_seconds", "stop_timeout_seconds"} | set(_ROLES) | {role + "_sha256" for role in _ROLES}
_NATIVE = {"collector-terminal.json", "collector.stderr", "context.jsonl", "filesystem.raw", "runtime-provenance.json"}


class ControllerFilesystemSystem(FilesystemChannelRuntimeSystem, Protocol):
    def collector_is_alive(self, handle: object) -> bool: ...


def decode_controller_filesystem_profile(payload: bytes) -> dict[str, object]:
    value = json.loads(payload)
    if not isinstance(value, dict) or set(value) != _FIELDS or _canonical(value) != payload or value["schema_version"] != _PROFILE:
        raise ValueError("controller filesystem profile is invalid")
    for role in _ROLES:
        path, digest = value[role], value[role + "_sha256"]
        if (not isinstance(path, str) or "\0" in path or not Path(path).is_absolute() or str(Path(path)) != path or ".." in Path(path).parts
                or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None):
            raise ValueError("controller filesystem artifact declaration is invalid")
    if any(type(value[key]) is not int or value[key] < 1 for key in ("ring_capacity_bytes", "drain_interval_microseconds", "readiness_timeout_seconds", "stop_timeout_seconds")):
        raise ValueError("controller filesystem operating point is invalid")
    if (value["ring_capacity_bytes"] != FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01
            or value["drain_interval_microseconds"] != FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
            or max(value["readiness_timeout_seconds"], value["stop_timeout_seconds"]) > 3600):
        raise ValueError("controller filesystem operating point is not the existing production setting")
    return value


def _launch_source(store: ControllerCaptureStore, root: Path) -> tuple[dict[str, object], str]:
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    payload = store._read(root / "launch-source.json")
    reference = json.loads(payload)
    if (not isinstance(reference, dict) or set(reference) != {"schema_version", "path", "sha256"}
            or reference["schema_version"] != _LAUNCH_SOURCE or _canonical(reference) != payload
            or not isinstance(reference["path"], str) or not Path(reference["path"]).is_absolute() or ".." in Path(reference["path"]).parts):
        raise ValueError("controller filesystem launch reference is invalid")
    source = store._read(Path(reference["path"]))
    if hashlib.sha256(source).hexdigest() != reference["sha256"]:
        raise ValueError("controller filesystem frozen launch digest disagrees")
    return decode_controller_launch_plan(source), reference["sha256"]


def _binding(store: ControllerCaptureStore, run_id: str, profile_sha256: str, launch: dict[str, object], launch_sha256: str) -> dict[str, object]:
    with store._lock:
        state, _ = store._load(run_id)
        scope_id = state.subject.cgroup_id
    return {**_process_binding(store, run_id, profile_sha256=profile_sha256, target_cgroup=Path(launch["cgroup_directory"]),
                              target_cgroup_id=scope_id, launch_plan_sha256=launch_sha256), "schema_version": _BINDING}


def _require_context(context: object, binding: dict[str, object], profile: dict[str, object]) -> None:
    if (not isinstance(context, FilesystemSensorContext) or context.collector_euid != 0
            or context.node_name != binding["source_host"] or context.cluster_name != binding["cluster_name"]
            or context.boot_id != binding["boot_id"] or context.target_cgroup_id != binding["target_cgroup_id"]
            or context.target_cgroup_path != binding["target_cgroup_path"]
            or context.scope_type is not FilesystemSensorScopeType.CGROUP_V2
            or context.scope_match is not FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS
            or context.ring_buffer_capacity_bytes != profile["ring_capacity_bytes"]
            or context.drain_interval_microseconds != profile["drain_interval_microseconds"]
            or context.sensor_binary_sha256 != profile["collector_sha256"]):
        raise ValueError("controller filesystem context or target scope disagrees")


def _replay(store: ControllerCaptureStore, root: Path) -> dict[str, object]:
    launch, launch_sha = _launch_source(store, root)
    profile_payload = store._read(root / "profile.json")
    profile = decode_controller_filesystem_profile(profile_payload)
    profile_sha = hashlib.sha256(profile_payload).hexdigest()
    if (launch["schema_version"] not in {"ambit.controller-launch-plan/v0.3", "ambit.controller-launch-plan/v0.4", "ambit.controller-launch-plan/v0.5", "ambit.controller-launch-plan/v0.6"}
            or launch["filesystem_capture_profile_sha256"] != profile_sha
            or store._read(Path(launch["filesystem_capture_profile"])) != profile_payload
            or root != Path(launch["output_directory"]) / "filesystem-capture"):
        raise ValueError("controller filesystem profile or output disagrees with frozen launch")
    binding = _binding(store, launch["run_id"], profile_sha, launch, launch_sha)
    if store._read(root / "binding.json") != _canonical(binding):
        raise ValueError("controller filesystem enrollment binding disagrees")
    channel = verify_filesystem_channel_capture(root / "channel")
    if channel.run_id != binding["run_id"]:
        raise ValueError("controller filesystem channel run disagrees")
    if {path.name for path in (root / "native").iterdir()} != _NATIVE | {"manifest.json"}:
        raise ValueError("controller filesystem native inventory disagrees")
    if _file(root / "native/manifest.json") != _file(root / "channel/native-capture-manifest.json"):
        raise ValueError("controller filesystem native manifest disagrees")
    if any(_file(root / "native" / name) != _file(root / "channel" / name) for name in _NATIVE):
        raise ValueError("controller filesystem native bytes disagree")
    context = decode_filesystem_sensor_record(store._read(root / "channel/context.jsonl"))
    _require_context(context, binding, profile)
    provenance = json.loads(store._read(root / "channel/runtime-provenance.json"))
    inputs = {item["role"]: item for item in provenance["inputs"]}
    if (len(provenance["inputs"]) != 2 or set(inputs) != {"collector", "bpf-object"}
            or inputs["collector"]["path"] != profile["collector"] or inputs["collector"]["sha256"] != profile["collector_sha256"]
            or inputs["bpf-object"]["path"] != profile["bpf_object"] or inputs["bpf-object"]["sha256"] != profile["bpf_object_sha256"]):
        raise ValueError("controller filesystem producer provenance disagrees")
    payload = store._read(root / "collector-exit.json")
    timing = json.loads(payload)
    times = ("ready_observed_boottime_ns", "controller_finished_boottime_ns", "stop_requested_boottime_ns", "stop_completed_boottime_ns")
    if (not isinstance(timing, dict) or set(timing) != {*times, "collector_exit_code"} or _canonical(timing) != payload
            or any(type(timing[key]) is not int or timing[key] < 0 for key in (*times, "collector_exit_code"))
            or timing["collector_exit_code"] not in {0, 1}
            or not context.started_boot_ns <= timing["ready_observed_boottime_ns"] <= binding["enrolled_boottime_ns"]
            or not binding["last_phase_boottime_ns"] <= timing["controller_finished_boottime_ns"] <= timing["stop_requested_boottime_ns"] <= timing["stop_completed_boottime_ns"]):
        raise ValueError("controller filesystem capture interval is invalid")
    clean = (channel.disposition in {SensorTerminalDisposition.COLLECTED, SensorTerminalDisposition.COLLECTED_EMPTY}
             and channel.lost_record_count == 0 and timing["collector_exit_code"] == 0)
    # The legacy finalizer sets terminal health time to max(event exit), not stop.
    # Retain that meaning; trusted stop timing is separate source evidence above.
    from .process_channel_capture_run import _read as read_stream
    from .storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_stream
    records = decode_filesystem_sensor_stream(read_stream(root / "channel/filesystem.jsonl", "controller filesystem stream"))
    if records[-1].boot_ns > timing["stop_completed_boottime_ns"]:
        raise ValueError("controller filesystem operation exceeds the trusted capture interval")
    return {"schema_version": _SCHEMA, "run_id": binding["run_id"], "task_id": binding["task_id"],
            "source_host": binding["source_host"], "clock_domain_id": HostClockDomain(context.node_name, context.boot_id, HostClockSource.BOOTTIME).domain_id,
            "profile_sha256": profile_sha, "channel_manifest_sha256": channel.manifest_sha256,
            "event_count": channel.event_count, "lost_record_count": channel.lost_record_count,
            "disposition": channel.disposition.value, "filesystem_channel_clean": clean,
            "last_operation_boottime_ns": records[-1].boot_ns if channel.event_count else None,
            **timing, "full_workflow_qualified": False, "coverage": "controller-filesystem-channel-only", "verification": "pass"}


def verify_controller_filesystem_capture(*, store: ControllerCaptureStore, directory: Path, expected_manifest_sha256: str) -> dict[str, object]:
    """Reconstruct the native/canonical source and original trusted control binding."""
    if store.runtime_sha256 is None:
        raise ValueError("controller filesystem replay requires a pinned runtime")
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != {"native", "channel", "profile.json", "launch-source.json", "binding.json", "collector-exit.json", "summary.json", "SHA256SUMS"}:
        raise ValueError("controller filesystem capture is not sealed")
    marker = store._read(directory / "SHA256SUMS")
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller filesystem manifest disagrees")
    report = _replay(store, directory)
    if store._read(directory / "summary.json") != _canonical(report) or marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller filesystem semantic replay disagrees")
    return {**report, "manifest_sha256": expected_manifest_sha256}


@dataclass
class ControllerFilesystemCaptureSession:
    store: ControllerCaptureStore
    root: Path
    profile: dict[str, object]
    runtime: FilesystemChannelRuntimeSession
    ready_observed_boottime_ns: int

    @property
    def is_active(self) -> bool:
        return self.runtime.is_active

    def require_live(self) -> None:
        if not self.is_active or self.runtime.system.collector_is_alive(self.runtime.handle) is not True:
            raise ValueError("controller filesystem collector exited before finalization")

    def require_enrollment(self) -> None:
        """Check ready context against the enrolled lifetime before release."""
        self.require_live()
        launch, launch_sha = _launch_source(self.store, self.root)
        profile_sha = hashlib.sha256(self.store._read(self.root / "profile.json")).hexdigest()
        binding = _binding(self.store, launch["run_id"], profile_sha, launch, launch_sha)
        context = decode_filesystem_sensor_record(self.store._read(self.runtime.partial_directory / "context.jsonl"))
        _require_context(context, binding, self.profile)
        if not context.started_boot_ns <= self.ready_observed_boottime_ns <= binding["enrolled_boottime_ns"]:
            raise ValueError("controller filesystem readiness interval disagrees with enrollment")

    def stop(self, *, controller_finished_boottime_ns: int) -> dict[str, object]:
        requested = self.runtime.system.boot_time_ns()
        self.require_live()
        native = self.runtime.stop()
        completed = self.runtime.system.boot_time_ns()
        _artifacts(self.profile, self.store.trusted_uid)
        launch, launch_sha = _launch_source(self.store, self.root)
        profile_sha = hashlib.sha256(self.store._read(self.root / "profile.json")).hexdigest()
        self.store._write(self.root / "binding.json", _canonical(_binding(self.store, native.run_id, profile_sha, launch, launch_sha)))
        self.store._write(self.root / "collector-exit.json", _canonical({"collector_exit_code": native.collector_exit_code,
            "ready_observed_boottime_ns": self.ready_observed_boottime_ns, "controller_finished_boottime_ns": controller_finished_boottime_ns,
            "stop_requested_boottime_ns": requested, "stop_completed_boottime_ns": completed}))
        materialize_filesystem_channel_capture(native.output_directory, self.root / "channel")
        for path in self.root.rglob("*"):
            if path.is_file():
                path.chmod(0o400)
        report = _replay(self.store, self.root)
        self.store._write(self.root / "summary.json", _canonical(report))
        marker = _manifest(self.root, self.store.trusted_uid)
        self.store._write(self.root / "SHA256SUMS", marker)
        self.store._sync_directories(self.root / "native", self.root / "channel", self.root, self.root.parent)
        return verify_controller_filesystem_capture(store=self.store, directory=self.root, expected_manifest_sha256=hashlib.sha256(marker).hexdigest())

    def abort(self, reason: str) -> None:
        self.runtime.abort(reason)


def activate_controller_filesystem_capture(*, store: ControllerCaptureStore, run_id: str, profile_path: Path, profile_sha256: str,
        launch_plan_path: Path, launch_plan_sha256: str, target_cgroup: Path, target_cgroup_id: int,
        output_directory: Path, system: ControllerFilesystemSystem | None = None) -> ControllerFilesystemCaptureSession:
    """Return only after the existing filesystem collector is ready and live."""
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    if store.runtime_sha256 is None:
        raise ValueError("controller filesystem capture requires a pinned runtime")
    payload, launch_payload = store._read(profile_path), store._read(launch_plan_path)
    if hashlib.sha256(payload).hexdigest() != profile_sha256 or hashlib.sha256(launch_payload).hexdigest() != launch_plan_sha256:
        raise ValueError("controller filesystem profile or launch digest disagrees")
    profile, launch = decode_controller_filesystem_profile(payload), decode_controller_launch_plan(launch_payload)
    if (launch["schema_version"] not in {"ambit.controller-launch-plan/v0.3", "ambit.controller-launch-plan/v0.4", "ambit.controller-launch-plan/v0.5", "ambit.controller-launch-plan/v0.6"} or launch["run_id"] != run_id
            or launch["filesystem_capture_profile"] != str(profile_path) or launch["filesystem_capture_profile_sha256"] != profile_sha256
            or launch["cgroup_directory"] != str(target_cgroup) or output_directory != Path(launch["output_directory"]) / "filesystem-capture"):
        raise ValueError("controller filesystem frozen launch or scope disagrees")
    _artifacts(profile, store.trusted_uid)
    plan = store.registry.load(run_id)
    store._directory(output_directory.parent)
    output_directory.mkdir(mode=0o700)
    store._write(output_directory / "profile.json", payload)
    store._write(output_directory / "launch-source.json", _canonical({"schema_version": _LAUNCH_SOURCE, "path": str(launch_plan_path), "sha256": launch_plan_sha256}))
    configuration = FilesystemChannelRuntimeConfiguration(run_id=run_id, output_directory=output_directory / "native",
        cluster_name=plan.cluster_name, target_cgroup=target_cgroup, target_cgroup_id=target_cgroup_id,
        collector=Path(profile["collector"]), bpf_object=Path(profile["bpf_object"]),
        ring_capacity_bytes=profile["ring_capacity_bytes"], drain_interval_microseconds=profile["drain_interval_microseconds"],
        readiness_timeout_seconds=profile["readiness_timeout_seconds"], stop_timeout_seconds=profile["stop_timeout_seconds"])
    backend = system if system is not None else FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(Path(profile["cgroup_probe"])))
    runtime = activate_filesystem_channel_runtime(configuration, system=backend)
    try:
        session = ControllerFilesystemCaptureSession(store, output_directory, profile, runtime, backend.boot_time_ns())
        session.require_live()
    except BaseException:
        runtime.abort("controller filesystem collector was not live after readiness")
        raise
    return session
