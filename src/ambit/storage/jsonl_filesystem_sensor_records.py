"""Strict canonical JSONL for raw AMBIT filesystem sensor evidence."""

from __future__ import annotations

import base64
import binascii
import enum
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Iterable

from ..schemas.filesystem_sensor_records import (
    FILESYSTEM_SENSOR_SCHEMA_V01,
    FilesystemAccessMode,
    FilesystemEventCommon,
    FilesystemObjectIdentity,
    FilesystemObjectReference,
    FilesystemOperation,
    FilesystemOperationEvent,
    FilesystemOperationOutcome,
    FilesystemPathObservation,
    FilesystemPathResolution,
    FilesystemReferenceRole,
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorRecord,
    FilesystemSensorRecordValidationError,
    FilesystemSensorScopeMatch,
    FilesystemSensorScopeType,
    FilesystemSensorStatus,
)


FILESYSTEM_SENSOR_JSONL_SCHEMA_V01 = "ambit.filesystem-sensor-jsonl/v0.1"
FILESYSTEM_SENSOR_JSONL_SCHEMA_V02 = "ambit.filesystem-sensor-jsonl/v0.2"


class FilesystemSensorRecordDecodeError(ValueError):
    """Raised when a JSONL line is invalid, ambiguous, or noncanonical."""


class FilesystemSensorStreamValidationError(ValueError):
    """Raised when individually valid records do not form one valid stream."""


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise FilesystemSensorRecordDecodeError(f"{label} must be an object")
    missing = fields - set(value)
    unexpected = set(value) - fields
    if missing:
        raise FilesystemSensorRecordDecodeError(
            f"{label} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise FilesystemSensorRecordDecodeError(
            f"{label} has unexpected fields: {', '.join(sorted(unexpected))}"
        )
    return value


def _enum(enum_type: type[enum.Enum], value: object, field: str):
    try:
        return enum_type(value)
    except (TypeError, ValueError) as exc:
        raise FilesystemSensorRecordDecodeError(f"invalid {field}") from exc


def _binary(value: bytes) -> dict[str, str]:
    return {
        "encoding": "base64",
        "data": base64.b64encode(value).decode("ascii"),
    }


def _parse_binary(value: object, field: str) -> bytes:
    data = _exact(value, {"encoding", "data"}, field)
    if data["encoding"] != "base64" or not isinstance(data["data"], str):
        raise FilesystemSensorRecordDecodeError(f"invalid {field} encoding")
    try:
        raw = base64.b64decode(data["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise FilesystemSensorRecordDecodeError(f"invalid {field} base64") from exc
    if base64.b64encode(raw).decode("ascii") != data["data"]:
        raise FilesystemSensorRecordDecodeError(f"noncanonical {field} base64")
    return raw


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise FilesystemSensorRecordDecodeError("invalid UTC timestamp")
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FilesystemSensorRecordDecodeError("invalid UTC timestamp") from exc
    if _timestamp(result) != value:
        raise FilesystemSensorRecordDecodeError("noncanonical UTC timestamp")
    return result


def _context_data(value: FilesystemSensorContext) -> dict[str, object]:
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
        "capture_contract": value.capture_contract,
        "scope_type": value.scope_type.value,
        "scope_match": value.scope_match.value,
        "ring_buffer_capacity_bytes": value.ring_buffer_capacity_bytes,
        "drain_interval_microseconds": value.drain_interval_microseconds,
        "maximum_path_bytes": value.maximum_path_bytes,
        "target_cgroup_id": value.target_cgroup_id,
        "target_cgroup_path": value.target_cgroup_path,
        "started_at_utc": _timestamp(value.started_at_utc),
        "started_boot_ns": value.started_boot_ns,
    }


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
    "capture_contract",
    "scope_type",
    "scope_match",
    "ring_buffer_capacity_bytes",
    "drain_interval_microseconds",
    "maximum_path_bytes",
    "target_cgroup_id",
    "target_cgroup_path",
    "started_at_utc",
    "started_boot_ns",
}


