"""Deterministic JSONL codec for raw process-lifecycle sensor records."""

from __future__ import annotations

import base64
import binascii
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Type, TypeVar, Union

from src.ambit.schemas.process_sensor_records import (
    PROCESS_SENSOR_SCHEMA_V01,
    ExecEvent,
    ExitEvent,
    ForkEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)


PROCESS_SENSOR_JSONL_SCHEMA_V01 = "ambit.process-lifecycle-jsonl/v0.1"

ProcessSensorRecord = Union[
    ProcessSensorContext,
    ProcessLifecycleEvent,
    ProcessSensorHealth,
]
EnumValue = TypeVar("EnumValue")


class ProcessSensorRecordDecodeError(ValueError):
    """Raised when a JSONL line does not satisfy the exact codec schema."""


class ProcessSensorStreamValidationError(ValueError):
    """Raised when records do not form a valid sensor stream."""


class ProcessSensorStreamAlreadyExistsError(FileExistsError):
    """Raised when immutable stream publication would overwrite a path."""


_CONTEXT_FIELDS = {
    "schema_version",
    "sensor_instance_id",
    "cluster_name",
    "node_name",
    "collector_pid",
    "collector_euid",
    "boot_id",
    "sensor_name",
    "sensor_version",
    "sensor_binary_sha256",
    "kernel_release",
    "btf_sha256",
    "scope_type",
    "scope_match",
    "ring_buffer_capacity_bytes",
    "drain_interval_microseconds",
    "target_cgroup_id",
    "target_cgroup_path",
    "started_at_utc",
    "started_boot_ns",
}
_COMMON_FIELDS = {
    "sensor_instance_id",
    "sequence",
    "boot_ns",
    "cpu",
    "cgroup_id",
    "pid",
    "tgid",
    "uid",
    "gid",
    "comm",
}
_HEALTH_FIELDS = {
    "sensor_instance_id",
    "status",
    "boot_ns",
    "kernel_events_observed",
    "ring_events_submitted",
    "ring_reservation_failures",
    "userspace_events_received",
    "abi_records_rejected",
    "events_written",
    "userspace_write_failures",
    "error_code",
}
_COUNTER_FIELDS = (
    "kernel_events_observed",
    "ring_events_submitted",
    "ring_reservation_failures",
    "userspace_events_received",
    "abi_records_rejected",
    "events_written",
    "userspace_write_failures",
)


def _mapping(value: Any, context: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ProcessSensorRecordDecodeError(f"{context} must be an object")
    return value


def _exact_fields(
    data: Mapping[str, Any], expected: set[str], context: str
) -> None:
    missing = expected - set(data)
    unexpected = set(data) - expected
    if missing:
        raise ProcessSensorRecordDecodeError(
            f"{context} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise ProcessSensorRecordDecodeError(
            f"{context} has unexpected fields: {', '.join(sorted(unexpected))}"
        )


def _enum(enum_type: Type[EnumValue], value: Any, field: str) -> EnumValue:
    try:
        return enum_type(value)
    except (TypeError, ValueError) as exc:
        raise ProcessSensorRecordDecodeError(
            f"invalid {field}: {value!r}"
        ) from exc


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ProcessSensorRecordDecodeError(
            f"{field} must be a canonical UTC timestamp"
        )
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ProcessSensorRecordDecodeError(f"invalid {field}: {value!r}") from exc
    if _timestamp(parsed) != value:
        raise ProcessSensorRecordDecodeError(f"{field} is not canonically encoded")
    return parsed


def _bytes_to_data(value: bytes) -> dict[str, str]:
    return {
        "encoding": "base64",
        "data": base64.b64encode(value).decode("ascii"),
    }


def _bytes_from_data(value: Any, field: str) -> bytes:
    data = _mapping(value, field)
    _exact_fields(data, {"encoding", "data"}, field)
    if data["encoding"] != "base64":
        raise ProcessSensorRecordDecodeError(f"{field} encoding must be base64")
    encoded = data["data"]
    if not isinstance(encoded, str):
        raise ProcessSensorRecordDecodeError(f"{field} base64 data must be text")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ProcessSensorRecordDecodeError(
            f"{field} contains invalid base64"
        ) from exc
    if base64.b64encode(raw).decode("ascii") != encoded:
        raise ProcessSensorRecordDecodeError(f"{field} base64 is not canonical")
    return raw


def _context_to_data(value: ProcessSensorContext) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "sensor_instance_id": value.sensor_instance_id,
        "cluster_name": value.cluster_name,
        "node_name": value.node_name,
        "collector_pid": value.collector_pid,
        "collector_euid": value.collector_euid,
        "boot_id": value.boot_id,
        "sensor_name": value.sensor_name,
        "sensor_version": value.sensor_version,
        "sensor_binary_sha256": value.sensor_binary_sha256,
        "kernel_release": value.kernel_release,
        "btf_sha256": value.btf_sha256,
        "scope_type": value.scope_type.value,
        "scope_match": value.scope_match.value,
        "ring_buffer_capacity_bytes": value.ring_buffer_capacity_bytes,
        "drain_interval_microseconds": value.drain_interval_microseconds,
        "target_cgroup_id": value.target_cgroup_id,
        "target_cgroup_path": value.target_cgroup_path,
        "started_at_utc": _timestamp(value.started_at_utc),
        "started_boot_ns": value.started_boot_ns,
    }


