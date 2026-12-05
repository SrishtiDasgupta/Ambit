"""Production lifecycle coordination for the native filesystem producer."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from .filesystem_channel_capture_run import (
    FILESYSTEM_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01,
    FILESYSTEM_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
)
from .filesystem_sensor_abi import FILESYSTEM_SENSOR_PATH_CAPACITY_V01
from .schemas.filesystem_sensor_records import (
    FILESYSTEM_CAPTURE_CONTRACT_V01,
    FilesystemSensorContext,
    FilesystemSensorScopeMatch,
    FilesystemSensorScopeType,
)
from .storage.jsonl_filesystem_sensor_records import encode_filesystem_sensor_record


FILESYSTEM_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01 = (
    "ambit.filesystem-channel-runtime-failure/v0.1"
)
FILESYSTEM_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01 = (
    "ambit.filesystem-channel-runtime-failure-manifest/v0.1"
)
FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01 = 262_144
OBSERVER_FILESYSTEM_RING_CAPACITIES = (FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01, 4_194_304, 16_777_216, 64 << 20, 128 << 20)
FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01 = 1_000
_EXPECTED = {
    "collector-terminal.json",
    "collector.stderr",
    "context.jsonl",
    "filesystem.raw",
    "runtime-provenance.json",
}
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class FilesystemChannelRuntimeError(RuntimeError):
    """Raised when the trusted filesystem runtime cannot retain bounded evidence."""


@dataclass(frozen=True)
class FilesystemChannelRuntimeConfiguration:
    run_id: str
    output_directory: Path
    cluster_name: str
    target_cgroup: Path
    target_cgroup_id: int
    collector: Path
    bpf_object: Path
    ring_capacity_bytes: int = FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01
    drain_interval_microseconds: int = FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
    readiness_timeout_seconds: int = 10
    stop_timeout_seconds: int = 15

    def validate(self) -> None:
        self._validate_operating_point((FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01,))

    def validate_observer_candidate(self) -> None:
        """Validate the explicit observer trial; this establishes no platform claim."""
        self._validate_operating_point(OBSERVER_FILESYSTEM_RING_CAPACITIES)

    def _validate_operating_point(self, ring_capacities: tuple[int, ...]) -> None:
        if (
            not isinstance(self.run_id, str)
            or _SAFE_RUN_ID.fullmatch(self.run_id) is None
        ):
            raise FilesystemChannelRuntimeError("run ID is invalid")
        if (
            not isinstance(self.cluster_name, str)
            or not self.cluster_name
            or not self.cluster_name.isascii()
            or "\x00" in self.cluster_name
        ):
            raise FilesystemChannelRuntimeError("cluster name is invalid")
        for name in ("output_directory", "target_cgroup", "collector", "bpf_object"):
            path = getattr(self, name)
            if (
                not isinstance(path, Path)
                or not path.is_absolute()
                or path == Path("/")
                or ".." in path.parts
            ):
                raise FilesystemChannelRuntimeError(f"{name} is invalid")
        if (
            isinstance(self.target_cgroup_id, bool)
            or not isinstance(self.target_cgroup_id, int)
            or not 1 <= self.target_cgroup_id <= (1 << 64) - 1
        ):
            raise FilesystemChannelRuntimeError("target cgroup ID is invalid")
        if (
            type(self.ring_capacity_bytes) is not int
            or self.ring_capacity_bytes not in ring_capacities
            or self.drain_interval_microseconds
            != FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
        ):
            raise FilesystemChannelRuntimeError(
                "filesystem operating point is not the qualified production setting"
            )
        for name in ("readiness_timeout_seconds", "stop_timeout_seconds"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 3600
            ):
                raise FilesystemChannelRuntimeError(f"{name} is invalid")


@dataclass(frozen=True)
class FilesystemChannelCollectorLaunchRequest:
    executable: Path
    bpf_object: Path
    target_cgroup: Path
    target_cgroup_id: int
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    raw_output: Path
    terminal_output: Path
    stderr_output: Path


class FilesystemChannelCollectorHandle(Protocol):
    """Opaque owned native-collector handle."""


@dataclass(frozen=True)
class FilesystemChannelPlatformIdentity:
    node_name: str
    effective_user_id: int
    boot_id: str
    kernel_release: str
    btf_sha256: str


class FilesystemChannelRuntimeSystem(Protocol):
    def cgroup_id(self, path: Path) -> int: ...
    def boot_time_ns(self) -> int: ...
    def platform_identity(self) -> FilesystemChannelPlatformIdentity: ...
    def start_collector(
        self, request: FilesystemChannelCollectorLaunchRequest
    ) -> FilesystemChannelCollectorHandle: ...
    def collector_pid(self, handle: FilesystemChannelCollectorHandle) -> int: ...
    def wait_ready(
        self, handle: FilesystemChannelCollectorHandle, timeout_seconds: int
    ) -> None: ...
    def request_stop(self, handle: FilesystemChannelCollectorHandle) -> None: ...
    def wait_stopped(
        self, handle: FilesystemChannelCollectorHandle, timeout_seconds: int
    ) -> int: ...


@dataclass(frozen=True)
class FilesystemChannelRuntimeResult:
    output_directory: Path
    run_id: str
    collector_exit_code: int
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise FilesystemChannelRuntimeError(
            f"cannot read runtime artifact: {path.name}"
        ) from exc
    if (
        (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        )
        != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        )
        or len(payload) != before.st_size
        or (not payload and not allow_empty)
    ):
        raise FilesystemChannelRuntimeError(f"runtime artifact is invalid: {path.name}")
    return payload


def _digest(path: Path) -> str:
    return _sha(_read(path))


def _safe_input(path: Path, label: str, *, directory: bool = False) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise FilesystemChannelRuntimeError(f"{label} is unavailable") from exc
    expected = (
        stat.S_ISDIR(metadata.st_mode)
        if directory
        else stat.S_ISREG(metadata.st_mode)
    )
    if stat.S_ISLNK(metadata.st_mode) or not expected:
        raise FilesystemChannelRuntimeError(f"{label} is unsafe")


def _publish(path: Path, payload: bytes, mode: int = 0o400) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _binding(path: Path) -> dict[str, object]:
    payload = _read(path, allow_empty=path.name.endswith(".stderr"))
    return {"name": path.name, "sha256": _sha(payload), "size_bytes": len(payload)}


def _request(
    configuration: FilesystemChannelRuntimeConfiguration,
    partial: Path,
) -> FilesystemChannelCollectorLaunchRequest:
    return FilesystemChannelCollectorLaunchRequest(
        configuration.collector,
        configuration.bpf_object,
        configuration.target_cgroup,
        configuration.target_cgroup_id,
        configuration.ring_capacity_bytes,
        configuration.drain_interval_microseconds,
        partial / "filesystem.raw",
        partial / "collector-terminal.json",
        partial / "collector.stderr",
    )


def _runtime_provenance(configuration: FilesystemChannelRuntimeConfiguration) -> bytes:
    return _canonical(
        {
            "schema_version": FILESYSTEM_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
            "run_id": configuration.run_id,
            "scope": {
                "match": "target_and_descendants",
                "target_cgroup_id": configuration.target_cgroup_id,
                "target_cgroup_path": str(configuration.target_cgroup),
            },
            "configuration": {
                "ring_capacity_bytes": configuration.ring_capacity_bytes,
                "drain_interval_microseconds": configuration.drain_interval_microseconds,
            },
            "inputs": [
                {"role": role, "path": str(path), "sha256": _digest(path)}
                for role, path in (
                    ("bpf-object", configuration.bpf_object),
                    ("collector", configuration.collector),
                )
            ],
        }
    )


def _context(
    configuration: FilesystemChannelRuntimeConfiguration,
    collector_pid: int,
    started_at: datetime,
    started_boot_ns: int,
    platform: FilesystemChannelPlatformIdentity,
) -> FilesystemSensorContext:
    return FilesystemSensorContext(
        sensor_instance_id=f"filesystem-sensor:{uuid.uuid4()}",
        cluster_name=configuration.cluster_name,
        node_name=platform.node_name,
        collector_pid=collector_pid,
        collector_euid=platform.effective_user_id,
        boot_id=platform.boot_id,
        sensor_name="ambit-filesystem-collector",
        sensor_version="0.1",
        sensor_binary_sha256=_digest(configuration.collector),
        kernel_release=platform.kernel_release,
        btf_sha256=platform.btf_sha256,
        capture_contract=FILESYSTEM_CAPTURE_CONTRACT_V01,
        scope_type=FilesystemSensorScopeType.CGROUP_V2,
        scope_match=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=configuration.ring_capacity_bytes,
        drain_interval_microseconds=configuration.drain_interval_microseconds,
        maximum_path_bytes=FILESYSTEM_SENSOR_PATH_CAPACITY_V01,
        target_cgroup_id=configuration.target_cgroup_id,
        target_cgroup_path=str(configuration.target_cgroup),
        started_at_utc=started_at,
        started_boot_ns=started_boot_ns,
    )


def _stop(
    system: FilesystemChannelRuntimeSystem,
    handle: FilesystemChannelCollectorHandle,
    timeout: int,
) -> int:
    system.request_stop(handle)
    return system.wait_stopped(handle, timeout)


def _rename(partial: Path, destination: Path) -> None:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    os.rename(partial, destination)


def _retain_failure(
    partial: Path,
    destination: Path,
    run_id: str,
    code: str,
    detail: str,
) -> None:
    _publish(
        partial / "runtime-failure.json",
        _canonical(
            {
                "schema_version": FILESYSTEM_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
                "run_id": run_id,
                "failure_code": code,
                "detail": detail,
            }
        ),
    )
    files = [
        _binding(path)
        for path in sorted(partial.iterdir(), key=lambda item: item.name)
        if path.is_file() and path.name != "runtime-failure-manifest.json"
    ]
    _publish(
        partial / "runtime-failure-manifest.json",
        _canonical(
            {
                "schema_version": FILESYSTEM_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01,
                "run_id": run_id,
                "files": files,
            }
        ),
    )
    _rename(partial, destination)


@dataclass
class FilesystemChannelRuntimeSession:
    configuration: FilesystemChannelRuntimeConfiguration
    system: FilesystemChannelRuntimeSystem
    partial_directory: Path
    handle: FilesystemChannelCollectorHandle
    _finished: bool = field(default=False, init=False)

    @property
    def is_active(self) -> bool:
        """Whether this launcher-owned collector session is still live."""

        return not self._finished

    def stop(self) -> FilesystemChannelRuntimeResult:
        if self._finished:
            raise FilesystemChannelRuntimeError("filesystem runtime is already terminal")
        self._finished = True
        try:
            status = _stop(
                self.system,
                self.handle,
                self.configuration.stop_timeout_seconds,
            )
        except BaseException as exc:
            _retain_failure(
                self.partial_directory,
                self.configuration.output_directory,
                self.configuration.run_id,
                "collector-shutdown-failed",
                str(exc),
            )
            raise FilesystemChannelRuntimeError(
                "filesystem collector shutdown failed"
            ) from exc
        if status not in (0, 1):
            _retain_failure(
                self.partial_directory,
                self.configuration.output_directory,
                self.configuration.run_id,
                "collector-exit-invalid",
                f"collector exit status {status}",
            )
            raise FilesystemChannelRuntimeError(
                f"filesystem collector exit status is invalid: {status}"
            )
        if {path.name for path in self.partial_directory.iterdir()} != _EXPECTED:
            _retain_failure(
                self.partial_directory,
                self.configuration.output_directory,
                self.configuration.run_id,
                "native-artifact-set-incomplete",
                "native collector artifact set is incomplete",
            )
            raise FilesystemChannelRuntimeError("native collector artifact set is incomplete")
        manifest = _canonical(
            {
                "schema_version": FILESYSTEM_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01,
                "run_id": self.configuration.run_id,
                "files": [
                    _binding(self.partial_directory / name)
                    for name in sorted(_EXPECTED)
                ],
            }
        )
        _publish(self.partial_directory / "manifest.json", manifest)
        _rename(self.partial_directory, self.configuration.output_directory)
        return FilesystemChannelRuntimeResult(
            self.configuration.output_directory,
            self.configuration.run_id,
            status,
            _sha(manifest),
        )

    def abort(self, reason: str) -> None:
        if self._finished:
            raise FilesystemChannelRuntimeError("filesystem runtime is already terminal")
        self._finished = True
        try:
            _stop(self.system, self.handle, self.configuration.stop_timeout_seconds)
        finally:
            _retain_failure(
                self.partial_directory,
                self.configuration.output_directory,
                self.configuration.run_id,
                "runtime-aborted",
                reason,
            )


def activate_filesystem_channel_runtime(
    configuration: FilesystemChannelRuntimeConfiguration,
    *,
    system: FilesystemChannelRuntimeSystem,
) -> FilesystemChannelRuntimeSession:
    """Start the admitted filesystem producer and return after readiness."""

    configuration.validate()
    if (
        configuration.output_directory.exists()
        or configuration.output_directory.is_symlink()
    ):
        raise FileExistsError(configuration.output_directory)
    _safe_input(configuration.output_directory.parent, "output parent", directory=True)
    _safe_input(configuration.target_cgroup, "target cgroup", directory=True)
    _safe_input(configuration.collector, "collector")
    _safe_input(configuration.bpf_object, "bpf object")
    if system.cgroup_id(configuration.target_cgroup) != configuration.target_cgroup_id:
        raise FilesystemChannelRuntimeError("target cgroup identity disagrees")
    partial = configuration.output_directory.parent / (
        f".{configuration.output_directory.name}.{uuid.uuid4().hex}.partial"
    )
    partial.mkdir(mode=0o700)
    handle: FilesystemChannelCollectorHandle | None = None
    try:
        _publish(partial / "runtime-provenance.json", _runtime_provenance(configuration))
        started_at = datetime.now(timezone.utc)
        started_boot_ns = system.boot_time_ns()
        handle = system.start_collector(_request(configuration, partial))
        context = _context(
            configuration,
            system.collector_pid(handle),
            started_at,
            started_boot_ns,
            system.platform_identity(),
        )
        _publish(partial / "context.jsonl", encode_filesystem_sensor_record(context))
        system.wait_ready(handle, configuration.readiness_timeout_seconds)
        return FilesystemChannelRuntimeSession(configuration, system, partial, handle)
    except BaseException as exc:
        try:
            if handle is not None:
                _stop(system, handle, configuration.stop_timeout_seconds)
            _retain_failure(
                partial,
                configuration.output_directory,
                configuration.run_id,
                "collector-activation-failed",
                str(exc),
            )
        except BaseException:
            shutil.rmtree(partial, ignore_errors=True)
        if isinstance(exc, FilesystemChannelRuntimeError):
            raise
        raise FilesystemChannelRuntimeError("filesystem collector activation failed") from exc