def _parse_context(value: object) -> FilesystemSensorContext:
    data = _exact(value, _CONTEXT_FIELDS, "context payload")
    return FilesystemSensorContext(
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
        capture_contract=data["capture_contract"],
        scope_type=_enum(FilesystemSensorScopeType, data["scope_type"], "scope_type"),
        scope_match=_enum(FilesystemSensorScopeMatch, data["scope_match"], "scope_match"),
        ring_buffer_capacity_bytes=data["ring_buffer_capacity_bytes"],
        drain_interval_microseconds=data["drain_interval_microseconds"],
        maximum_path_bytes=data["maximum_path_bytes"],
        target_cgroup_id=data["target_cgroup_id"],
        target_cgroup_path=data["target_cgroup_path"],
        started_at_utc=_parse_timestamp(data["started_at_utc"]),
        started_boot_ns=data["started_boot_ns"],
        schema_version=data["schema_version"],
    )


def _common_data(value: FilesystemEventCommon) -> dict[str, object]:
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
        "comm": _binary(value.comm),
    }


_COMMON_FIELDS = {
    "sensor_instance_id", "sequence", "boot_ns", "cpu", "cgroup_id",
    "pid", "tgid", "uid", "gid", "comm",
}


def _parse_common(value: object) -> FilesystemEventCommon:
    data = _exact(value, _COMMON_FIELDS, "event common")
    return FilesystemEventCommon(
        sensor_instance_id=data["sensor_instance_id"],
        sequence=data["sequence"],
        boot_ns=data["boot_ns"],
        cpu=data["cpu"],
        cgroup_id=data["cgroup_id"],
        pid=data["pid"],
        tgid=data["tgid"],
        uid=data["uid"],
        gid=data["gid"],
        comm=_parse_binary(data["comm"], "comm"),
    )


def _path_data(value: FilesystemPathObservation) -> dict[str, object]:
    return {
        "resolution": value.resolution.value,
        "path": None if value.path is None else _binary(value.path),
        "dirfd": value.dirfd,
        "truncated": value.truncated,
    }


def _parse_path(value: object) -> FilesystemPathObservation:
    data = _exact(value, {"resolution", "path", "dirfd", "truncated"}, "path")
    return FilesystemPathObservation(
        resolution=_enum(FilesystemPathResolution, data["resolution"], "resolution"),
        path=None if data["path"] is None else _parse_binary(data["path"], "path"),
        dirfd=data["dirfd"],
        truncated=data["truncated"],
    )


def _identity_data(value: FilesystemObjectIdentity) -> dict[str, int]:
    return {
        "mount_namespace_inode": value.mount_namespace_inode,
        "mount_id": value.mount_id,
        "device_major": value.device_major,
        "device_minor": value.device_minor,
        "inode": value.inode,
    }


_IDENTITY_FIELDS = {
    "mount_namespace_inode", "mount_id", "device_major", "device_minor", "inode",
}


def _parse_identity(value: object) -> FilesystemObjectIdentity:
    data = _exact(value, _IDENTITY_FIELDS, "object identity")
    return FilesystemObjectIdentity(**data)


def _reference_data(value: FilesystemObjectReference) -> dict[str, object]:
    return {
        "role": value.role.value,
        "path": _path_data(value.path),
        "object_identity": (
            None if value.object_identity is None else _identity_data(value.object_identity)
        ),
    }


def _parse_reference(value: object) -> FilesystemObjectReference:
    data = _exact(value, {"role", "path", "object_identity"}, "reference")
    return FilesystemObjectReference(
        role=_enum(FilesystemReferenceRole, data["role"], "role"),
        path=_parse_path(data["path"]),
        object_identity=(
            None
            if data["object_identity"] is None
            else _parse_identity(data["object_identity"])
        ),
    )