def _context_from_data(value: Any) -> ProcessSensorContext:
    data = _mapping(value, "context payload")
    _exact_fields(data, _CONTEXT_FIELDS, "context payload")
    return ProcessSensorContext(
        sensor_instance_id=data["sensor_instance_id"],
        cluster_name=data["cluster_name"],
        node_name=data["node_name"],
        collector_pid=data["collector_pid"],
        collector_euid=data["collector_euid"],
        boot_id=data["boot_id"],
        sensor_name=data["sensor_name"],
        sensor_version=data["sensor_version"],
        sensor_binary_sha256=data["sensor_binary_sha256"],
        kernel_release=data["kernel_release"],
        btf_sha256=data["btf_sha256"],
        scope_type=_enum(ProcessSensorScopeType, data["scope_type"], "scope_type"),
        scope_match=_enum(
            ProcessSensorScopeMatch, data["scope_match"], "scope_match"
        ),
        ring_buffer_capacity_bytes=data["ring_buffer_capacity_bytes"],
        drain_interval_microseconds=data["drain_interval_microseconds"],
        target_cgroup_id=data["target_cgroup_id"],
        target_cgroup_path=data["target_cgroup_path"],
        started_at_utc=_parse_timestamp(data["started_at_utc"], "started_at_utc"),
        started_boot_ns=data["started_boot_ns"],
        schema_version=data["schema_version"],
    )


def _common_to_data(value: ProcessEventCommon) -> dict[str, Any]:
    return {
        "sensor_instance_id": value.sensor_instance_id,
        "sequence": value.sequence,
        "boot_ns": value.boot_ns,
        "cpu": value.cpu,
        "cgroup_id": value.cgroup_id,
        "pid": value.pid,
        "tgid": value.tgid,
        "uid": value.uid,
        "gid": value.gid,
        "comm": _bytes_to_data(value.comm),
    }


def _common_from_data(value: Any) -> ProcessEventCommon:
    data = _mapping(value, "event common")
    _exact_fields(data, _COMMON_FIELDS, "event common")
    return ProcessEventCommon(
        sensor_instance_id=data["sensor_instance_id"],
        sequence=data["sequence"],
        boot_ns=data["boot_ns"],
        cpu=data["cpu"],
        cgroup_id=data["cgroup_id"],
        pid=data["pid"],
        tgid=data["tgid"],
        uid=data["uid"],
        gid=data["gid"],
        comm=_bytes_from_data(data["comm"], "comm"),
    )


