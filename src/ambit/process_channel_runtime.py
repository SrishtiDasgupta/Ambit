"""Production lifecycle coordination for the native process-lifecycle producer."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .process_channel_capture_run import (
    PROCESS_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01,
    PROCESS_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
)


PROCESS_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01 = (
    "ambit.process-channel-runtime-failure/v0.1"
)
PROCESS_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01 = (
    "ambit.process-channel-runtime-failure-manifest/v0.1"
)
PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01 = 262_144
PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01 = 100_000
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_EXPECTED_FILES = frozenset(
    {"collector.stderr", "process.jsonl", "runtime-provenance.json"}
)


class ProcessChannelRuntimeError(RuntimeError):
    """Raised when the trusted process runtime cannot produce bounded evidence."""


@dataclass(frozen=True)
class ProcessChannelRuntimeConfiguration:
    run_id: str
    output_directory: Path
    cluster_name: str
    target_cgroup: Path
    target_cgroup_id: int
    collector: Path
    bpf_object: Path
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    readiness_timeout_seconds: int
    stop_timeout_seconds: int

    def validate(self) -> None:
        if (
            not isinstance(self.run_id, str)
            or _SAFE_RUN_ID.fullmatch(self.run_id) is None
        ):
            raise ProcessChannelRuntimeError("run ID is invalid")
        if (
            not isinstance(self.cluster_name, str)
            or not self.cluster_name
            or not self.cluster_name.isascii()
            or "\x00" in self.cluster_name
        ):
            raise ProcessChannelRuntimeError("cluster name is invalid")
        for field_name in (
            "output_directory",
            "target_cgroup",
            "collector",
            "bpf_object",
        ):
            value = getattr(self, field_name)
            if (
                not isinstance(value, Path)
                or not value.is_absolute()
                or value == Path("/")
                or ".." in value.parts
            ):
                raise ProcessChannelRuntimeError(
                    f"{field_name} must be a safe absolute path"
                )
        if (
            isinstance(self.target_cgroup_id, bool)
            or not isinstance(self.target_cgroup_id, int)
            or self.target_cgroup_id < 1
            or self.target_cgroup_id > (1 << 64) - 1
        ):
            raise ProcessChannelRuntimeError("target cgroup identity is invalid")
        if (
            self.ring_capacity_bytes != PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01
            or self.drain_interval_microseconds
            != PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
        ):
            raise ProcessChannelRuntimeError(
                "process operating point is not the qualified production setting"
            )
        for field_name in ("readiness_timeout_seconds", "stop_timeout_seconds"):
            value = getattr(self, field_name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 1
                or value > 3_600
            ):
                raise ProcessChannelRuntimeError(f"{field_name} is invalid")


@dataclass(frozen=True)
class ProcessChannelCollectorLaunchRequest:
    executable: Path
    bpf_object: Path
    cluster_name: str
    target_cgroup: Path
    target_cgroup_id: int
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    partial_output: Path
    final_output: Path
    stderr_output: Path


class ProcessChannelCollectorHandle(Protocol):
    """Opaque owned handle for one native process collector."""


class ProcessChannelRuntimeSystem(Protocol):
    def cgroup_id(self, path: Path) -> int: ...

    def start_collector(
        self, request: ProcessChannelCollectorLaunchRequest
    ) -> ProcessChannelCollectorHandle: ...

    def wait_ready(
        self, handle: ProcessChannelCollectorHandle, timeout_seconds: int
    ) -> None: ...

    def request_stop(self, handle: ProcessChannelCollectorHandle) -> None: ...

    def require_live(self, handle: ProcessChannelCollectorHandle) -> None: ...

    def wait_stopped(
        self, handle: ProcessChannelCollectorHandle, timeout_seconds: int
    ) -> int: ...


@dataclass(frozen=True)
class ProcessChannelRuntimeResult:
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
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _safe_input(path: Path, field_name: str, *, directory: bool = False) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProcessChannelRuntimeError(f"{field_name} is unavailable") from exc
    expected = stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode)
    if stat.S_ISLNK(metadata.st_mode) or not expected:
        raise ProcessChannelRuntimeError(f"{field_name} is unsafe")


def _digest_file(path: Path) -> str:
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
        digest = hashlib.sha256()
        try:
            for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
                digest.update(block)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProcessChannelRuntimeError(f"cannot hash runtime input: {path}") from exc
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ProcessChannelRuntimeError(f"runtime input changed while hashing: {path}")
    return digest.hexdigest()


def _publish(path: Path, payload: bytes, mode: int = 0o600) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _file_binding(path: Path) -> dict[str, object]:
    try:
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise OSError("unsafe file")
        payload = path.read_bytes()
    except OSError as exc:
        raise ProcessChannelRuntimeError(
            f"native collector artifact is unavailable: {path.name}"
        ) from exc
    return {
        "name": path.name,
        "sha256": _sha256(payload),
        "size_bytes": len(payload),
    }


def _runtime_provenance(configuration: ProcessChannelRuntimeConfiguration) -> bytes:
    return _canonical(
        {
            "schema_version": PROCESS_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
            "run_id": configuration.run_id,
            "scope": {
                "match": "target_and_descendants",
                "target_cgroup_id": configuration.target_cgroup_id,
                "target_cgroup_path": str(configuration.target_cgroup),
            },
            "configuration": {
                "ring_capacity_bytes": configuration.ring_capacity_bytes,
                "drain_interval_microseconds": (
                    configuration.drain_interval_microseconds
                ),
            },
            "inputs": [
                {
                    "role": role,
                    "path": str(path),
                    "sha256": _digest_file(path),
                }
                for role, path in (
                    ("bpf-object", configuration.bpf_object),
                    ("collector", configuration.collector),
                )
            ],
        }
    )


def _request(
    configuration: ProcessChannelRuntimeConfiguration, partial: Path
) -> ProcessChannelCollectorLaunchRequest:
    return ProcessChannelCollectorLaunchRequest(
        executable=configuration.collector,
        bpf_object=configuration.bpf_object,
        cluster_name=configuration.cluster_name,
        target_cgroup=configuration.target_cgroup,
        target_cgroup_id=configuration.target_cgroup_id,
        ring_capacity_bytes=configuration.ring_capacity_bytes,
        drain_interval_microseconds=configuration.drain_interval_microseconds,
        partial_output=partial / "process.jsonl.partial",
        final_output=partial / "process.jsonl",
        stderr_output=partial / "collector.stderr",
    )


def _rename(partial: Path, destination: Path) -> None:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    os.rename(partial, destination)


def _retain_failure(
    *,
    partial: Path,
    destination: Path,
    run_id: str,
    failure_code: str,
    detail: str,
) -> None:
    _publish(
        partial / "runtime-failure.json",
        _canonical(
            {
                "schema_version": PROCESS_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
                "run_id": run_id,
                "failure_code": failure_code,
                "detail": detail,
            }
        ),
        0o400,
    )
    bindings = [
        _file_binding(path)
        for path in sorted(partial.iterdir(), key=lambda item: item.name)
        if path.name != "runtime-failure-manifest.json" and path.is_file()
    ]
    _publish(
        partial / "runtime-failure-manifest.json",
        _canonical(
            {
                "schema_version": (
                    PROCESS_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01
                ),
                "run_id": run_id,
                "files": bindings,
            }
        ),
        0o400,
    )
    _rename(partial, destination)


def _stop(
    system: ProcessChannelRuntimeSystem,
    handle: ProcessChannelCollectorHandle,
    timeout_seconds: int,
) -> int:
    try:
        system.request_stop(handle)
        return system.wait_stopped(handle, timeout_seconds)
    except BaseException as exc:
        raise ProcessChannelRuntimeError(
            f"collector shutdown or drain failed: {exc}"
        ) from exc


@dataclass
class ProcessChannelRuntimeSession:
    configuration: ProcessChannelRuntimeConfiguration
    system: ProcessChannelRuntimeSystem
    partial_directory: Path
    handle: ProcessChannelCollectorHandle
    _finished: bool = field(default=False, init=False)

    @property
    def is_active(self) -> bool:
        """Whether this launcher-owned collector session is still live."""

        return not self._finished

    def require_live(self) -> None:
        if self._finished:
            raise ProcessChannelRuntimeError('process runtime session is already terminal')
        self.system.require_live(self.handle)

    def stop(self) -> ProcessChannelRuntimeResult:
        if self._finished:
            raise ProcessChannelRuntimeError("process runtime session is already terminal")
        self._finished = True
        try:
            status = _stop(
                self.system,
                self.handle,
                self.configuration.stop_timeout_seconds,
            )
        except ProcessChannelRuntimeError as exc:
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="collector-shutdown-failed",
                detail=str(exc),
            )
            raise
        if status not in (0, 4):
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="collector-exit-invalid",
                detail=f"collector exit status {status}",
            )
            raise ProcessChannelRuntimeError(
                f"process collector exit status is invalid: {status}"
            )
        observed = {item.name for item in self.partial_directory.iterdir()}
        if observed != _EXPECTED_FILES:
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="native-artifact-set-incomplete",
                detail="native collector artifact set is incomplete",
            )
            raise ProcessChannelRuntimeError("native collector artifact set is incomplete")
        manifest = _canonical(
            {
                "schema_version": PROCESS_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01,
                "run_id": self.configuration.run_id,
                "files": [
                    _file_binding(self.partial_directory / name)
                    for name in sorted(_EXPECTED_FILES)
                ],
            }
        )
        _publish(self.partial_directory / "manifest.json", manifest, 0o400)
        _rename(self.partial_directory, self.configuration.output_directory)
        return ProcessChannelRuntimeResult(
            output_directory=self.configuration.output_directory,
            run_id=self.configuration.run_id,
            collector_exit_code=status,
            manifest_sha256=_sha256(manifest),
        )

    def abort(self, reason: str) -> None:
        if self._finished:
            raise ProcessChannelRuntimeError("process runtime session is already terminal")
        self._finished = True
        try:
            _stop(
                self.system,
                self.handle,
                self.configuration.stop_timeout_seconds,
            )
        finally:
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="runtime-aborted",
                detail=reason,
            )


def activate_process_channel_runtime(
    configuration: ProcessChannelRuntimeConfiguration,
    *,
    system: ProcessChannelRuntimeSystem,
) -> ProcessChannelRuntimeSession:
    """Start the process producer and return only after its readiness gate."""

    configuration.validate()
    if configuration.output_directory.exists() or configuration.output_directory.is_symlink():
        raise FileExistsError(configuration.output_directory)
    _safe_input(configuration.output_directory.parent, "output parent", directory=True)
    _safe_input(configuration.target_cgroup, "target cgroup", directory=True)
    _safe_input(configuration.collector, "collector")
    _safe_input(configuration.bpf_object, "bpf object")
    if system.cgroup_id(configuration.target_cgroup) != configuration.target_cgroup_id:
        raise ProcessChannelRuntimeError(
            "observed target cgroup identity disagrees with configuration"
        )
    partial = configuration.output_directory.parent / (
        f".{configuration.output_directory.name}.{uuid.uuid4().hex}.partial"
    )
    partial.mkdir(mode=0o700)
    handle: ProcessChannelCollectorHandle | None = None
    try:
        _publish(
            partial / "runtime-provenance.json",
            _runtime_provenance(configuration),
            0o400,
        )
        handle = system.start_collector(_request(configuration, partial))
        try:
            system.wait_ready(handle, configuration.readiness_timeout_seconds)
        except BaseException as exc:
            cleanup_failure: BaseException | None = None
            try:
                _stop(system, handle, configuration.stop_timeout_seconds)
            except BaseException as cleanup_exc:
                cleanup_failure = cleanup_exc
            _retain_failure(
                partial=partial,
                destination=configuration.output_directory,
                run_id=configuration.run_id,
                failure_code=(
                    "collector-readiness-cleanup-failed"
                    if cleanup_failure is not None
                    else "collector-readiness-failed"
                ),
                detail=(
                    f"{exc}; cleanup failed: {cleanup_failure}"
                    if cleanup_failure is not None
                    else str(exc)
                ),
            )
            if cleanup_failure is not None:
                raise ProcessChannelRuntimeError(
                    "process collector readiness cleanup failed"
                ) from cleanup_failure
            raise ProcessChannelRuntimeError(
                "process collector readiness failed"
            ) from exc
        return ProcessChannelRuntimeSession(configuration, system, partial, handle)
    except ProcessChannelRuntimeError:
        raise
    except BaseException as exc:
        try:
            if handle is not None:
                _stop(system, handle, configuration.stop_timeout_seconds)
            _retain_failure(
                partial=partial,
                destination=configuration.output_directory,
                run_id=configuration.run_id,
                failure_code="collector-start-failed",
                detail=str(exc),
            )
        except BaseException:
            if partial.exists():
                shutil.rmtree(partial, ignore_errors=True)
        raise ProcessChannelRuntimeError("process collector activation failed") from exc