_EVENT_FIELDS = {
    "common", "operation", "outcome", "errno", "references",
    "access_modes", "bytes_transferred", "source",
}


def _event_data(value: FilesystemOperationEvent) -> dict[str, object]:
    return {
        "common": _common_data(value.common),
        "operation": value.operation.value,
        "outcome": value.outcome.value,
        "errno": value.errno,
        "references": [_reference_data(item) for item in value.references],
        "access_modes": [item.value for item in value.access_modes],
        "bytes_transferred": value.bytes_transferred,
        "source": value.source,
    }


def _parse_event(value: object) -> FilesystemOperationEvent:
    data = _exact(value, _EVENT_FIELDS, "event payload")
    if not isinstance(data["references"], list) or not isinstance(data["access_modes"], list):
        raise FilesystemSensorRecordDecodeError("event lists are invalid")
    return FilesystemOperationEvent(
        common=_parse_common(data["common"]),
        operation=_enum(FilesystemOperation, data["operation"], "operation"),
        outcome=_enum(FilesystemOperationOutcome, data["outcome"], "outcome"),
        errno=data["errno"],
        references=tuple(_parse_reference(item) for item in data["references"]),
        access_modes=tuple(
            _enum(FilesystemAccessMode, item, "access mode")
            for item in data["access_modes"]
        ),
        bytes_transferred=data["bytes_transferred"],
        source=data["source"],
    )


_HEALTH_FIELDS = {
    "sensor_instance_id", "status", "boot_ns", "syscall_entries_observed",
    "objects_enriched", "syscall_exits_observed", "kernel_operations_observed",
    "ring_events_submitted", "ring_reservation_failures",
    "userspace_events_received", "abi_records_rejected", "events_written",
    "userspace_write_failures", "pending_misses", "pending_update_failures",
    "error_code",
}
_COUNTERS = (
    "syscall_entries_observed", "objects_enriched", "syscall_exits_observed",
    "kernel_operations_observed", "ring_events_submitted",
    "ring_reservation_failures", "userspace_events_received",
    "abi_records_rejected", "events_written", "userspace_write_failures",
    "pending_misses", "pending_update_failures", "unadmitted_exits",
)


def _health_data(value: FilesystemSensorHealth) -> dict[str, object]:
    return {
        "sensor_instance_id": value.sensor_instance_id,
        "status": value.status.value,
        "boot_ns": value.boot_ns,
        **{field: getattr(value, field) for field in _COUNTERS if field != "unadmitted_exits"},
        **({"operation_boundary": value.operation_boundary, "unadmitted_exits": value.unadmitted_exits}
           if value.operation_boundary is not None else {}),
        "error_code": value.error_code,
    }


def _parse_health(value: object, *, entry_boundary: bool = False) -> FilesystemSensorHealth:
    extra = {"operation_boundary", "unadmitted_exits"} if entry_boundary else set()
    data = _exact(value, _HEALTH_FIELDS | extra, "health payload")
    if entry_boundary and data["operation_boundary"] != "entry-admitted-openat":
        raise FilesystemSensorRecordDecodeError("v0.2 health requires explicit entry boundary")
    return FilesystemSensorHealth(
        sensor_instance_id=data["sensor_instance_id"],
        status=_enum(FilesystemSensorStatus, data["status"], "status"),
        boot_ns=data["boot_ns"],
        syscall_entries_observed=data["syscall_entries_observed"],
        objects_enriched=data["objects_enriched"],
        syscall_exits_observed=data["syscall_exits_observed"],
        kernel_operations_observed=data["kernel_operations_observed"],
        ring_events_submitted=data["ring_events_submitted"],
        ring_reservation_failures=data["ring_reservation_failures"],
        userspace_events_received=data["userspace_events_received"],
        abi_records_rejected=data["abi_records_rejected"],
        events_written=data["events_written"],
        userspace_write_failures=data["userspace_write_failures"],
        pending_misses=data["pending_misses"],
        pending_update_failures=data["pending_update_failures"],
        error_code=data["error_code"],
        operation_boundary=data.get("operation_boundary"),
        unadmitted_exits=data.get("unadmitted_exits", 0),
    )