def _event_payload_to_data(value: ProcessLifecycleEvent) -> dict[str, Any]:
    event = value.event
    if isinstance(event, ForkEvent):
        payload = {
            "parent_pid": event.parent_pid,
            "child_pid": event.child_pid,
            "parent_comm": _bytes_to_data(event.parent_comm),
            "child_comm": _bytes_to_data(event.child_comm),
        }
    elif isinstance(event, ExecEvent):
        payload = {
            "pid": event.pid,
            "old_pid": event.old_pid,
            "filename": _bytes_to_data(event.filename),
            "filename_truncated": event.filename_truncated,
        }
    elif isinstance(event, ExitEvent):
        payload = {
            "pid": event.pid,
            "comm": _bytes_to_data(event.comm),
            "priority": event.priority,
        }
    else:
        raise ProcessSensorStreamValidationError(
            f"unsupported process event type: {type(event).__name__}"
        )
    return {
        "common": _common_to_data(value.common),
        "event_kind": value.event_kind.value,
        "event": payload,
    }


def _event_from_data(value: Any) -> ProcessLifecycleEvent:
    data = _mapping(value, "event payload")
    _exact_fields(data, {"common", "event_kind", "event"}, "event payload")
    kind = _enum(ProcessEventKind, data["event_kind"], "event_kind")
    event_data = _mapping(data["event"], "event-specific payload")
    if kind is ProcessEventKind.FORK:
        _exact_fields(
            event_data,
            {"parent_pid", "child_pid", "parent_comm", "child_comm"},
            "fork payload",
        )
        event = ForkEvent(
            parent_pid=event_data["parent_pid"],
            child_pid=event_data["child_pid"],
            parent_comm=_bytes_from_data(event_data["parent_comm"], "parent_comm"),
            child_comm=_bytes_from_data(event_data["child_comm"], "child_comm"),
        )
    elif kind is ProcessEventKind.EXEC:
        _exact_fields(
            event_data,
            {"pid", "old_pid", "filename", "filename_truncated"},
            "exec payload",
        )
        event = ExecEvent(
            pid=event_data["pid"],
            old_pid=event_data["old_pid"],
            filename=_bytes_from_data(event_data["filename"], "filename"),
            filename_truncated=event_data["filename_truncated"],
        )
    else:
        _exact_fields(event_data, {"pid", "comm", "priority"}, "exit payload")
        event = ExitEvent(
            pid=event_data["pid"],
            comm=_bytes_from_data(event_data["comm"], "comm"),
            priority=event_data["priority"],
        )
    return ProcessLifecycleEvent(
        common=_common_from_data(data["common"]),
        event_kind=kind,
        event=event,
    )


def _health_to_data(value: ProcessSensorHealth) -> dict[str, Any]:
    return {
        "sensor_instance_id": value.sensor_instance_id,
        "status": value.status.value,
        "boot_ns": value.boot_ns,
        "kernel_events_observed": value.kernel_events_observed,
        "ring_events_submitted": value.ring_events_submitted,
        "ring_reservation_failures": value.ring_reservation_failures,
        "userspace_events_received": value.userspace_events_received,
        "abi_records_rejected": value.abi_records_rejected,
        "events_written": value.events_written,
        "userspace_write_failures": value.userspace_write_failures,
        "error_code": value.error_code,
    }


def _health_from_data(value: Any) -> ProcessSensorHealth:
    data = _mapping(value, "health payload")
    _exact_fields(data, _HEALTH_FIELDS, "health payload")
    return ProcessSensorHealth(
        sensor_instance_id=data["sensor_instance_id"],
        status=_enum(ProcessSensorStatus, data["status"], "status"),
        boot_ns=data["boot_ns"],
        kernel_events_observed=data["kernel_events_observed"],
        ring_events_submitted=data["ring_events_submitted"],
        ring_reservation_failures=data["ring_reservation_failures"],
        userspace_events_received=data["userspace_events_received"],
        abi_records_rejected=data["abi_records_rejected"],
        events_written=data["events_written"],
        userspace_write_failures=data["userspace_write_failures"],
        error_code=data["error_code"],
    )


