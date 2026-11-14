"""Source-bound executable handle/success capture for any enrolled controller."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _artifacts, _binding as _process_binding, _manifest, verify_controller_process_capture
from .host_process_projection import derive_host_process_projection
from .pilot_task_ancestry_normalizer import VerifiedProcessAnchor
from .production_native_run_evidence import _file
from .process_channel_capture_run import _read as _stream
from .schemas.trusted_executable_handoff import TrustedExecutableHandleObservation
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from .storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .trusted_executable_success_join import derive_trusted_executable_bindings
from .trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeConfiguration, TrustedExecutableAuthorityRuntimeSession, TrustedExecutableAuthoritySystem,
    activate_trusted_executable_authority_runtime, verify_trusted_executable_authority_capture,
)
from .trusted_executable_authority_runtime_linux import TrustedExecutableAuthorityLinuxSystem, TrustedExecutableAuthorityLinuxSystemConfiguration


_PROFILE = "ambit.controller-executable-capture-profile/v0.1"
_PROFILE_V02 = "ambit.controller-executable-capture-profile/v0.2"
_SCHEMA = "ambit.controller-executable-capture/v0.1"
_ROLES = ("handoff_collector", "successful_exec_collector", "successful_exec_bpf", "cgroup_probe")
_FIELDS = {"schema_version", "watched_mounts", "trust_domain", "ring_capacity_bytes", "poll_milliseconds",
           "readiness_timeout_seconds", "stop_timeout_seconds"} | set(_ROLES) | {role + "_sha256" for role in _ROLES}


class ControllerExecutableSystem(TrustedExecutableAuthoritySystem, Protocol):
    def collectors_are_alive(self, handle: object) -> bool: ...
    def boot_time_ns(self) -> int: ...
    def host_identity(self) -> tuple[str, str]: ...


def decode_controller_executable_profile(payload: bytes) -> dict[str, object]:
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("controller executable profile is invalid")
    if value.get('schema_version') == 'ambit.controller-executable-capture-profile/v0.3':
        from .controller_passive_executable_capture import decode_passive_executable_profile
        return decode_passive_executable_profile(payload)
    expected = _FIELDS | ({'mark_scope'} if value.get('schema_version') == _PROFILE_V02 else set())
    if set(value) != expected or value["schema_version"] not in (_PROFILE, _PROFILE_V02) or _canonical(value) != payload:
        raise ValueError("controller executable profile is invalid")
    if value.get('mark_scope', 'mount') not in ('mount', 'filesystem'):
        raise ValueError("controller executable watch scope is invalid")
    for role in _ROLES:
        path, digest = value[role], value[role + "_sha256"]
        if (not isinstance(path, str) or not Path(path).is_absolute() or str(Path(path)) != path or ".." in Path(path).parts or "\0" in path
                or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None):
            raise ValueError("controller executable artifact declaration is invalid")
    mounts = value["watched_mounts"]
    if (not isinstance(mounts, list) or not mounts or any(not isinstance(item, str) or not Path(item).is_absolute()
            or str(Path(item)) != item or ".." in Path(item).parts or "\0" in item for item in mounts)
            or mounts != sorted(set(mounts)) or not isinstance(value["trust_domain"], str)
            or re.fullmatch(r"[a-z][a-z0-9._:-]*", value["trust_domain"]) is None
            or type(value["ring_capacity_bytes"]) is not int or value["ring_capacity_bytes"] != 1048576
            or type(value["poll_milliseconds"]) is not int or value["poll_milliseconds"] != 25
            or any(type(value[key]) is not int or not 1 <= value[key] <= 3600 for key in ("readiness_timeout_seconds", "stop_timeout_seconds"))):
        raise ValueError("controller executable operating point or mount scope is invalid")
    return value


def _check_artifacts(profile: dict[str, object], uid: int) -> None:
    if profile.get('schema_version') == 'ambit.controller-executable-capture-profile/v0.3':
        from .controller_passive_executable_capture import check_artifacts
        check_artifacts(profile, uid)
        return
    for collector in ("handoff_collector", "successful_exec_collector"):
        _artifacts({"collector": profile[collector], "collector_sha256": profile[collector + "_sha256"],
                    "bpf_object": profile["successful_exec_bpf"], "bpf_object_sha256": profile["successful_exec_bpf_sha256"],
                    "cgroup_probe": profile["cgroup_probe"], "cgroup_probe_sha256": profile["cgroup_probe_sha256"]}, uid)


def _configuration(profile: dict[str, object], root: Path, run_id: str, host: str, boot: str, cgroup: Path, scope: int) -> TrustedExecutableAuthorityRuntimeConfiguration:
    return TrustedExecutableAuthorityRuntimeConfiguration(run_id=run_id, output_directory=root / "native", source_host=host, boot_id=boot,
        target_cgroup=cgroup, target_cgroup_id=scope, handoff_collector=Path(profile["handoff_collector"]),
        successful_exec_collector=Path(profile["successful_exec_collector"]), successful_exec_bpf=Path(profile["successful_exec_bpf"]),
        watched_mounts=tuple(Path(item) for item in profile["watched_mounts"]), trust_domain=profile["trust_domain"],
        mark_scope=profile.get('mark_scope', 'mount'),
        readiness_timeout_seconds=profile["readiness_timeout_seconds"], stop_timeout_seconds=profile["stop_timeout_seconds"],
        ring_capacity_bytes=profile["ring_capacity_bytes"], poll_milliseconds=profile["poll_milliseconds"])


def _source(store: ControllerCaptureStore, root: Path) -> tuple[dict[str, object], str]:
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    payload = store._read(root / "launch-source.json")
    reference = json.loads(payload)
    if (set(reference) != {"schema_version", "path", "sha256"} or _canonical(reference) != payload
            or reference["schema_version"] != "ambit.controller-executable-launch-source/v0.1"
            or not isinstance(reference["path"], str) or not Path(reference["path"]).is_absolute() or ".." in Path(reference["path"]).parts):
        raise ValueError("controller executable launch source is invalid")
    launch_payload = store._read(Path(reference["path"]))
    if hashlib.sha256(launch_payload).hexdigest() != reference["sha256"]:
        raise ValueError("controller executable frozen launch digest disagrees")
    return decode_controller_launch_plan(launch_payload), reference["sha256"]


def _binding(store: ControllerCaptureStore, root: Path, launch: dict[str, object], launch_sha: str, profile_sha: str) -> dict[str, object]:
    state, _ = store._load(launch["run_id"])
    return {**_process_binding(store, launch["run_id"], profile_sha256=profile_sha, target_cgroup=Path(launch["cgroup_directory"]),
                              target_cgroup_id=state.subject.cgroup_id, launch_plan_sha256=launch_sha),
            "schema_version": "ambit.controller-executable-capture-binding/v0.1"}


def _derive(store: ControllerCaptureStore, root: Path) -> tuple[dict[str, object], dict[str, object]]:
    launch, launch_sha = _source(store, root)
    profile_payload = store._read(root / "profile.json")
    profile = decode_controller_executable_profile(profile_payload)
    profile_sha = hashlib.sha256(profile_payload).hexdigest()
    if (launch["schema_version"] not in {"ambit.controller-launch-plan/v0.4", "ambit.controller-launch-plan/v0.5", "ambit.controller-launch-plan/v0.6"} or root != Path(launch["output_directory"]) / "executable-capture"
            or launch["executable_capture_profile_sha256"] != profile_sha
            or store._read(Path(launch["executable_capture_profile"])) != profile_payload):
        raise ValueError("controller executable profile or output disagrees")
    _check_artifacts(profile, store.trusted_uid)
    binding = _binding(store, root, launch, launch_sha, profile_sha)
    if store._read(root / "binding.json") != _canonical(binding):
        raise ValueError("controller executable enrollment binding disagrees")
    native_sha = _file(root / "native/manifest.json")
    configuration = _configuration(profile, root, binding["run_id"], binding["source_host"], binding["boot_id"],
                                    Path(binding["target_cgroup_path"]), binding["target_cgroup_id"])
    native = verify_trusted_executable_authority_capture(configuration, expected_manifest_sha256=native_sha)
    timing_payload = store._read(root / "capture-interval.json")
    timing = json.loads(timing_payload)
    keys = ("started_boottime_ns", "ready_observed_boottime_ns", "controller_finished_boottime_ns", "stop_requested_boottime_ns", "stop_completed_boottime_ns")
    if (set(timing) != {*keys, "collector_exit_codes"} or _canonical(timing) != timing_payload
            or timing["collector_exit_codes"] != [0, 0] or any(type(item) is not int for item in timing["collector_exit_codes"])
            or any(type(timing[key]) is not int or timing[key] < 0 for key in keys)
            or not timing[keys[0]] <= timing[keys[1]] <= binding["enrolled_boottime_ns"] <= binding["last_phase_boottime_ns"]
            <= timing[keys[2]] <= timing[keys[3]] <= timing[keys[4]]):
        raise ValueError("controller executable capture interval disagrees")
    handoff = decode_trusted_executable_handoff_stream(_stream(root / "native/handoff.jsonl", "controller handoff"))
    successful = decode_trusted_successful_exec_stream(_stream(root / "native/successful-exec.jsonl", "controller successful exec"))
    if (any(not timing[keys[0]] <= item.observed_boot_ns <= timing[keys[4]] for item in handoff if isinstance(item, TrustedExecutableHandleObservation))
            or any(not timing[keys[0]] <= item.boot_ns <= timing[keys[4]] for item in successful if isinstance(item, TrustedSuccessfulExecObservation))):
        raise ValueError("executable observation exceeds the trusted capture interval")
    process_root = root.parent / "process-capture"
    process_sha = _file(process_root / "SHA256SUMS")
    process = verify_controller_process_capture(store=store, directory=process_root, expected_manifest_sha256=process_sha)
    if (process["run_id"] != binding["run_id"] or process["controller_process_identity"] != binding["controller_process_identity"]
            or process["controller_finished_boottime_ns"] != timing["controller_finished_boottime_ns"]):
        raise ValueError("controller executable and process completion sources disagree")
    by_sequence = {}
    if process["process_channel_clean"]:
        payload = _stream(process_root / "channel/process.jsonl", "controller process stream")
        projection = derive_host_process_projection(run_id=binding["run_id"], contract_task_id=binding["task_id"], process_payload=payload,
            anchor=VerifiedProcessAnchor(binding["controller_pid"], binding["controller_start_ticks"], binding["target_cgroup_id"], "trusted-controller-enrollment"),
            enrolled_boottime_ns=binding["enrolled_boottime_ns"], controller_finished_boottime_ns=timing["controller_finished_boottime_ns"])
        by_sequence = derive_trusted_executable_bindings(run_id=binding["run_id"], process_records=decode_process_sensor_stream(payload),
            process_projection=projection.projection, handoff_records=handoff, successful_exec_records=successful, process_stream_payload=payload)
        status = "complete-for-observed-execs"
    else:
        status = "unresolved-incomplete-process-evidence"
    bindings = {"schema_version": "ambit.controller-executable-identities/v0.1", "run_id": binding["run_id"],
                "process_capture_manifest_sha256": process_sha, "identity_binding_status": status,
                "by_source_sequence": [{"source_sequence": key, "executable_sha256": value} for key, value in sorted(by_sequence.items())]}
    report = {"schema_version": _SCHEMA, "run_id": binding["run_id"], "task_id": binding["task_id"],
              "source_host": binding["source_host"], "clock_domain_id": "linux-boottime:" + binding["boot_id"],
              "profile_sha256": profile_sha, "native_manifest_sha256": native_sha, "process_capture_manifest_sha256": process_sha,
              "handoff_observation_count": native.handoff_observations, "successful_exec_observation_count": native.successful_exec_observations,
              "executable_channel_clean": True, "identity_binding_status": status, "resolved_executable_count": len(by_sequence),
              "unresolved_executable_count": native.successful_exec_observations - len(by_sequence), **timing,
              "coverage": "controller-executable-source-pair-only", "full_workflow_qualified": False, "verification": "pass"}
    return report, bindings


def verify_controller_executable_capture(*, store: ControllerCaptureStore, directory: Path, expected_manifest_sha256: str) -> dict[str, object]:
    store._directory(directory)
    if json.loads(store._read(directory / 'profile.json')).get('schema_version') == 'ambit.controller-executable-capture-profile/v0.3':
        from .controller_passive_executable_capture import verify_controller_passive_executable_capture
        return verify_controller_passive_executable_capture(store=store, directory=directory,
            expected_manifest_sha256=expected_manifest_sha256)
    if {item.name for item in directory.iterdir()} != {"profile.json", "launch-source.json", "binding.json", "capture-interval.json", "native", "identities.json", "summary.json", "SHA256SUMS"}:
        raise ValueError("controller executable capture is not sealed")
    marker = store._read(directory / "SHA256SUMS")
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller executable manifest disagrees")
    report, bindings = _derive(store, directory)
    if store._read(directory / "summary.json") != _canonical(report) or store._read(directory / "identities.json") != _canonical(bindings) or marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller executable semantic replay disagrees")
    return {**report, "manifest_sha256": expected_manifest_sha256}


@dataclass
class ControllerExecutableCaptureSession:
    store: ControllerCaptureStore
    root: Path
    profile: dict[str, object]
    runtime: TrustedExecutableAuthorityRuntimeSession
    started_boottime_ns: int
    ready_observed_boottime_ns: int

    @property
    def is_active(self) -> bool:
        return self.runtime.is_active

    def require_live(self) -> None:
        if not self.runtime.is_active or not self.runtime.system.collectors_are_alive(self.runtime.handle):
            raise ValueError("controller executable collector exited before finalization")

    def require_enrollment(self) -> None:
        self.require_live()
        launch, digest = _source(self.store, self.root)
        binding = _binding(self.store, self.root, launch, digest, hashlib.sha256(self.store._read(self.root / "profile.json")).hexdigest())
        cfg = self.runtime.configuration
        if (binding["source_host"] != cfg.source_host or binding["boot_id"] != cfg.boot_id
                or binding["target_cgroup_id"] != cfg.target_cgroup_id or binding["target_cgroup_path"] != str(cfg.target_cgroup)
                or not self.started_boottime_ns <= self.ready_observed_boottime_ns <= binding["enrolled_boottime_ns"]):
            raise ValueError("controller executable readiness or context disagrees with enrollment")

    def stop(self, *, controller_finished_boottime_ns: int) -> dict[str, object]:
        self.require_enrollment()
        requested = self.runtime.system.boot_time_ns()
        native = self.runtime.stop()
        completed = self.runtime.system.boot_time_ns()
        launch, digest = _source(self.store, self.root)
        profile_sha = hashlib.sha256(self.store._read(self.root / "profile.json")).hexdigest()
        self.store._write(self.root / "binding.json", _canonical(_binding(self.store, self.root, launch, digest, profile_sha)))
        self.store._write(self.root / "capture-interval.json", _canonical({"started_boottime_ns": self.started_boottime_ns,
            "collector_exit_codes": list(native.collector_exit_codes),
            "ready_observed_boottime_ns": self.ready_observed_boottime_ns, "controller_finished_boottime_ns": controller_finished_boottime_ns,
            "stop_requested_boottime_ns": requested, "stop_completed_boottime_ns": completed}))
        for path in self.root.rglob("*"):
            if path.is_file(): path.chmod(0o400)
        report, bindings = _derive(self.store, self.root)
        self.store._write(self.root / "summary.json", _canonical(report))
        self.store._write(self.root / "identities.json", _canonical(bindings))
        marker = _manifest(self.root, self.store.trusted_uid)
        self.store._write(self.root / "SHA256SUMS", marker)
        self.store._sync_directories(self.root / "native", self.root, self.root.parent)
        return verify_controller_executable_capture(store=self.store, directory=self.root, expected_manifest_sha256=hashlib.sha256(marker).hexdigest())

    def abort(self, reason: str) -> None:
        self.runtime.abort(reason)


def activate_controller_executable_capture(*, store: ControllerCaptureStore, run_id: str, profile_path: Path, profile_sha256: str,
        launch_plan_path: Path, launch_plan_sha256: str, target_cgroup: Path, target_cgroup_id: int, output_directory: Path,
        system: ControllerExecutableSystem | None = None) -> ControllerExecutableCaptureSession:
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    payload, launch_payload = store._read(profile_path), store._read(launch_plan_path)
    if store.runtime_sha256 is None or hashlib.sha256(payload).hexdigest() != profile_sha256 or hashlib.sha256(launch_payload).hexdigest() != launch_plan_sha256:
        raise ValueError("controller executable profile or launch digest disagrees")
    profile, launch = decode_controller_executable_profile(payload), decode_controller_launch_plan(launch_payload)
    if profile['schema_version'] == 'ambit.controller-executable-capture-profile/v0.3':
        raise ValueError('passive profile cannot activate the legacy permission runtime')
    if (launch["schema_version"] not in {"ambit.controller-launch-plan/v0.4", "ambit.controller-launch-plan/v0.5", "ambit.controller-launch-plan/v0.6"} or launch["run_id"] != run_id
            or launch["executable_capture_profile"] != str(profile_path) or launch["executable_capture_profile_sha256"] != profile_sha256
            or launch["cgroup_directory"] != str(target_cgroup) or output_directory != Path(launch["output_directory"]) / "executable-capture"):
        raise ValueError("controller executable frozen launch or scope disagrees")
    _check_artifacts(profile, store.trusted_uid)
    store.registry.load(run_id)
    store._directory(output_directory.parent)
    output_directory.mkdir(mode=0o700)
    store._write(output_directory / "profile.json", payload)
    store._write(output_directory / "launch-source.json", _canonical({"schema_version": "ambit.controller-executable-launch-source/v0.1",
                                                                    "path": str(launch_plan_path), "sha256": launch_plan_sha256}))
    backend = system if system is not None else TrustedExecutableAuthorityLinuxSystem(TrustedExecutableAuthorityLinuxSystemConfiguration(Path(profile["cgroup_probe"])))
    host, boot = backend.host_identity()
    started = backend.boot_time_ns()
    configuration = _configuration(profile, output_directory, run_id, host, boot, target_cgroup, target_cgroup_id)
    runtime = activate_trusted_executable_authority_runtime(configuration, system=backend)
    try:
        session = ControllerExecutableCaptureSession(store, output_directory, profile, runtime, started, backend.boot_time_ns())
        session.require_live()
        return session
    except BaseException:
        runtime.abort("controller executable authority was not live after readiness")
        raise
