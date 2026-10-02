"""Raw semantic records for the AMBIT process-lifecycle sensor v0.1."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Union


PROCESS_SENSOR_SCHEMA_V01 = "ambit.process-lifecycle-sensor/v0.1"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MAX_COMM_BYTES = 16
_MAX_U32 = (1 << 32) - 1
_MAX_U64 = (1 << 64) - 1


class ProcessSensorRecordValidationError(ValueError):
    """Raised when raw lifecycle sensor semantics are violated."""


class ProcessEventKind(str, enum.Enum):
    FORK = "fork"
    EXEC = "exec"
    EXIT = "exit"


class ProcessSensorStatus(str, enum.Enum):
    STARTED = "started"
    COUNTER_SNAPSHOT = "counter-snapshot"
    STOPPED = "stopped"
    FAILED = "failed"


class ProcessSensorScopeType(str, enum.Enum):
    CGROUP_V2 = "cgroup_v2"


class ProcessSensorScopeMatch(str, enum.Enum):
    EXACT = "exact"
    TARGET_AND_DESCENDANTS = "target_and_descendants"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_uuid(field_name: str, value: str) -> None:
    _require_text(field_name, value)
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be a canonical UUID"
        ) from exc
    if str(parsed) != value:
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be a canonical UUID"
        )


def _require_sha256(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be a lowercase 64-character SHA-256 digest"
        )


def _require_canonical_cgroup_path(field_name: str, value: str) -> None:
    _require_text(field_name, value)
    if (
        value == "/"
        or not value.startswith("/")
        or value.endswith("/")
        or "\x00" in value
        or "//" in value
        or any(component in (".", "..") for component in value.split("/"))
    ):
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be a canonical absolute non-root cgroup path"
        )


def _require_utc(field_name: str, value: datetime) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be timezone-aware UTC"
        )
    if value.utcoffset() != timezone.utc.utcoffset(value):
        raise ProcessSensorRecordValidationError(
            f"{field_name} must use UTC"
        )


def _require_int_range(
    field_name: str,
    value: int,
    *,
    minimum: int,
    maximum: int | None = None,
) -> None:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value < minimum
        or (maximum is not None and value > maximum)
    ):
        range_text = f">= {minimum}"
        if maximum is not None:
            range_text += f" and <= {maximum}"
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be an integer {range_text}"
        )


def _require_bytes(
    field_name: str,
    value: bytes,
    *,
    maximum_length: int | None = None,
) -> None:
    if not isinstance(value, bytes) or not value:
        raise ProcessSensorRecordValidationError(
            f"{field_name} must be non-empty bytes"
        )
    if maximum_length is not None and len(value) > maximum_length:
        raise ProcessSensorRecordValidationError(
            f"{field_name} must contain at most {maximum_length} bytes"
        )


@dataclass(frozen=True)
class ProcessSensorContext:
    """Immutable host and build context for one sensor instance."""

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
    scope_type: ProcessSensorScopeType
    scope_match: ProcessSensorScopeMatch
    ring_buffer_capacity_bytes: int
    drain_interval_microseconds: int
    target_cgroup_id: int
    target_cgroup_path: str
    started_at_utc: datetime
    started_boot_ns: int
    schema_version: str = PROCESS_SENSOR_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PROCESS_SENSOR_SCHEMA_V01:
            raise ProcessSensorRecordValidationError(
                f"unsupported process sensor schema: {self.schema_version!r}"
            )
        for field_name in (
            "sensor_instance_id",
            "cluster_name",
            "node_name",
            "sensor_name",
            "sensor_version",
            "kernel_release",
        ):
            _require_text(field_name, getattr(self, field_name))
        _require_uuid("boot_id", self.boot_id)
        _require_int_range(
            "collector_pid", self.collector_pid, minimum=1, maximum=_MAX_U32
        )
        _require_int_range(
            "collector_euid", self.collector_euid, minimum=0, maximum=_MAX_U32
        )
        _require_sha256("sensor_binary_sha256", self.sensor_binary_sha256)
        _require_sha256("btf_sha256", self.btf_sha256)
        if not isinstance(self.scope_type, ProcessSensorScopeType):
            raise ProcessSensorRecordValidationError(
                "scope_type must be a supported ProcessSensorScopeType"
            )
        if not isinstance(self.scope_match, ProcessSensorScopeMatch):
            raise ProcessSensorRecordValidationError(
                "scope_match must be a supported ProcessSensorScopeMatch"
            )
        _require_int_range(
            "ring_buffer_capacity_bytes",
            self.ring_buffer_capacity_bytes,
            minimum=4_096,
            maximum=_MAX_U32,
        )
        if self.ring_buffer_capacity_bytes & (
            self.ring_buffer_capacity_bytes - 1
        ):
            raise ProcessSensorRecordValidationError(
                "ring_buffer_capacity_bytes must be a power of two"
            )
        _require_int_range(
            "drain_interval_microseconds",
            self.drain_interval_microseconds,
            minimum=1,
            maximum=1_000_000,
        )
        _require_int_range(
            "target_cgroup_id", self.target_cgroup_id, minimum=1, maximum=_MAX_U64
        )
        _require_canonical_cgroup_path(
            "target_cgroup_path", self.target_cgroup_path
        )
        _require_utc("started_at_utc", self.started_at_utc)
        _require_int_range("started_boot_ns", self.started_boot_ns, minimum=0)


@dataclass(frozen=True)
class ProcessEventCommon:
    """Observations common to each kernel lifecycle event."""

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
        _require_text("sensor_instance_id", self.sensor_instance_id)
        _require_int_range("sequence", self.sequence, minimum=1)
        _require_int_range("boot_ns", self.boot_ns, minimum=0)
        _require_int_range("cpu", self.cpu, minimum=0, maximum=_MAX_U32)
        _require_int_range(
            "cgroup_id", self.cgroup_id, minimum=0, maximum=_MAX_U64
        )
        _require_int_range("pid", self.pid, minimum=1, maximum=_MAX_U32)
        _require_int_range("tgid", self.tgid, minimum=1, maximum=_MAX_U32)
        _require_int_range("uid", self.uid, minimum=0, maximum=_MAX_U32)
        _require_int_range("gid", self.gid, minimum=0, maximum=_MAX_U32)
        _require_bytes("comm", self.comm, maximum_length=_MAX_COMM_BYTES)


@dataclass(frozen=True)
class ForkEvent:
    """Exact event-specific fields from sched_process_fork."""

    parent_pid: int
    child_pid: int
    parent_comm: bytes
    child_comm: bytes

    def __post_init__(self) -> None:
        _require_int_range(
            "parent_pid", self.parent_pid, minimum=1, maximum=_MAX_U32
        )
        _require_int_range(
            "child_pid", self.child_pid, minimum=1, maximum=_MAX_U32
        )
        _require_bytes(
            "parent_comm", self.parent_comm, maximum_length=_MAX_COMM_BYTES
        )
        _require_bytes(
            "child_comm", self.child_comm, maximum_length=_MAX_COMM_BYTES
        )


@dataclass(frozen=True)
class ExecEvent:
    """Exact event-specific fields from sched_process_exec."""

    pid: int
    old_pid: int
    filename: bytes
    filename_truncated: bool

    def __post_init__(self) -> None:
        _require_int_range("pid", self.pid, minimum=1, maximum=_MAX_U32)
        _require_int_range(
            "old_pid", self.old_pid, minimum=1, maximum=_MAX_U32
        )
        _require_bytes("filename", self.filename)
        if not isinstance(self.filename_truncated, bool):
            raise ProcessSensorRecordValidationError(
                "filename_truncated must be a boolean"
            )


@dataclass(frozen=True)
class ExitEvent:
    """Exact event-specific fields from sched_process_exit."""

    pid: int
    comm: bytes
    priority: int

    def __post_init__(self) -> None:
        _require_int_range("pid", self.pid, minimum=1, maximum=_MAX_U32)
        _require_bytes("comm", self.comm, maximum_length=_MAX_COMM_BYTES)
        if not isinstance(self.priority, int) or isinstance(self.priority, bool):
            raise ProcessSensorRecordValidationError(
                "priority must be an integer"
            )


ProcessEvent = Union[ForkEvent, ExecEvent, ExitEvent]


@dataclass(frozen=True)
class ProcessLifecycleEvent:
    """One raw process event with common and tracepoint-specific observations."""

    common: ProcessEventCommon
    event_kind: ProcessEventKind
    event: ProcessEvent

    def __post_init__(self) -> None:
        if not isinstance(self.common, ProcessEventCommon):
            raise ProcessSensorRecordValidationError(
                "common must be a ProcessEventCommon"
            )
        if not isinstance(self.event_kind, ProcessEventKind):
            raise ProcessSensorRecordValidationError(
                "event_kind must be a supported ProcessEventKind"
            )
        expected_type = {
            ProcessEventKind.FORK: ForkEvent,
            ProcessEventKind.EXEC: ExecEvent,
            ProcessEventKind.EXIT: ExitEvent,
        }[self.event_kind]
        if not isinstance(self.event, expected_type):
            raise ProcessSensorRecordValidationError(
                "event_kind must match the event payload type"
            )


@dataclass(frozen=True)
class ProcessSensorHealth:
    """Cumulative lifecycle sensor health and loss observations."""

    sensor_instance_id: str
    status: ProcessSensorStatus
    boot_ns: int
    kernel_events_observed: int
    ring_events_submitted: int
    ring_reservation_failures: int
    userspace_events_received: int
    abi_records_rejected: int
    events_written: int
    userspace_write_failures: int
    error_code: str | None

    def __post_init__(self) -> None:
        _require_text("sensor_instance_id", self.sensor_instance_id)
        if not isinstance(self.status, ProcessSensorStatus):
            raise ProcessSensorRecordValidationError(
                "status must be a supported ProcessSensorStatus"
            )
        _require_int_range("boot_ns", self.boot_ns, minimum=0)
        counter_names = (
            "kernel_events_observed",
            "ring_events_submitted",
            "ring_reservation_failures",
            "userspace_events_received",
            "abi_records_rejected",
            "events_written",
            "userspace_write_failures",
        )
        for field_name in counter_names:
            _require_int_range(field_name, getattr(self, field_name), minimum=0)

        if self.status is ProcessSensorStatus.STARTED:
            if any(getattr(self, name) != 0 for name in counter_names):
                raise ProcessSensorRecordValidationError(
                    "started health requires zero counters"
                )

        if self.status is ProcessSensorStatus.FAILED:
            if self.error_code is None:
                raise ProcessSensorRecordValidationError(
                    "failed health requires error_code"
                )
            _require_text("error_code", self.error_code)
        elif self.error_code is not None:
            raise ProcessSensorRecordValidationError(
                "error_code is allowed only for failed health"
            )

        if self.userspace_events_received > self.ring_events_submitted:
            raise ProcessSensorRecordValidationError(
                "userspace events received cannot exceed submitted ring events"
            )
        if (
            self.events_written + self.abi_records_rejected
            > self.userspace_events_received
        ):
            raise ProcessSensorRecordValidationError(
                "events written plus rejected ABI records cannot exceed "
                "userspace events received"
            )
        if self.status in (
            ProcessSensorStatus.STOPPED,
            ProcessSensorStatus.FAILED,
        ) and self.kernel_events_observed != (
            self.ring_events_submitted + self.ring_reservation_failures
        ):
            raise ProcessSensorRecordValidationError(
                "terminal kernel events must equal submitted events plus "
                "ring reservation failures"
            )

        if self.status is ProcessSensorStatus.STOPPED:
            if self.abi_records_rejected != 0:
                raise ProcessSensorRecordValidationError(
                    "clean stopped health forbids rejected ABI records"
                )
            if self.userspace_write_failures != 0:
                raise ProcessSensorRecordValidationError(
                    "clean stopped health forbids userspace write failures"
                )
            if self.userspace_events_received != self.ring_events_submitted:
                raise ProcessSensorRecordValidationError(
                    "clean stopped health requires all submitted ring events "
                    "to be received"
                )
            if self.events_written != self.userspace_events_received:
                raise ProcessSensorRecordValidationError(
                    "clean stopped health requires all received events to be "
                    "written"
                )