def _record_to_data(record: ProcessSensorRecord) -> dict[str, Any]:
    if isinstance(record, ProcessSensorContext):
        kind = "context"
        payload = _context_to_data(record)
    elif isinstance(record, ProcessLifecycleEvent):
        kind = "event"
        payload = _event_payload_to_data(record)
    elif isinstance(record, ProcessSensorHealth):
        kind = "health"
        payload = _health_to_data(record)
    else:
        raise ProcessSensorStreamValidationError(
            f"unsupported process sensor record type: {type(record).__name__}"
        )
    return {
        "schema_version": PROCESS_SENSOR_JSONL_SCHEMA_V01,
        "record_kind": kind,
        "payload": payload,
    }


def encode_process_sensor_record(record: ProcessSensorRecord) -> bytes:
    """Encode one raw sensor record deterministically as one JSONL line."""

    try:
        encoded = json.dumps(
            _record_to_data(record),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError) as exc:
        raise ProcessSensorStreamValidationError(
            f"process sensor record is not JSON encodable: {exc}"
        ) from exc
    return (encoded + "\n").encode("utf-8")


def decode_process_sensor_record_line(
    line: Union[bytes, str]
) -> ProcessSensorRecord:
    """Decode one line under the exact versioned JSONL schema."""

    try:
        text = line.decode("utf-8") if isinstance(line, bytes) else line
    except UnicodeDecodeError as exc:
        raise ProcessSensorRecordDecodeError(
            "record line is not valid UTF-8"
        ) from exc
    if not isinstance(text, str):
        raise ProcessSensorRecordDecodeError("record line must be bytes or text")
    if not text.strip():
        raise ProcessSensorRecordDecodeError("blank JSONL record")
    try:
        decoded = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProcessSensorRecordDecodeError("malformed JSON record") from exc

    try:
        root = _mapping(decoded, "record")
        _exact_fields(
            root, {"schema_version", "record_kind", "payload"}, "record"
        )
        if root["schema_version"] != PROCESS_SENSOR_JSONL_SCHEMA_V01:
            raise ProcessSensorRecordDecodeError(
                f"unsupported schema_version: {root['schema_version']!r}"
            )
        kind = root["record_kind"]
        if kind == "context":
            return _context_from_data(root["payload"])
        if kind == "event":
            return _event_from_data(root["payload"])
        if kind == "health":
            return _health_from_data(root["payload"])
        raise ProcessSensorRecordDecodeError(f"invalid record_kind: {kind!r}")
    except ProcessSensorRecordDecodeError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise ProcessSensorRecordDecodeError(
            f"record violates its schema: {exc}"
        ) from exc


