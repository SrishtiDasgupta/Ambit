"""Production lifecycle coordination for the native network-service producers.

The coordinator owns ordering, evidence publication, and failure retention.  A
separate system backend owns privileged process operations so that the lifecycle is
portable-testable without pretending those tests establish Linux qualification.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .network_channel_capture import NetworkChannelComponentRole
from .network_channel_capture_run import (
    NETWORK_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorScopeMatch,
)
from .storage.jsonl_network_sensor_records import encode_network_sensor_record


NETWORK_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01 = (
    "ambit.network-channel-runtime-provenance/v0.1"
)
NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01 = (
    "ambit.network-channel-runtime-failure/v0.1"
)
NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01 = (
    "ambit.network-channel-runtime-failure-manifest/v0.1"
)
_MAX_U32 = (1 << 32) - 1
_MAX_U64 = (1 << 64) - 1
_EXPECTED_FILES = frozenset(
    {
        "context.jsonl",
        "dns.raw",
        "dns.stderr",
        "dns.terminal.json",
        "runtime-provenance.json",
        "socket-connect-shutdown.raw",
        "socket-connect-shutdown.stderr",
        "socket-connect-shutdown.terminal.json",
        "socket-lifecycle-transfer.raw",
        "socket-lifecycle-transfer.stderr",
        "socket-lifecycle-transfer.terminal.json",
    }
)


class NetworkChannelRuntimeError(RuntimeError):
    """Raised when the trusted production network runtime fails closed."""


def _integer(value: object, field_name: str, maximum: int) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 1
        or value > maximum
    ):
        raise NetworkChannelRuntimeError(f"{field_name} is invalid")
    return value


@dataclass(frozen=True)
class NetworkChannelDnsSubject:
    """Frozen subject attribution admitted by the qualified DNS v0.1 producer."""

    pid: int
    tgid: int
    uid: int
    gid: int
    comm: str
    network_namespace_inode: int
    server_port: int
    process_start_ticks: int

    def __post_init__(self) -> None:
        _integer(self.pid, "DNS subject PID", _MAX_U32)
        _integer(self.tgid, "DNS subject TGID", _MAX_U32)
        for field_name in ("uid", "gid"):
            value = getattr(self, field_name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
                or value > _MAX_U32
            ):
                raise NetworkChannelRuntimeError(
                    f"DNS subject {field_name} is invalid"
                )
        if (
            not isinstance(self.comm, str)
            or not self.comm
            or not self.comm.isascii()
            or len(self.comm.encode("ascii")) > 16
            or "\x00" in self.comm
        ):
            raise NetworkChannelRuntimeError("DNS subject comm is invalid")
        _integer(
            self.network_namespace_inode,
            "DNS subject network namespace",
            _MAX_U64,
        )
        _integer(self.process_start_ticks, "DNS subject process start", _MAX_U64)
        if (
            isinstance(self.server_port, bool)
            or not isinstance(self.server_port, int)
            or self.server_port < 1
            or self.server_port > 65_535
        ):
            raise NetworkChannelRuntimeError("DNS server port is invalid")


@dataclass(frozen=True)
class NetworkChannelRuntimeConfiguration:
    """Immutable inputs for one production network collector session."""

    run_id: str
    output_directory: Path
    context: NetworkSensorContext
    target_cgroup: Path
    socket_lifecycle_transfer_collector: Path
    socket_lifecycle_transfer_bpf: Path
    socket_connect_shutdown_collector: Path
    socket_connect_shutdown_bpf: Path
    dns_collector: Path
    dns_bpf: Path
    dns_subject: NetworkChannelDnsSubject
    readiness_timeout_seconds: int
    stop_timeout_seconds: int
    target_cgroup_id: int | None = None

    def validate(self) -> None:
        if (
            not isinstance(self.run_id, str)
            or not self.run_id.strip()
            or self.run_id != self.run_id.strip()
            or "\x00" in self.run_id
        ):
            raise NetworkChannelRuntimeError("run ID is invalid")
        if not isinstance(self.context, NetworkSensorContext):
            raise NetworkChannelRuntimeError("network context is invalid")
        if self.context.scope_match is not NetworkSensorScopeMatch.EXACT:
            raise NetworkChannelRuntimeError(
                "production runtime currently admits only exact cgroup scope"
            )
        effective_id = (
            self.context.target_cgroup_id
            if self.target_cgroup_id is None
            else _integer(self.target_cgroup_id, "target cgroup identity", _MAX_U64)
        )
        if effective_id != self.context.target_cgroup_id:
            raise NetworkChannelRuntimeError("target cgroup identity disagrees with context")
        if self.context.target_cgroup_path != str(self.target_cgroup):
            raise NetworkChannelRuntimeError("target cgroup path disagrees with context")
        for field_name in (
            "output_directory",
            "target_cgroup",
            "socket_lifecycle_transfer_collector",
            "socket_lifecycle_transfer_bpf",
            "socket_connect_shutdown_collector",
            "socket_connect_shutdown_bpf",
            "dns_collector",
            "dns_bpf",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, Path) or not value.is_absolute():
                raise NetworkChannelRuntimeError(f"{field_name} must be absolute")
        for field_name in ("readiness_timeout_seconds", "stop_timeout_seconds"):
            _integer(getattr(self, field_name), field_name, 3_600)
        if not isinstance(self.dns_subject, NetworkChannelDnsSubject):
            raise NetworkChannelRuntimeError("DNS subject is invalid")


@dataclass(frozen=True)
class NetworkChannelCollectorLaunchRequest:
    role: NetworkChannelComponentRole
    executable: Path
    bpf_object: Path
    target_cgroup: Path
    target_cgroup_id: int
    raw_output: Path
    terminal_output: Path
    stderr_output: Path
    dns_subject: NetworkChannelDnsSubject | None = None


class NetworkChannelCollectorHandle(Protocol):
    """Opaque owned handle for one native producer."""


class NetworkChannelRuntimeSystem(Protocol):
    """Privileged system operations used by the production coordinator."""

    def start_collector(
        self, request: NetworkChannelCollectorLaunchRequest
    ) -> NetworkChannelCollectorHandle: ...

    def wait_ready(
        self, handle: NetworkChannelCollectorHandle, timeout_seconds: int
    ) -> None: ...

    def request_stop(self, handle: NetworkChannelCollectorHandle) -> None: ...

    def wait_stopped(
        self, handle: NetworkChannelCollectorHandle, timeout_seconds: int
    ) -> int: ...


@dataclass(frozen=True)
class NetworkChannelRuntimeResult:
    output_directory: Path
    run_id: str
    collector_exit_codes: tuple[int, int, int]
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


def _digest_file(path: Path) -> str:
    try:
        before = path.lstat()
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            digest = hashlib.sha256()
            for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
                digest.update(block)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelRuntimeError(f"cannot hash runtime input: {path}") from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
    ):
        raise NetworkChannelRuntimeError(f"runtime input changed while hashing: {path}")
    return digest.hexdigest()


def _safe_input(path: Path, field_name: str, *, directory: bool = False) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise NetworkChannelRuntimeError(f"{field_name} is unavailable") from exc
    expected = stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode)
    if stat.S_ISLNK(metadata.st_mode) or not expected:
        raise NetworkChannelRuntimeError(f"{field_name} is unsafe")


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
        raise NetworkChannelRuntimeError(
            f"native collector artifact is unavailable: {path.name}"
        ) from exc
    return {
        "name": path.name,
        "sha256": _sha256(payload),
        "size_bytes": len(payload),
    }


def _configuration_provenance(
    configuration: NetworkChannelRuntimeConfiguration,
) -> bytes:
    subject = configuration.dns_subject
    return _canonical(
        {
            "schema_version": NETWORK_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
            "run_id": configuration.run_id,
            "scope": {
                "match": "exact",
                "target_cgroup_id": configuration.context.target_cgroup_id,
                "target_cgroup_path": str(configuration.target_cgroup),
            },
            "dns_subject": {
                "pid": subject.pid,
                "tgid": subject.tgid,
                "uid": subject.uid,
                "gid": subject.gid,
                "comm": subject.comm,
                "network_namespace_inode": subject.network_namespace_inode,
                "server_port": subject.server_port,
                "process_start_ticks": subject.process_start_ticks,
            },
            "inputs": [
                {
                    "role": role,
                    "path": str(path),
                    "sha256": _digest_file(path),
                }
                for role, path in (
                    (
                        "socket-lifecycle-transfer-collector",
                        configuration.socket_lifecycle_transfer_collector,
                    ),
                    (
                        "socket-lifecycle-transfer-bpf",
                        configuration.socket_lifecycle_transfer_bpf,
                    ),
                    (
                        "socket-connect-shutdown-collector",
                        configuration.socket_connect_shutdown_collector,
                    ),
                    (
                        "socket-connect-shutdown-bpf",
                        configuration.socket_connect_shutdown_bpf,
                    ),
                    ("dns-collector", configuration.dns_collector),
                    ("dns-bpf", configuration.dns_bpf),
                )
            ],
        }
    )


def _request(
    configuration: NetworkChannelRuntimeConfiguration,
    partial: Path,
    role: NetworkChannelComponentRole,
) -> NetworkChannelCollectorLaunchRequest:
    dns = role is NetworkChannelComponentRole.DNS
    return NetworkChannelCollectorLaunchRequest(
        role=role,
        executable=(
            configuration.dns_collector
            if dns
            else (
                configuration.socket_lifecycle_transfer_collector
                if role is NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER
                else configuration.socket_connect_shutdown_collector
            )
        ),
        bpf_object=(
            configuration.dns_bpf
            if dns
            else (
                configuration.socket_lifecycle_transfer_bpf
                if role is NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER
                else configuration.socket_connect_shutdown_bpf
            )
        ),
        target_cgroup=configuration.target_cgroup,
        target_cgroup_id=configuration.context.target_cgroup_id,
        raw_output=partial / f"{role.value}.raw",
        terminal_output=partial / f"{role.value}.terminal.json",
        stderr_output=partial / f"{role.value}.stderr",
        dns_subject=configuration.dns_subject if dns else None,
    )


def _stop_all(
    system: NetworkChannelRuntimeSystem,
    handles: list[tuple[NetworkChannelComponentRole, NetworkChannelCollectorHandle]],
    timeout_seconds: int,
) -> tuple[tuple[NetworkChannelComponentRole, int], ...]:
    first_error: BaseException | None = None
    for _, handle in handles:
        try:
            system.request_stop(handle)
        except BaseException as exc:
            if first_error is None:
                first_error = exc
    statuses: list[tuple[NetworkChannelComponentRole, int]] = []
    for role, handle in handles:
        try:
            statuses.append((role, system.wait_stopped(handle, timeout_seconds)))
        except BaseException as exc:
            if first_error is None:
                first_error = exc
    if first_error is not None:
        raise NetworkChannelRuntimeError(
            f"collector shutdown or drain failed: {first_error}"
        ) from first_error
    return tuple(statuses)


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
    failed_role: NetworkChannelComponentRole | None,
    detail: str,
) -> None:
    failure = _canonical(
        {
            "schema_version": NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
            "run_id": run_id,
            "failure_code": failure_code,
            "failed_role": failed_role.value if failed_role is not None else None,
            "detail": detail,
        }
    )
    _publish(partial / "runtime-failure.json", failure, 0o400)
    bindings = [
        _file_binding(path)
        for path in sorted(partial.iterdir(), key=lambda item: item.name)
        if path.name != "runtime-failure-manifest.json" and path.is_file()
    ]
    _publish(
        partial / "runtime-failure-manifest.json",
        _canonical(
            {
                "schema_version": NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01,
                "run_id": run_id,
                "files": bindings,
            }
        ),
        0o400,
    )
    _rename(partial, destination)


@dataclass
class NetworkChannelRuntimeSession:
    """One active all-ready production network collector set."""

    configuration: NetworkChannelRuntimeConfiguration
    system: NetworkChannelRuntimeSystem
    partial_directory: Path
    handles: list[
        tuple[NetworkChannelComponentRole, NetworkChannelCollectorHandle]
    ]
    _finished: bool = field(default=False, init=False)

    @property
    def is_active(self) -> bool:
        """Whether every launcher-owned collector is still live."""

        return not self._finished

    def stop(self) -> NetworkChannelRuntimeResult:
        if self._finished:
            raise NetworkChannelRuntimeError("network runtime session is already terminal")
        self._finished = True
        try:
            statuses = _stop_all(
                self.system,
                self.handles,
                self.configuration.stop_timeout_seconds,
            )
        except NetworkChannelRuntimeError as exc:
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="collector-shutdown-failed",
                failed_role=None,
                detail=str(exc),
            )
            raise
        invalid = next(
            ((role, status) for role, status in statuses if status not in (0, 1)),
            None,
        )
        if invalid is not None:
            role, status = invalid
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="collector-exit-invalid",
                failed_role=role,
                detail=f"collector exit status {status}",
            )
            raise NetworkChannelRuntimeError(
                f"{role.value} collector exit status is invalid: {status}"
            )
        observed = {item.name for item in self.partial_directory.iterdir()}
        if observed != _EXPECTED_FILES:
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="native-artifact-set-incomplete",
                failed_role=None,
                detail="native collector artifact set is incomplete",
            )
            raise NetworkChannelRuntimeError("native collector artifact set is incomplete")
        manifest = _canonical(
            {
                "schema_version": NETWORK_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01,
                "run_id": self.configuration.run_id,
                "files": [
                    _file_binding(self.partial_directory / name)
                    for name in sorted(_EXPECTED_FILES)
                ],
            }
        )
        _publish(self.partial_directory / "manifest.json", manifest, 0o400)
        _rename(self.partial_directory, self.configuration.output_directory)
        return NetworkChannelRuntimeResult(
            output_directory=self.configuration.output_directory,
            run_id=self.configuration.run_id,
            collector_exit_codes=tuple(status for _, status in statuses),
            manifest_sha256=_sha256(manifest),
        )

    def abort(self, reason: str) -> None:
        if self._finished:
            raise NetworkChannelRuntimeError("network runtime session is already terminal")
        self._finished = True
        try:
            _stop_all(
                self.system,
                self.handles,
                self.configuration.stop_timeout_seconds,
            )
        finally:
            _retain_failure(
                partial=self.partial_directory,
                destination=self.configuration.output_directory,
                run_id=self.configuration.run_id,
                failure_code="runtime-aborted",
                failed_role=None,
                detail=reason,
            )


def activate_network_channel_runtime(
    configuration: NetworkChannelRuntimeConfiguration,
    *,
    system: NetworkChannelRuntimeSystem,
) -> NetworkChannelRuntimeSession:
    """Start every producer and return only after all readiness gates pass."""

    configuration.validate()
    if configuration.output_directory.exists() or configuration.output_directory.is_symlink():
        raise FileExistsError(configuration.output_directory)
    _safe_input(configuration.output_directory.parent, "output parent", directory=True)
    _safe_input(configuration.target_cgroup, "target cgroup", directory=True)
    for field_name in (
        "socket_lifecycle_transfer_collector",
        "socket_lifecycle_transfer_bpf",
        "socket_connect_shutdown_collector",
        "socket_connect_shutdown_bpf",
        "dns_collector",
        "dns_bpf",
    ):
        _safe_input(getattr(configuration, field_name), field_name)
    if system.cgroup_id(configuration.target_cgroup) != configuration.context.target_cgroup_id:
        raise NetworkChannelRuntimeError(
            "observed target cgroup identity disagrees with context"
        )
    system.verify_dns_subject(configuration.dns_subject, configuration.target_cgroup)
    partial = configuration.output_directory.parent / (
        f".{configuration.output_directory.name}.{uuid.uuid4().hex}.partial"
    )
    partial.mkdir(mode=0o700)
    handles: list[
        tuple[NetworkChannelComponentRole, NetworkChannelCollectorHandle]
    ] = []
    try:
        _publish(
            partial / "context.jsonl",
            encode_network_sensor_record(configuration.context),
            0o400,
        )
        _publish(
            partial / "runtime-provenance.json",
            _configuration_provenance(configuration),
            0o400,
        )
        for role in NetworkChannelComponentRole:
            handles.append((role, system.start_collector(_request(configuration, partial, role))))
        for role, handle in handles:
            try:
                system.wait_ready(handle, configuration.readiness_timeout_seconds)
            except BaseException as exc:
                cleanup_failure: BaseException | None = None
                try:
                    _stop_all(system, handles, configuration.stop_timeout_seconds)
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
                    failed_role=role,
                    detail=(
                        f"{exc}; cleanup failed: {cleanup_failure}"
                        if cleanup_failure is not None
                        else str(exc)
                    ),
                )
                if cleanup_failure is not None:
                    raise NetworkChannelRuntimeError(
                        f"{role.value} collector readiness cleanup failed"
                    ) from cleanup_failure
                raise NetworkChannelRuntimeError(
                    f"{role.value} collector readiness failed"
                ) from exc
        return NetworkChannelRuntimeSession(configuration, system, partial, handles)
    except NetworkChannelRuntimeError:
        raise
    except BaseException as exc:
        try:
            if handles:
                _stop_all(system, handles, configuration.stop_timeout_seconds)
            _retain_failure(
                partial=partial,
                destination=configuration.output_directory,
                run_id=configuration.run_id,
                failure_code="collector-start-failed",
                failed_role=None,
                detail=str(exc),
            )
        except BaseException:
            if partial.exists():
                shutil.rmtree(partial, ignore_errors=True)
        raise NetworkChannelRuntimeError("network collector activation failed") from exc
    def cgroup_id(self, path: Path) -> int: ...

    def verify_dns_subject(
        self, subject: NetworkChannelDnsSubject, target_cgroup: Path
    ) -> None: ...