def _record_data(record: FilesystemSensorRecord) -> dict[str, object]:
    if isinstance(record, FilesystemSensorContext):
        kind, payload = "context", _context_data(record)
    elif isinstance(record, FilesystemOperationEvent):
        kind, payload = "event", _event_data(record)
    elif isinstance(record, FilesystemSensorHealth):
        kind, payload = "health", _health_data(record)
    else:
        raise FilesystemSensorStreamValidationError("unsupported record type")
    return {
        "schema_version": (FILESYSTEM_SENSOR_JSONL_SCHEMA_V02
                           if isinstance(record, FilesystemSensorHealth) and record.operation_boundary is not None
                           else FILESYSTEM_SENSOR_JSONL_SCHEMA_V01),
        "record_kind": kind,
        "payload": payload,
    }


def encode_filesystem_sensor_record(record: FilesystemSensorRecord) -> bytes:
    try:
        return (
            json.dumps(
                _record_data(record),
                allow_nan=False,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise FilesystemSensorStreamValidationError("record is not encodable") from exc


def decode_filesystem_sensor_record(payload: bytes) -> FilesystemSensorRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        decoded = json.loads(payload)
        root = _exact(
            decoded, {"schema_version", "record_kind", "payload"}, "record"
        )
        version = root["schema_version"]
        if version not in (FILESYSTEM_SENSOR_JSONL_SCHEMA_V01, FILESYSTEM_SENSOR_JSONL_SCHEMA_V02):
            raise FilesystemSensorRecordDecodeError("unsupported schema")
        kind = root["record_kind"]
        if version == FILESYSTEM_SENSOR_JSONL_SCHEMA_V02 and kind != "health":
            raise FilesystemSensorRecordDecodeError("v0.2 extends health only")
        if kind == "context":
            result = _parse_context(root["payload"])
        elif kind == "event":
            result = _parse_event(root["payload"])
        elif kind == "health":
            result = _parse_health(root["payload"], entry_boundary=version == FILESYSTEM_SENSOR_JSONL_SCHEMA_V02)
        else:
            raise FilesystemSensorRecordDecodeError("invalid record kind")
    except FilesystemSensorRecordDecodeError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError,
            FilesystemSensorRecordValidationError) as exc:
        raise FilesystemSensorRecordDecodeError("record violates schema") from exc
    if encode_filesystem_sensor_record(result) != payload:
        raise FilesystemSensorRecordDecodeError("record is not canonical")
    return result


def validate_filesystem_sensor_stream(
    records: Iterable[FilesystemSensorRecord],
    *,
    require_terminal: bool = True,
) -> tuple[FilesystemSensorRecord, ...]:
    result = tuple(records)
    if not result or not isinstance(result[0], FilesystemSensorContext):
        raise FilesystemSensorStreamValidationError("context record must be first")
    if (
        len(result) < 2
        or not isinstance(result[1], FilesystemSensorHealth)
        or result[1].status is not FilesystemSensorStatus.STARTED
    ):
        raise FilesystemSensorStreamValidationError("started health must be second")
    context = result[0]
    event_count = 0
    terminal_index: int | None = None
    prior_counters: tuple[int, ...] | None = None
    for index, record in enumerate(result):
        if isinstance(record, FilesystemSensorContext):
            if index:
                raise FilesystemSensorStreamValidationError("context record must be first")
            sensor_id, boot_ns = record.sensor_instance_id, record.started_boot_ns
        elif isinstance(record, FilesystemOperationEvent):
            sensor_id, boot_ns = record.common.sensor_instance_id, record.common.boot_ns
            event_count += 1
            if record.common.sequence != event_count:
                raise FilesystemSensorStreamValidationError(
                    "event sequence must be contiguous from one"
                )
            if (
                context.scope_match is FilesystemSensorScopeMatch.EXACT
                and record.common.cgroup_id != context.target_cgroup_id
            ):
                raise FilesystemSensorStreamValidationError(
                    "exact scope event has the wrong cgroup"
                )
            for reference in record.references:
                if (
                    reference.path.path is not None
                    and len(reference.path.path) > context.maximum_path_bytes
                ):
                    raise FilesystemSensorStreamValidationError(
                        "event path exceeds declared maximum"
                    )
        elif isinstance(record, FilesystemSensorHealth):
            sensor_id, boot_ns = record.sensor_instance_id, record.boot_ns
            if record.operation_boundary != result[1].operation_boundary:
                raise FilesystemSensorStreamValidationError("health accounting boundary changed within source")
            if index != 1 and record.status is FilesystemSensorStatus.STARTED:
                raise FilesystemSensorStreamValidationError("started health must be unique")
            counters = tuple(getattr(record, field) for field in _COUNTERS)
            if prior_counters is not None and any(
                current < previous
                for current, previous in zip(counters, prior_counters)
            ):
                raise FilesystemSensorStreamValidationError(
                    "health counters must be monotonic"
                )
            prior_counters = counters
            if record.status in (
                FilesystemSensorStatus.STOPPED,
                FilesystemSensorStatus.FAILED,
            ):
                if terminal_index is not None:
                    raise FilesystemSensorStreamValidationError(
                        "terminal health must be unique"
                    )
                terminal_index = index
        else:
            raise FilesystemSensorStreamValidationError("unsupported record type")
        if sensor_id != context.sensor_instance_id:
            raise FilesystemSensorStreamValidationError(
                "all records must share the sensor instance"
            )
        if boot_ns < context.started_boot_ns:
            raise FilesystemSensorStreamValidationError(
                "record boot time cannot predate sensor start"
            )
    if terminal_index is not None and terminal_index != len(result) - 1:
        raise FilesystemSensorStreamValidationError("terminal health must be last")
    if require_terminal and terminal_index is None:
        raise FilesystemSensorStreamValidationError("terminal health is required")
    if terminal_index is not None:
        terminal = result[terminal_index]
        assert isinstance(terminal, FilesystemSensorHealth)
        if terminal.events_written != event_count:
            raise FilesystemSensorStreamValidationError(
                "terminal event count disagrees with event lines"
            )
    return result


def write_filesystem_sensor_stream(
    path: Path,
    records: Iterable[FilesystemSensorRecord],
    *,
    require_terminal: bool = True,
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    validated = validate_filesystem_sensor_stream(
        records, require_terminal=require_terminal
    )
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            for record in validated:
                stream.write(encode_filesystem_sensor_record(record))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_filesystem_sensor_stream(
    path: Path,
    *,
    require_terminal: bool = True,
) -> tuple[FilesystemSensorRecord, ...]:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise FilesystemSensorRecordDecodeError("stream must be a regular file")
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise FilesystemSensorRecordDecodeError("cannot read stream") from exc
    return decode_filesystem_sensor_stream(
        payload, require_terminal=require_terminal
    )


def decode_filesystem_sensor_stream(
    payload: bytes,
    *,
    require_terminal: bool = True,
) -> tuple[FilesystemSensorRecord, ...]:
    """Decode and validate an already-read canonical filesystem stream."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    records: list[FilesystemSensorRecord] = []
    for number, line in enumerate(payload.splitlines(keepends=True), 1):
        if not line.strip():
            raise FilesystemSensorRecordDecodeError(f"blank line at {number}")
        try:
            records.append(decode_filesystem_sensor_record(line))
        except FilesystemSensorRecordDecodeError as exc:
            raise FilesystemSensorRecordDecodeError(f"{exc} at line {number}") from exc
    return validate_filesystem_sensor_stream(
        records, require_terminal=require_terminal
    )
