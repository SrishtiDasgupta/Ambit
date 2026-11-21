"""Owned three-producer subtree capture with loss-preserving semantic replay.

The caller supplies a frozen launch-plan digest. This module does not enroll a
controller or declare complete job-graph coverage.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .controller_capture import _canonical
from .trusted_capture_inputs import trusted_file
from .controller_process_capture import _manifest
from .network_channel_capture import NetworkChannelComponentRole as Role
from .network_channel_dynamic_capture import DynamicNetworkComponent, build_dynamic_network_capture
from .network_socket_record_decoder import SOCKET_PATH_CONTEXT_SENSOR_VERSION
from .process_channel_capture_run import _read as read_stream
from .production_native_run_evidence import _file
from .schemas.network_sensor_records import NetworkSensorContext, NetworkSensorScopeMatch, NetworkSensorScopeType
from .storage.jsonl_network_sensor_records import encode_network_sensor_record, decode_network_sensor_record

ROLES = tuple(sorted(role.value for role in Role))
SCHEMA = "ambit.network-dynamic-runtime-configuration/v0.1"
NATIVE_FILES = {"context.jsonl", "events.raw", "terminal.json", "collector.stderr"}


class DynamicNetworkSystem(Protocol):
    def now(self) -> int: ...
    def scope_id(self, path: Path) -> int: ...
    def scope_empty(self, path: Path) -> bool: ...
    def start(self, role: str, config: dict, directory: Path) -> object: ...
    def ready(self, handle: object, timeout: int) -> None: ...
    def live(self, handle: object) -> bool: ...
    def context(self, handle: object, config: dict, started: int) -> NetworkSensorContext: ...
    def request_stop(self, handle: object) -> None: ...
    def wait_stopped(self, handle: object, timeout: int) -> int: ...


def decode_dynamic_network_configuration(payload: bytes) -> dict:
    value = json.loads(payload)
    fields = {"schema_version", "run_id", "cluster_name", "launch_plan_sha256", "target_cgroup", "target_cgroup_id",
              "dns_server_port", "readiness_timeout_seconds", "stop_timeout_seconds", "producers"}
    def path(text: object) -> bool:
        return (isinstance(text, str) and Path(text).is_absolute() and str(Path(text)) == text
                and ".." not in Path(text).parts and "\0" not in text)
    def digest(text: object) -> bool:
        return isinstance(text, str) and re.fullmatch(r"[0-9a-f]{64}", text) is not None
    if (not isinstance(value, dict) or set(value) != fields or value["schema_version"] != SCHEMA
            or _canonical(value) != payload or not isinstance(value["run_id"], str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value["run_id"]) is None
            or not isinstance(value["cluster_name"], str)
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value["cluster_name"]) is None
            or not digest(value["launch_plan_sha256"]) or not path(value["target_cgroup"])
            or not Path(value["target_cgroup"]).is_relative_to("/sys/fs/cgroup")
            or value["target_cgroup"] == "/sys/fs/cgroup"
            or not isinstance(value["producers"], dict) or set(value["producers"]) != set(ROLES)):
        raise ValueError("dynamic network configuration is invalid")
    for key, maximum in (("target_cgroup_id", 2**64 - 1), ("dns_server_port", 65535),
                         ("readiness_timeout_seconds", 3600), ("stop_timeout_seconds", 3600)):
        if type(value[key]) is not int or not 1 <= value[key] <= maximum:
            raise ValueError("dynamic network operating point is invalid")
    for producer in value["producers"].values():
        if (not isinstance(producer, dict) or set(producer) != {"collector", "collector_sha256", "bpf_object", "bpf_object_sha256"}
                or any(not path(producer[key]) or not Path(producer[key]).is_relative_to("/opt/ambit")
                       or not digest(producer[key + "_sha256"]) for key in ("collector", "bpf_object"))):
            raise ValueError("dynamic network producer declaration is invalid")
    return value


def _artifacts(config: dict) -> None:
    for producer in config["producers"].values():
        for name, mode in (("collector", 0o555), ("bpf_object", 0o444)):
            if hashlib.sha256(trusted_file(Path(producer[name]), mode=mode)).hexdigest() != producer[name + "_sha256"]:
                raise ValueError("dynamic network producer digest disagrees")


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload); stream.flush(); os.fsync(stream.fileno())


def _read(path: Path) -> bytes:
    return _file(path, read=True)


def _directory(path: Path, uid: int) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & 0o022:
        raise ValueError("dynamic network evidence directory is unsafe")


def _context_matches(context: object, config: dict, role: str, ready: int) -> None:
    if (not isinstance(context, NetworkSensorContext) or context.collector_euid != 0
            or context.cluster_name != config["cluster_name"]
            or context.target_cgroup_path != config["target_cgroup"]
            or context.target_cgroup_id != config["target_cgroup_id"]
            or context.scope_type is not NetworkSensorScopeType.CGROUP_V2
            or context.scope_match is not NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
            or (context.sensor_version == SOCKET_PATH_CONTEXT_SENSOR_VERSION)
                != (bool(config.get('unix_socket_path_context')) and role != 'dns')
            or context.ring_buffer_capacity_bytes != 4194304
            or context.drain_interval_microseconds != (25000 if role == "dns" else 100000)
            or context.sensor_binary_sha256 != config["producers"][role]["collector_sha256"]
            or context.started_boot_ns > ready):
        raise ValueError("dynamic network context or capture interval disagrees")


def _stop_all(system: DynamicNetworkSystem, handles: dict, timeout: int) -> dict:
    errors, exits = [], {}
    for role, handle in handles.items():
        try:
            system.request_stop(handle)
        except BaseException as exc:
            errors.append(exc)
    for role, handle in handles.items():
        try:
            exits[role] = system.wait_stopped(handle, timeout)
        except BaseException as exc:
            errors.append(exc)
    if errors:
        raise ValueError("dynamic network collector shutdown failed") from errors[0]
    return exits


def _replay(root: Path, expected_configuration_sha256: str) -> dict:
    payload = _read(root / "configuration.json")
    if hashlib.sha256(payload).hexdigest() != expected_configuration_sha256:
        raise ValueError("dynamic network configuration digest disagrees")
    config = decode_dynamic_network_configuration(payload)
    _artifacts(config)
    timing_payload = _read(root / "timing.json")
    timing = json.loads(timing_payload)
    fields = {"ready", "workload_finished", "stop_requested", "stop_completed", "exit_codes", "scope_empty"}
    if (not isinstance(timing, dict) or set(timing) != fields or _canonical(timing) != timing_payload
            or timing["scope_empty"] is not True
            or any(type(timing[key]) is not int or timing[key] < 0 for key in ("ready", "workload_finished", "stop_requested", "stop_completed"))
            or not timing["ready"] <= timing["workload_finished"] <= timing["stop_requested"] <= timing["stop_completed"]
            or not isinstance(timing["exit_codes"], dict) or set(timing["exit_codes"]) != set(ROLES)
            or any(type(code) is not int or code not in (0, 1) for code in timing["exit_codes"].values())):
        raise ValueError("dynamic network capture interval or exit is invalid")
    components = []
    for role in ROLES:
        directory = root / role
        if {path.name for path in directory.iterdir()} != NATIVE_FILES:
            raise ValueError("dynamic network native inventory disagrees")
        context = decode_network_sensor_record(_read(directory / "context.jsonl"))
        _context_matches(context, config, role, timing["ready"])
        components.append(DynamicNetworkComponent(Role(role), context,
            read_stream(directory / "events.raw", "dynamic network native events", allow_empty=True),
            _read(directory / "terminal.json")))
    capture = build_dynamic_network_capture(tuple(components))
    # DNS outcome timestamps describe the query actor. Check response timestamps
    # separately so a later response cannot hide outside the stopped interval.
    if (any(item.event.common.boot_ns > timing["stop_completed"] for item in capture.events)
            or any(item.response_boot_ns > timing["stop_completed"] for item in capture.dns.records)):
        raise ValueError("dynamic network event exceeds capture interval")
    failed = sorted(set(role.value for role in capture.failed_roles)
                    | {role for role, code in timing["exit_codes"].items() if code != 0})
    return {"schema_version": "ambit.network-dynamic-runtime/v0.1", "run_id": config["run_id"],
        "launch_plan_sha256": config["launch_plan_sha256"], "configuration_sha256": expected_configuration_sha256,
        "network_channel_clean": not failed, "failed_roles": failed, "event_count": len(capture.events),
        "dns_wire_query_count": len(capture.dns.query_attempts),
        "dns_terminal": json.loads(capture.dns.terminal_payload),
        "source_manifests": {role: {name: _file(root / role / name) for name in sorted(NATIVE_FILES)} for role in ROLES},
        **timing, "full_workflow_qualified": False, "verification": "pass"}


def verify_dynamic_network(directory: Path, *, expected_manifest_sha256: str,
                           expected_configuration_sha256: str, trusted_uid: int = 0) -> dict:
    _directory(directory, trusted_uid)
    if {path.name for path in directory.iterdir()} != set(ROLES) | {"configuration.json", "timing.json", "summary.json", "SHA256SUMS"}:
        raise ValueError("dynamic network package is not sealed")
    marker = _read(directory / "SHA256SUMS")
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, trusted_uid):
        raise ValueError("dynamic network manifest disagrees")
    report = _replay(directory, expected_configuration_sha256)
    if _read(directory / "summary.json") != _canonical(report) or marker != _manifest(directory, trusted_uid):
        raise ValueError("dynamic network semantic replay disagrees")
    return {**report, "manifest_sha256": expected_manifest_sha256}


@dataclass
class DynamicNetworkSession:
    root: Path
    config: dict
    system: DynamicNetworkSystem
    handles: dict
    ready: int
    trusted_uid: int
    active: bool = True

    def require_live(self) -> None:
        if not self.active or any(self.system.live(handle) is not True for handle in self.handles.values()):
            raise ValueError("dynamic network collector exited before finalization")
        if self.system.scope_id(Path(self.config["target_cgroup"])) != self.config["target_cgroup_id"]:
            raise ValueError("dynamic network cgroup identity changed")

    def require_ready_before(self, enrolled_boottime_ns: int) -> None:
        self.require_live()
        if type(enrolled_boottime_ns) is not int or enrolled_boottime_ns < self.ready:
            raise ValueError("dynamic network readiness follows enrollment")

    def abort(self, reason: str) -> None:
        if (self.root / "SHA256SUMS").exists():
            return
        try:
            if self.active:
                self.active = False
                _stop_all(self.system, self.handles, self.config["stop_timeout_seconds"])
        finally:
            if not (self.root / "failure.json").exists():
                _write(self.root / "failure.json", _canonical({"reason": reason, "run_id": self.config["run_id"]}))

    def stop(self, *, workload_finished_boottime_ns: int) -> dict:
        self.require_live()
        if (type(workload_finished_boottime_ns) is not int or workload_finished_boottime_ns < self.ready
                or self.system.scope_empty(Path(self.config["target_cgroup"])) is not True):
            raise ValueError("dynamic network scope is populated or completion interval invalid")
        requested = self.system.now()
        try:
            self.active = False
            exits = _stop_all(self.system, self.handles, self.config["stop_timeout_seconds"])
            completed = self.system.now()
            _write(self.root / "timing.json", _canonical({"ready": self.ready,
                "workload_finished": workload_finished_boottime_ns, "stop_requested": requested,
                "stop_completed": completed, "exit_codes": exits, "scope_empty": True}))
            for role in ROLES:
                for name in NATIVE_FILES:
                    path = self.root / role / name
                    info = path.lstat()
                    if not stat.S_ISREG(info.st_mode) or info.st_uid != self.trusted_uid or info.st_nlink != 1:
                        raise ValueError("dynamic network native file is unsafe")
                    path.chmod(0o400)
            config_sha = hashlib.sha256(_canonical(self.config)).hexdigest()
            report = _replay(self.root, config_sha)
            _write(self.root / "summary.json", _canonical(report))
            marker = _manifest(self.root, self.trusted_uid)
            _write(self.root / "SHA256SUMS", marker)
            return {**report, "manifest_sha256": hashlib.sha256(marker).hexdigest()}
        except BaseException:
            self.abort("dynamic network finalization failed")
            raise


def activate_dynamic_network(*, configuration: dict, destination: Path,
                             system: DynamicNetworkSystem, trusted_uid: int = 0) -> DynamicNetworkSession:
    payload = _canonical(configuration)
    config = decode_dynamic_network_configuration(payload)
    _artifacts(config)
    target = Path(config["target_cgroup"])
    if system.scope_id(target) != config["target_cgroup_id"] or system.scope_empty(target) is not True:
        raise ValueError("dynamic network initial scope is unsafe or populated")
    _directory(destination.parent, trusted_uid)
    destination.mkdir(mode=0o700)
    _write(destination / "configuration.json", payload)
    session = DynamicNetworkSession(destination, config, system, {}, 0, trusted_uid)
    try:
        for role in ROLES:
            directory = destination / role
            directory.mkdir(mode=0o700)
            started = system.now()
            handle = system.start(role, config, directory)
            session.handles[role] = handle
            system.ready(handle, config["readiness_timeout_seconds"])
            _write(directory / "context.jsonl", encode_network_sensor_record(system.context(handle, config, started)))
        session.ready = system.now()
        contexts = [decode_network_sensor_record(_read(destination / role / "context.jsonl")) for role in ROLES]
        for role, context in zip(ROLES, contexts):
            _context_matches(context, config, role, session.ready)
        if (len({context.sensor_instance_id for context in contexts}) != 3
                or len({(context.cluster_name, context.node_name, context.boot_id,
                         context.kernel_release, context.btf_sha256) for context in contexts}) != 1):
            raise ValueError("dynamic network producer host or instance disagrees")
        session.require_live()
        return session
    except BaseException:
        session.abort("dynamic network activation failed")
        raise
