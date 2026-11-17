"""Raw semantic records for the AMBIT filesystem sensor v0.1."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Union


FILESYSTEM_SENSOR_SCHEMA_V01 = "ambit.filesystem-sensor/v0.1"
FILESYSTEM_CAPTURE_CONTRACT_V01 = "ambit.filesystem-capture/v0.1"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_U32 = (1 << 32) - 1
_MAX_U64 = (1 << 64) - 1
_MAX_COMM_BYTES = 16
_MAX_PATH_BYTES = 4_096
_PERMISSION_ERRNOS = frozenset({1, 13})


class FilesystemSensorRecordValidationError(ValueError):
    """Raised when a raw filesystem observation is ambiguous or inconsistent."""


class FilesystemSensorScopeType(str, enum.Enum):
    CGROUP_V2 = "cgroup_v2"


class FilesystemSensorScopeMatch(str, enum.Enum):
    EXACT = "exact"
    TARGET_AND_DESCENDANTS = "target_and_descendants"


class FilesystemSensorStatus(str, enum.Enum):
    STARTED = "started"
    COUNTER_SNAPSHOT = "counter-snapshot"
    STOPPED = "stopped"
    FAILED = "failed"


class FilesystemPathResolution(str, enum.Enum):
    KERNEL_ABSOLUTE = "kernel-absolute"
    USER_ABSOLUTE = "user-absolute"
    USER_RELATIVE = "user-relative"
    DESCRIPTOR_ONLY = "descriptor-only"
    UNAVAILABLE = "unavailable"


class FilesystemReferenceRole(str, enum.Enum):
    TARGET = "target"
    SOURCE = "source"
    DESTINATION = "destination"
    EXISTING = "existing"
    NEW_LINK = "new-link"
    LINK_TARGET = "link-target"


class FilesystemOperation(str, enum.Enum):
    OPEN = "open"
    READ_CONTENT = "read-content"
    WRITE_CONTENT = "write-content"
    QUERY_METADATA = "query-metadata"
    ENUMERATE_DIRECTORY = "enumerate-directory"
    CREATE = "create"
    REMOVE = "remove"
    RENAME = "rename"
    CREATE_HARD_LINK = "create-hard-link"
    CREATE_SYMBOLIC_LINK = "create-symbolic-link"
    TRUNCATE = "truncate"
    CHANGE_MODE = "change-mode"
    CHANGE_OWNER = "change-owner"
    CHANGE_XATTR = "change-xattr"


class FilesystemAccessMode(str, enum.Enum):
    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"
    PATH_REFERENCE = "path-reference"
    APPEND = "append"
    TRUNCATE = "truncate"
    DIRECTORY = "directory"
    CREATE = "create"
    EXCLUSIVE = "exclusive"
    NOFOLLOW = "nofollow"


class FilesystemOperationOutcome(str, enum.Enum):
    SUCCEEDED = "succeeded"
    DENIED = "denied"
    FAILED = "failed"


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FilesystemSensorRecordValidationError(
            f"{field} must be non-empty text"
        )
    return value


def _integer(
    value: object,
    field: str,
    minimum: int = 0,
    maximum: int | None = None,
) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or (maximum is not None and value > maximum)
    ):
        raise FilesystemSensorRecordValidationError(
            f"{field} must be an integer from {minimum}"
            + (f" through {maximum}" if maximum is not None else "")
        )
    return value


def _uuid(value: object, field: str) -> str:
    text = _text(value, field)
    try:
        parsed = uuid.UUID(text)
    except ValueError as exc:
        raise FilesystemSensorRecordValidationError(
            f"{field} must be a canonical UUID"
        ) from exc
    if str(parsed) != text:
        raise FilesystemSensorRecordValidationError(
            f"{field} must be a canonical UUID"
        )
    return text


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise FilesystemSensorRecordValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )
    return value


def _cgroup_path(value: object) -> str:
    text = _text(value, "target_cgroup_path")
    if (
        text == "/"
        or not text.startswith("/")
        or text.endswith("/")
        or "//" in text
        or "\x00" in text
        or any(part in (".", "..") for part in text.split("/"))
    ):
        raise FilesystemSensorRecordValidationError(
            "target_cgroup_path must be a canonical absolute non-root path"
        )
    return text


@dataclass(frozen=True)
class FilesystemSensorContext:
    sensor_instance_id: str
    cluster_name: str
    node_name: str
    collector_pid: int
    collector_euid: int
    boot_id: str
    sensor_name: str
    sensor_version: str
    sensor_binary_sha256: str
    kernel_release: str
    btf_sha256: str
    capture_contract: str
    scope_type: FilesystemSensorScopeType
    scope_match: FilesystemSensorScopeMatch
    ring_buffer_capacity_bytes: int
    drain_interval_microseconds: int
    maximum_path_bytes: int
    target_cgroup_id: int
    target_cgroup_path: str
    started_at_utc: datetime
    started_boot_ns: int
    schema_version: str = FILESYSTEM_SENSOR_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != FILESYSTEM_SENSOR_SCHEMA_V01:
            raise FilesystemSensorRecordValidationError("unsupported schema")
        for field in (
            "sensor_instance_id",
            "cluster_name",
            "node_name",
            "sensor_name",
            "sensor_version",
            "kernel_release",
        ):
            _text(getattr(self, field), field)
        _integer(self.collector_pid, "collector_pid", 1, _MAX_U32)
        _integer(self.collector_euid, "collector_euid", 0, _MAX_U32)
        _uuid(self.boot_id, "boot_id")
        _digest(self.sensor_binary_sha256, "sensor_binary_sha256")
        _digest(self.btf_sha256, "btf_sha256")
        if self.capture_contract != FILESYSTEM_CAPTURE_CONTRACT_V01:
            raise FilesystemSensorRecordValidationError(
                "capture_contract is unsupported"
            )
        if not isinstance(self.scope_type, FilesystemSensorScopeType):
            raise FilesystemSensorRecordValidationError("scope_type is invalid")
        if not isinstance(self.scope_match, FilesystemSensorScopeMatch):
            raise FilesystemSensorRecordValidationError("scope_match is invalid")
        _integer(
            self.ring_buffer_capacity_bytes,
            "ring_buffer_capacity_bytes",
            4_096,
            _MAX_U32,
        )
        if self.ring_buffer_capacity_bytes & (self.ring_buffer_capacity_bytes - 1):
            raise FilesystemSensorRecordValidationError(
                "ring_buffer_capacity_bytes must be a power of two"
            )
        _integer(
            self.drain_interval_microseconds,
            "drain_interval_microseconds",
            1,
            1_000_000,
        )
        _integer(self.maximum_path_bytes, "maximum_path_bytes", 1, _MAX_PATH_BYTES)
        _integer(self.target_cgroup_id, "target_cgroup_id", 1, _MAX_U64)
        _cgroup_path(self.target_cgroup_path)
        if (
            not isinstance(self.started_at_utc, datetime)
            or self.started_at_utc.tzinfo is None
            or self.started_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.started_at_utc)
        ):
            raise FilesystemSensorRecordValidationError("started_at_utc must use UTC")
        _integer(self.started_boot_ns, "started_boot_ns")


@dataclass(frozen=True)
class FilesystemEventCommon:
    sensor_instance_id: str
    sequence: int
    boot_ns: int
    cpu: int
    cgroup_id: int
    pid: int
    tgid: int
    uid: int
    gid: int
    comm: bytes

    def __post_init__(self) -> None:
        _text(self.sensor_instance_id, "sensor_instance_id")
        _integer(self.sequence, "sequence", 1, _MAX_U64)
        _integer(self.boot_ns, "boot_ns", 0, _MAX_U64)
        _integer(self.cpu, "cpu", 0, _MAX_U32)
        _integer(self.cgroup_id, "cgroup_id", 1, _MAX_U64)
        _integer(self.pid, "pid", 1, _MAX_U32)
        _integer(self.tgid, "tgid", 1, _MAX_U32)
        _integer(self.uid, "uid", 0, _MAX_U32)
        _integer(self.gid, "gid", 0, _MAX_U32)
        if not isinstance(self.comm, bytes) or not self.comm or len(self.comm) > 16:
            raise FilesystemSensorRecordValidationError(
                "comm must be 1 through 16 bytes"
            )


@dataclass(frozen=True)
class FilesystemPathObservation:
    resolution: FilesystemPathResolution
    path: bytes | None
    dirfd: int | None
    truncated: bool

    def __post_init__(self) -> None:
        if not isinstance(self.resolution, FilesystemPathResolution):
            raise FilesystemSensorRecordValidationError("path resolution is invalid")
        if not isinstance(self.truncated, bool):
            raise FilesystemSensorRecordValidationError("truncated must be boolean")
        if self.path is not None and (
            not isinstance(self.path, bytes)
            or not self.path
            or len(self.path) > _MAX_PATH_BYTES
            or b"\x00" in self.path
        ):
            raise FilesystemSensorRecordValidationError(
                "path must be non-empty NUL-free bytes within PATH_MAX"
            )
        if self.dirfd is not None:
            _integer(self.dirfd, "dirfd", -100, _MAX_U32)

        absolute = self.resolution in (
            FilesystemPathResolution.KERNEL_ABSOLUTE,
            FilesystemPathResolution.USER_ABSOLUTE,
        )
        if absolute:
            if self.path is None or not self.path.startswith(b"/"):
                raise FilesystemSensorRecordValidationError(
                    "absolute path resolution requires an absolute path"
                )
            if self.dirfd is not None:
                raise FilesystemSensorRecordValidationError(
                    "absolute path resolution forbids dirfd"
                )
        elif self.resolution is FilesystemPathResolution.USER_RELATIVE:
            if self.path is None or self.path.startswith(b"/"):
                raise FilesystemSensorRecordValidationError(
                    "relative path resolution requires a relative path"
                )
            if self.dirfd is None:
                raise FilesystemSensorRecordValidationError(
                    "relative path resolution requires dirfd"
                )
        elif self.resolution is FilesystemPathResolution.DESCRIPTOR_ONLY:
            if self.path is not None or self.dirfd is None or self.dirfd < 0:
                raise FilesystemSensorRecordValidationError(
                    "descriptor-only path requires non-negative dirfd and no path"
                )
            if self.truncated:
                raise FilesystemSensorRecordValidationError(
                    "descriptor-only path cannot be truncated"
                )
        else:
            if self.path is not None or self.dirfd is not None or self.truncated:
                raise FilesystemSensorRecordValidationError(
                    "unavailable path forbids path, dirfd, and truncation"
                )


@dataclass(frozen=True)
class FilesystemObjectIdentity:
    mount_namespace_inode: int
    mount_id: int
    device_major: int
    device_minor: int
    inode: int

    def __post_init__(self) -> None:
        _integer(self.mount_namespace_inode, "mount_namespace_inode", 1, _MAX_U64)
        _integer(self.mount_id, "mount_id", 1, _MAX_U64)
        _integer(self.device_major, "device_major", 0, _MAX_U32)
        _integer(self.device_minor, "device_minor", 0, _MAX_U32)
        _integer(self.inode, "inode", 1, _MAX_U64)


@dataclass(frozen=True)
class FilesystemObjectReference:
    role: FilesystemReferenceRole
    path: FilesystemPathObservation
    object_identity: FilesystemObjectIdentity | None

    def __post_init__(self) -> None:
        if not isinstance(self.role, FilesystemReferenceRole):
            raise FilesystemSensorRecordValidationError("reference role is invalid")
        if not isinstance(self.path, FilesystemPathObservation):
            raise FilesystemSensorRecordValidationError("path observation is invalid")
        if self.object_identity is not None and not isinstance(
            self.object_identity, FilesystemObjectIdentity
        ):
            raise FilesystemSensorRecordValidationError("object identity is invalid")


_TARGET_OPERATIONS = frozenset(
    {
        FilesystemOperation.OPEN,
        FilesystemOperation.READ_CONTENT,
        FilesystemOperation.WRITE_CONTENT,
        FilesystemOperation.QUERY_METADATA,
        FilesystemOperation.ENUMERATE_DIRECTORY,
        FilesystemOperation.CREATE,
        FilesystemOperation.REMOVE,
        FilesystemOperation.TRUNCATE,
        FilesystemOperation.CHANGE_MODE,
        FilesystemOperation.CHANGE_OWNER,
        FilesystemOperation.CHANGE_XATTR,
    }
)
_ROLES = {
    **{item: frozenset({FilesystemReferenceRole.TARGET}) for item in _TARGET_OPERATIONS},
    FilesystemOperation.RENAME: frozenset(
        {FilesystemReferenceRole.SOURCE, FilesystemReferenceRole.DESTINATION}
    ),
    FilesystemOperation.CREATE_HARD_LINK: frozenset(
        {FilesystemReferenceRole.EXISTING, FilesystemReferenceRole.NEW_LINK}
    ),
    FilesystemOperation.CREATE_SYMBOLIC_LINK: frozenset(
        {FilesystemReferenceRole.LINK_TARGET, FilesystemReferenceRole.NEW_LINK}
    ),
}
_BASE_OPEN_MODES = frozenset(
    {
        FilesystemAccessMode.READ,
        FilesystemAccessMode.WRITE,
        FilesystemAccessMode.EXECUTE,
        FilesystemAccessMode.PATH_REFERENCE,
    }
)


@dataclass(frozen=True)
class FilesystemOperationEvent:
    common: FilesystemEventCommon
    operation: FilesystemOperation
    outcome: FilesystemOperationOutcome
    errno: int
    references: tuple[FilesystemObjectReference, ...]
    access_modes: tuple[FilesystemAccessMode, ...]
    bytes_transferred: int | None
    source: str

    def __post_init__(self) -> None:
        if not isinstance(self.common, FilesystemEventCommon):
            raise FilesystemSensorRecordValidationError("common event is invalid")
        if not isinstance(self.operation, FilesystemOperation):
            raise FilesystemSensorRecordValidationError("operation is invalid")
        if not isinstance(self.outcome, FilesystemOperationOutcome):
            raise FilesystemSensorRecordValidationError("outcome is invalid")
        _integer(self.errno, "errno", 0, 4_095)
        _text(self.source, "source")
        if not isinstance(self.references, tuple) or not all(
            isinstance(item, FilesystemObjectReference) for item in self.references
        ):
            raise FilesystemSensorRecordValidationError("references are invalid")
        roles = [item.role for item in self.references]
        if len(roles) != len(set(roles)) or set(roles) != _ROLES[self.operation]:
            raise FilesystemSensorRecordValidationError(
                f"reference roles do not match {self.operation.value}"
            )
        if self.outcome is FilesystemOperationOutcome.SUCCEEDED and any(
            item.path.resolution is FilesystemPathResolution.UNAVAILABLE
            and item.object_identity is None
            for item in self.references
        ):
            raise FilesystemSensorRecordValidationError(
                "successful operation requires an observable path or object identity"
            )
        if not isinstance(self.access_modes, tuple) or not all(
            isinstance(item, FilesystemAccessMode) for item in self.access_modes
        ):
            raise FilesystemSensorRecordValidationError("access modes are invalid")
        if len(self.access_modes) != len(set(self.access_modes)):
            raise FilesystemSensorRecordValidationError("access modes must be unique")
        if self.operation is FilesystemOperation.OPEN:
            modes = set(self.access_modes)
            if not modes or not modes & _BASE_OPEN_MODES:
                raise FilesystemSensorRecordValidationError(
                    "open requires an explicit base access mode"
                )
            if FilesystemAccessMode.PATH_REFERENCE in modes and modes & {
                FilesystemAccessMode.READ,
                FilesystemAccessMode.WRITE,
                FilesystemAccessMode.EXECUTE,
                FilesystemAccessMode.APPEND,
                FilesystemAccessMode.TRUNCATE,
            }:
                raise FilesystemSensorRecordValidationError(
                    "path-reference cannot claim content access"
                )
            if (
                modes & {FilesystemAccessMode.APPEND, FilesystemAccessMode.TRUNCATE}
                and FilesystemAccessMode.WRITE not in modes
            ):
                raise FilesystemSensorRecordValidationError(
                    "append or truncate requires write access"
                )
            if (
                FilesystemAccessMode.EXCLUSIVE in modes
                and FilesystemAccessMode.CREATE not in modes
            ):
                raise FilesystemSensorRecordValidationError(
                    "exclusive open requires create"
                )
        elif self.access_modes:
            raise FilesystemSensorRecordValidationError(
                "access modes are valid only for open"
            )

        transfer = self.operation in (
            FilesystemOperation.READ_CONTENT,
            FilesystemOperation.WRITE_CONTENT,
        )
        if transfer and self.outcome is FilesystemOperationOutcome.SUCCEEDED:
            _integer(self.bytes_transferred, "bytes_transferred", 0, _MAX_U64)
        elif self.bytes_transferred is not None:
            raise FilesystemSensorRecordValidationError(
                "bytes_transferred is valid only for successful read or write"
            )

        if self.outcome is FilesystemOperationOutcome.SUCCEEDED:
            if self.errno != 0:
                raise FilesystemSensorRecordValidationError(
                    "successful operation requires errno zero"
                )
        elif self.errno == 0:
            raise FilesystemSensorRecordValidationError(
                "failed or denied operation requires nonzero errno"
            )
        if (
            self.outcome is FilesystemOperationOutcome.DENIED
            and self.errno not in _PERMISSION_ERRNOS
        ):
            raise FilesystemSensorRecordValidationError(
                "denied operation requires a permission errno"
            )
        if (
            self.outcome is FilesystemOperationOutcome.FAILED
            and self.errno in _PERMISSION_ERRNOS
        ):
            raise FilesystemSensorRecordValidationError(
                "permission errno must use denied outcome"
            )
        object.__setattr__(
            self,
            "references",
            tuple(sorted(self.references, key=lambda item: item.role.value)),
        )
        object.__setattr__(
            self,
            "access_modes",
            tuple(sorted(self.access_modes, key=lambda item: item.value)),
        )


@dataclass(frozen=True)
class FilesystemSensorHealth:
    sensor_instance_id: str
    status: FilesystemSensorStatus
    boot_ns: int
    syscall_entries_observed: int
    objects_enriched: int
    syscall_exits_observed: int
    kernel_operations_observed: int
    ring_events_submitted: int
    ring_reservation_failures: int
    userspace_events_received: int
    abi_records_rejected: int
    events_written: int
    userspace_write_failures: int
    pending_misses: int
    pending_update_failures: int
    error_code: str | None
    # Explicit v0.2 health domain; old health retains None/zero unchanged.
    operation_boundary: str | None = None
    unadmitted_exits: int = 0

    def __post_init__(self) -> None:
        _text(self.sensor_instance_id, "sensor_instance_id")
        if not isinstance(self.status, FilesystemSensorStatus):
            raise FilesystemSensorRecordValidationError("status is invalid")
        _integer(self.boot_ns, "boot_ns", 0, _MAX_U64)
        if self.operation_boundary not in (None, "entry-admitted-openat"):
            raise FilesystemSensorRecordValidationError("unsupported operation boundary")
        counters = (
            "syscall_entries_observed",
            "objects_enriched",
            "syscall_exits_observed",
            "kernel_operations_observed",
            "ring_events_submitted",
            "ring_reservation_failures",
            "userspace_events_received",
            "abi_records_rejected",
            "events_written",
            "userspace_write_failures",
            "pending_misses",
            "pending_update_failures",
            "unadmitted_exits",
        )
        for field in counters:
            _integer(getattr(self, field), field, 0, _MAX_U64)
        if (self.unadmitted_exits > self.syscall_exits_observed
                or (self.operation_boundary is None and self.unadmitted_exits)):
            raise FilesystemSensorRecordValidationError("unadmitted exits require explicit boundary accounting")
        if self.status is FilesystemSensorStatus.STARTED and any(
            getattr(self, field) for field in counters
        ):
            raise FilesystemSensorRecordValidationError(
                "started health requires zero counters"
            )
        if self.status is FilesystemSensorStatus.FAILED:
            _text(self.error_code, "error_code")
        elif self.error_code is not None:
            raise FilesystemSensorRecordValidationError(
                "error_code is valid only for failed health"
            )
        if self.userspace_events_received > self.ring_events_submitted:
            raise FilesystemSensorRecordValidationError(
                "received events cannot exceed submitted events"
            )
        if self.events_written + self.abi_records_rejected > self.userspace_events_received:
            raise FilesystemSensorRecordValidationError(
                "written plus rejected events cannot exceed received events"
            )
        if self.objects_enriched > self.syscall_entries_observed:
            raise FilesystemSensorRecordValidationError(
                "enriched objects cannot exceed syscall entries"
            )
        terminal = self.status in (
            FilesystemSensorStatus.STOPPED,
            FilesystemSensorStatus.FAILED,
        )
        if terminal and self.kernel_operations_observed != (
            self.ring_events_submitted + self.ring_reservation_failures
        ):
            raise FilesystemSensorRecordValidationError(
                "terminal kernel count must equal submitted plus reservation loss"
            )
        if self.status is FilesystemSensorStatus.STOPPED:
            if not (
                self.syscall_entries_observed
                == self.syscall_exits_observed - self.unadmitted_exits
                == self.kernel_operations_observed
            ):
                raise FilesystemSensorRecordValidationError(
                    "clean stopped health requires every syscall entry to join its exit"
                )
            if self.pending_misses or self.pending_update_failures:
                raise FilesystemSensorRecordValidationError(
                    "clean stopped health forbids pending-map failures"
                )
            if self.ring_reservation_failures:
                raise FilesystemSensorRecordValidationError(
                    "clean stopped health forbids ring reservation loss"
                )
            if self.userspace_events_received != self.ring_events_submitted:
                raise FilesystemSensorRecordValidationError(
                    "clean stopped health requires all submitted events received"
                )
            if self.abi_records_rejected:
                raise FilesystemSensorRecordValidationError(
                    "clean stopped health forbids rejected ABI records"
                )
            if self.events_written != self.userspace_events_received:
                raise FilesystemSensorRecordValidationError(
                    "clean stopped health requires all received events written"
                )
            if self.userspace_write_failures:
                raise FilesystemSensorRecordValidationError(
                    "clean stopped health forbids write failures"
                )


FilesystemSensorRecord = Union[
    FilesystemSensorContext,
    FilesystemOperationEvent,
    FilesystemSensorHealth,
]