def validate_process_sensor_stream(
    records: Iterable[ProcessSensorRecord], *, require_terminal: bool = True
) -> tuple[ProcessSensorRecord, ...]:
    """Validate stream-wide ordering, identity, time, and counter invariants."""

    materialized = tuple(records)
    if not materialized or not isinstance(materialized[0], ProcessSensorContext):
        raise ProcessSensorStreamValidationError("context record must be first")
    if (
        len(materialized) < 2
        or not isinstance(materialized[1], ProcessSensorHealth)
        or materialized[1].status is not ProcessSensorStatus.STARTED
    ):
        raise ProcessSensorStreamValidationError(
            "started health record must be second"
        )

    context = materialized[0]
    sensor_instance_id = context.sensor_instance_id
    previous_sequence: int | None = None
    previous_counters: tuple[int, ...] | None = None
    event_count = 0
    terminal_index: int | None = None

    for index, record in enumerate(materialized):
        if not isinstance(
            record, (ProcessSensorContext, ProcessLifecycleEvent, ProcessSensorHealth)
        ):
            raise ProcessSensorStreamValidationError(
                f"unsupported process sensor record type: {type(record).__name__}"
            )
        if index > 0 and isinstance(record, ProcessSensorContext):
            raise ProcessSensorStreamValidationError("context record must be first")

        if isinstance(record, ProcessLifecycleEvent):
            record_sensor_id = record.common.sensor_instance_id
            boot_ns = record.common.boot_ns
            sequence = record.common.sequence
            if previous_sequence is not None and sequence <= previous_sequence:
                raise ProcessSensorStreamValidationError(
                    "event sequence must be strictly increasing"
                )
            previous_sequence = sequence
            event_count += 1
        elif isinstance(record, ProcessSensorHealth):
            record_sensor_id = record.sensor_instance_id
            boot_ns = record.boot_ns
            if index != 1 and record.status is ProcessSensorStatus.STARTED:
                raise ProcessSensorStreamValidationError(
                    "started health record must be second and unique"
                )
            counters = tuple(getattr(record, name) for name in _COUNTER_FIELDS)
            if previous_counters is not None and any(
                current < previous
                for current, previous in zip(counters, previous_counters)
            ):
                raise ProcessSensorStreamValidationError(
                    "health counters cannot decrease in stream order"
                )
            previous_counters = counters
            if record.status in (
                ProcessSensorStatus.STOPPED,
                ProcessSensorStatus.FAILED,
            ):
                if terminal_index is not None:
                    raise ProcessSensorStreamValidationError(
                        "terminal health record must be unique"
                    )
                terminal_index = index
        else:
            record_sensor_id = record.sensor_instance_id
            boot_ns = record.started_boot_ns

        if record_sensor_id != sensor_instance_id:
            raise ProcessSensorStreamValidationError(
                "all records must share sensor_instance_id"
            )
        if boot_ns < context.started_boot_ns:
            raise ProcessSensorStreamValidationError(
                "record boot time cannot predate context started_boot_ns"
            )

    if terminal_index is not None and terminal_index != len(materialized) - 1:
        raise ProcessSensorStreamValidationError("terminal record must be last")
    if require_terminal and terminal_index is None:
        raise ProcessSensorStreamValidationError("terminal record is required")
    if terminal_index is not None:
        terminal = materialized[terminal_index]
        assert isinstance(terminal, ProcessSensorHealth)
        if terminal.events_written != event_count:
            raise ProcessSensorStreamValidationError(
                "terminal events_written must equal the number of event lines"
            )
    return materialized


def write_process_sensor_stream(
    path: Path,
    records: Iterable[ProcessSensorRecord],
    *,
    require_terminal: bool = True,
) -> None:
    """Atomically publish a new immutable sensor JSONL stream."""

    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    validated = validate_process_sensor_stream(
        records, require_terminal=require_terminal
    )
    fd, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            for record in validated:
                handle.write(encode_process_sensor_record(record))
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise ProcessSensorStreamAlreadyExistsError(str(destination)) from exc
    finally:
        temporary.unlink(missing_ok=True)


def read_process_sensor_stream(
    path: Path, *, require_terminal: bool = True
) -> tuple[ProcessSensorRecord, ...]:
    """Read and validate a raw process-lifecycle sensor stream."""

    return decode_process_sensor_stream(
        Path(path).read_bytes(), require_terminal=require_terminal
    )


def decode_process_sensor_stream(
    payload: bytes, *, require_terminal: bool = True
) -> tuple[ProcessSensorRecord, ...]:
    """Decode and validate an already-read process-lifecycle stream."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    records: list[ProcessSensorRecord] = []
    for line_number, raw_line in enumerate(payload.splitlines(), 1):
        if not raw_line.strip():
            raise ProcessSensorRecordDecodeError(
                f"blank JSONL record at line {line_number}"
            )
        try:
            records.append(decode_process_sensor_record_line(raw_line))
        except ProcessSensorRecordDecodeError as exc:
            raise ProcessSensorRecordDecodeError(
                f"{exc} at line {line_number}"
            ) from exc
    return validate_process_sensor_stream(records, require_terminal=require_terminal)
