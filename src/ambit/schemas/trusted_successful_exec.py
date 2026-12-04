"""Exact kernel file identity observed only after a successful Linux exec."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass


TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01 = "ambit.trusted-successful-exec/v0.1"
TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02 = "ambit.trusted-successful-exec/v0.2"
TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1 = "ambit.trusted-successful-exec/v0.3"
SUCCESSFUL_EXEC_ARGV_CAPACITY = 1024
_SCHEMAS = {TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01, TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
            TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1}
SITE_SBATCH_FILENAME = b"/usr/bin/sbatch"
_MAX_U64 = (1 << 64) - 1
_MAX_U32 = (1 << 32) - 1
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")


class TrustedSuccessfulExecValidationError(ValueError):
    """Raised when successful-exec identity evidence is incomplete."""


class TrustedSuccessfulExecStatus(str, enum.Enum):
    STOPPED = "stopped"
    FAILED = "failed"


def _integer(
    value: object,
    field: str,
    *,
    zero: bool = False,
    maximum: int = _MAX_U64,
) -> None:
    minimum = 0 if zero else 1
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or value > maximum
    ):
        raise TrustedSuccessfulExecValidationError(f"{field} is invalid")


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise TrustedSuccessfulExecValidationError(f"{field} is invalid")


@dataclass(frozen=True)
class TrustedSuccessfulExecContext:
    run_id: str
    source_host: str
    boot_id: str
    producer_instance_id: str
    target_cgroup_path: str
    target_cgroup_id: int
    scope_match: str
    schema_version: str = TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version not in _SCHEMAS:
            raise TrustedSuccessfulExecValidationError(
                "unsupported successful-exec schema"
            )
        for value, field in (
            (self.run_id, "run_id"),
            (self.source_host, "source_host"),
            (self.producer_instance_id, "producer_instance_id"),
        ):
            _text(value, field)
        try:
            if str(uuid.UUID(self.boot_id)) != self.boot_id:
                raise ValueError
        except (ValueError, AttributeError) as exc:
            raise TrustedSuccessfulExecValidationError(
                "boot_id is invalid"
            ) from exc
        _integer(self.target_cgroup_id, "target_cgroup_id")
        if (
            not isinstance(self.target_cgroup_path, str)
            or not self.target_cgroup_path.startswith("/")
            or self.target_cgroup_path == "/"
            or self.target_cgroup_path.endswith("/")
            or "//" in self.target_cgroup_path
            or any(
                item in {"", ".", ".."}
                for item in self.target_cgroup_path.split("/")[1:]
            )
            or self.scope_match not in {"exact", "target_and_descendants"}
        ):
            raise TrustedSuccessfulExecValidationError(
                "successful-exec scope is invalid"
            )


@dataclass(frozen=True)
class TrustedSuccessfulExecObservation:
    producer_instance_id: str
    sequence: int
    boot_ns: int
    cgroup_id: int
    tgid: int
    exec_pid: int
    old_pid: int
    device_major: int
    device_minor: int
    inode: int
    file_size: int
    ctime_ns: int
    file_mode: int
    filename: bytes
    filename_truncated: bool
    schema_version: str = TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01
    argv: bytes | None = None
    argv_status: str | None = None
    argv_bytes_total: int | None = None
    uid: int | None = None
    gid: int | None = None
    session_id: int | None = None
    session_pid_namespace_inode: int | None = None
    realtime_min_ns: int | None = None
    realtime_max_ns: int | None = None

    @property
    def observed_argv(self) -> tuple[bytes, ...] | None:
        """Post-exec argument bytes only; never reconstruct a missing suffix."""
        if self.argv_status != 'complete':
            return None
        assert self.argv is not None
        return tuple(self.argv[:-1].split(b'\0')) if self.argv else ()

    def __post_init__(self) -> None:
        if self.schema_version not in _SCHEMAS:
            raise TrustedSuccessfulExecValidationError('unsupported successful-exec schema')
        if self.schema_version == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01:
            if any(value is not None for value in (self.argv, self.argv_status, self.argv_bytes_total)):
                raise TrustedSuccessfulExecValidationError('v0.1 does not contain argument evidence')
        else:
            _integer(self.argv_bytes_total, 'argv_bytes_total', zero=True)
            if not isinstance(self.argv, bytes) or len(self.argv) > SUCCESSFUL_EXEC_ARGV_CAPACITY:
                raise TrustedSuccessfulExecValidationError('argument bytes are invalid')
            if self.argv_status == 'complete':
                valid = len(self.argv) == self.argv_bytes_total and (not self.argv or self.argv.endswith(b'\0'))
            elif self.argv_status == 'truncated':
                valid = len(self.argv) == SUCCESSFUL_EXEC_ARGV_CAPACITY and self.argv_bytes_total > len(self.argv)
            elif self.argv_status == 'unavailable':
                valid = self.argv == b'' and self.argv_bytes_total == 0
            else:
                valid = False
            if not valid:
                raise TrustedSuccessfulExecValidationError('argument capture status disagrees')
        _text(self.producer_instance_id, "producer_instance_id")
        identity = (self.uid, self.gid, self.session_id, self.session_pid_namespace_inode)
        bounds = (self.realtime_min_ns, self.realtime_max_ns)
        if self.schema_version == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1:
            for name, value in zip(('uid', 'gid', 'session_id', 'session_pid_namespace_inode'), identity, strict=True):
                _integer(value, name, maximum=_MAX_U32, zero=name in {'uid', 'gid'})
            if bounds != (None, None):
                _integer(self.realtime_min_ns, 'realtime_min_ns')
                _integer(self.realtime_max_ns, 'realtime_max_ns')
                if self.realtime_min_ns > self.realtime_max_ns:
                    raise TrustedSuccessfulExecValidationError('realtime interval is reversed')
        elif any(value is not None for value in (*identity, *bounds)):
            raise TrustedSuccessfulExecValidationError('legacy successful exec has no E1 fields')
        for value, field, zero in (
            (self.sequence, "sequence", False),
            (self.boot_ns, "boot_ns", True),
            (self.cgroup_id, "cgroup_id", False),
            (self.tgid, "tgid", False),
            (self.exec_pid, "exec_pid", False),
            (self.old_pid, "old_pid", False),
            (self.device_major, "device_major", True),
            (self.device_minor, "device_minor", True),
            (self.inode, "inode", False),
            (self.file_size, "file_size", True),
            (self.ctime_ns, "ctime_ns", True),
            (self.file_mode, "file_mode", False),
        ):
            _integer(
                value,
                field,
                zero=zero,
                maximum=(
                    _MAX_U32
                    if field in {
                        "tgid",
                        "exec_pid",
                        "old_pid",
                        "device_major",
                        "device_minor",
                    }
                    else 0xFFFF if field == "file_mode" else _MAX_U64
                ),
            )
        if (
            self.tgid != self.exec_pid
            or not isinstance(self.filename, bytes)
            or not self.filename
            or len(self.filename) >= 512
            or b"\x00" in self.filename
            or not isinstance(self.filename_truncated, bool)
        ):
            raise TrustedSuccessfulExecValidationError(
                "successful-exec filename is invalid"
            )


@dataclass(frozen=True)
class TrustedSbatchStdout:
    producer_instance_id: str
    tgid: int
    exec_boot_ns: int
    boot_ns: int
    bytes_written: int
    prefix: bytes
    schema_version: str = TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1

    def __post_init__(self) -> None:
        _text(self.producer_instance_id, 'producer_instance_id')
        _integer(self.tgid, 'tgid', maximum=_MAX_U32)
        _integer(self.exec_boot_ns, 'exec_boot_ns', zero=True)
        _integer(self.boot_ns, 'boot_ns', zero=True)
        _integer(self.bytes_written, 'bytes_written', zero=True)
        if (self.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1 or self.boot_ns < self.exec_boot_ns
                or not isinstance(self.prefix, bytes) or len(self.prefix) != min(64, self.bytes_written)):
            raise TrustedSuccessfulExecValidationError('invalid limited sbatch stdout record')


@dataclass(frozen=True)
class TrustedSuccessfulExecTerminal:
    producer_instance_id: str
    status: TrustedSuccessfulExecStatus
    kernel_events_observed: int
    ring_events_submitted: int
    ring_reservation_failures: int
    identity_read_failures: int
    userspace_events_received: int
    observations_written: int
    abi_records_rejected: int
    userspace_write_failures: int
    runtime_failures: int
    error_code: str | None
    schema_version: str = TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01
    argv_read_failures: int = 0
    argv_truncations: int = 0
    stdout_captured: int = 0
    stdout_dropped: int = 0

    def __post_init__(self) -> None:
        if self.schema_version not in _SCHEMAS:
            raise TrustedSuccessfulExecValidationError('unsupported successful-exec schema')
        _integer(self.argv_read_failures, 'argv_read_failures', zero=True)
        _integer(self.argv_truncations, 'argv_truncations', zero=True)
        _integer(self.stdout_captured, 'stdout_captured', zero=True)
        _integer(self.stdout_dropped, 'stdout_dropped', zero=True)
        if self.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1 and (self.stdout_captured or self.stdout_dropped):
            raise TrustedSuccessfulExecValidationError('legacy successful exec has no stdout accounting')
        if (self.schema_version == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01
                and (self.argv_read_failures or self.argv_truncations)):
            raise TrustedSuccessfulExecValidationError('v0.1 does not contain argument accounting')
        _text(self.producer_instance_id, "producer_instance_id")
        if not isinstance(self.status, TrustedSuccessfulExecStatus):
            raise TrustedSuccessfulExecValidationError(
                "successful-exec status is invalid"
            )
        for field in (
            "kernel_events_observed",
            "ring_events_submitted",
            "ring_reservation_failures",
            "identity_read_failures",
            "userspace_events_received",
            "observations_written",
            "abi_records_rejected",
            "userspace_write_failures",
            "runtime_failures",
        ):
            _integer(getattr(self, field), field, zero=True)
        if self.argv_read_failures + self.argv_truncations > self.observations_written:
            raise TrustedSuccessfulExecValidationError('argument counters exceed written observations')
        if (
            self.kernel_events_observed
            != self.ring_events_submitted
            + self.ring_reservation_failures
            + self.identity_read_failures
            or self.ring_events_submitted != self.userspace_events_received
            or self.userspace_events_received
            != self.observations_written
            + self.abi_records_rejected
            + self.userspace_write_failures
        ):
            raise TrustedSuccessfulExecValidationError(
                "successful-exec counters disagree"
            )
        clean = (
            self.ring_reservation_failures == 0
            and self.identity_read_failures == 0
            and self.abi_records_rejected == 0
            and self.userspace_write_failures == 0
            and self.runtime_failures == 0
            and self.stdout_dropped == 0
        )
        if clean:
            if (
                self.status is not TrustedSuccessfulExecStatus.STOPPED
                or self.error_code is not None
            ):
                raise TrustedSuccessfulExecValidationError(
                    "successful-exec terminal disposition disagrees"
                )
        elif (
            self.status is not TrustedSuccessfulExecStatus.FAILED
            or not isinstance(self.error_code, str)
            or _TOKEN.fullmatch(self.error_code) is None
        ):
            raise TrustedSuccessfulExecValidationError(
                "successful-exec terminal disposition disagrees"
            )
