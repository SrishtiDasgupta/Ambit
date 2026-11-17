"""Trusted finalization of immutable production filesystem capture evidence."""

from __future__ import annotations

import json
from pathlib import Path

from .filesystem_sensor_abi import (
    FILESYSTEM_SENSOR_RECORD_BYTES_V01,
    decode_filesystem_open_record,
    project_filesystem_open_event,
)
from .schemas.filesystem_sensor_records import (
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorRecord,
    FilesystemSensorStatus,
)
from .storage.jsonl_filesystem_sensor_records import write_filesystem_sensor_stream


FILESYSTEM_COLLECTOR_TERMINAL_V01 = "ambit.filesystem-collector-terminal/v0.1"
FILESYSTEM_COLLECTOR_TERMINAL_V02 = "ambit.filesystem-collector-terminal/v0.2"
_TERMINAL_FIELDS = {
    "abi_records_rejected",
    "disposition",
    "events_written",
    "kernel_operations_observed",
    "objects_enriched",
    "pending_misses",
    "pending_update_failures",
    "ring_events_submitted",
    "ring_reservation_failures",
    "runtime_status",
    "schema_version",
    "syscall_entries_observed",
    "syscall_exits_observed",
    "userspace_events_received",
    "userspace_write_failures",
}
_COUNTER_FIELDS = _TERMINAL_FIELDS - {"disposition", "schema_version"}


class FilesystemCaptureFinalizationError(ValueError):
    """Raised when raw collector evidence is incomplete or contradictory."""


def _terminal_payload(payload: bytes) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemCaptureFinalizationError("terminal report is invalid") from exc
    if not isinstance(value, dict):
        raise FilesystemCaptureFinalizationError("terminal report is not an object")
    version = value.get("schema_version")
    if version not in (FILESYSTEM_COLLECTOR_TERMINAL_V01, FILESYSTEM_COLLECTOR_TERMINAL_V02):
        raise FilesystemCaptureFinalizationError("terminal report schema is unsupported")
    extra = {"unadmitted_exits", "operation_boundary"} if version == FILESYSTEM_COLLECTOR_TERMINAL_V02 else set()
    if set(value) != _TERMINAL_FIELDS | extra:
        raise FilesystemCaptureFinalizationError("terminal report fields are not exact")
    if value["disposition"] not in {"clean", "detected-incomplete"}:
        raise FilesystemCaptureFinalizationError("terminal disposition is invalid")
    for field in _COUNTER_FIELDS | (extra - {"operation_boundary"}):
        counter = value[field]
        if isinstance(counter, bool) or not isinstance(counter, int) or counter < 0:
            raise FilesystemCaptureFinalizationError(f"terminal {field} is invalid")
    if version == FILESYSTEM_COLLECTOR_TERMINAL_V02:
        if (value["operation_boundary"] != "entry-admitted-openat"
                or value["unadmitted_exits"] > value["syscall_exits_observed"]):
            raise FilesystemCaptureFinalizationError("terminal operation boundary accounting is invalid")
        if value["disposition"] == "clean" and value["runtime_status"] != 0:
            raise FilesystemCaptureFinalizationError("clean terminal has a runtime failure")
    return value


def build_filesystem_sensor_stream_from_bytes(
    raw_payload: bytes,
    terminal_payload: bytes,
    context: FilesystemSensorContext,
) -> tuple[FilesystemSensorRecord, ...]:
    """Validate already-bound collector bytes and return their semantic stream."""

    if not isinstance(raw_payload, bytes) or not isinstance(terminal_payload, bytes):
        raise TypeError("capture payloads must be bytes")
    if len(raw_payload) % FILESYSTEM_SENSOR_RECORD_BYTES_V01:
        raise FilesystemCaptureFinalizationError("raw capture ends in a partial record")
    terminal = _terminal_payload(terminal_payload)
    raw_records = tuple(
        decode_filesystem_open_record(
            raw_payload[offset:offset + FILESYSTEM_SENSOR_RECORD_BYTES_V01]
        )
        for offset in range(
            0, len(raw_payload), FILESYSTEM_SENSOR_RECORD_BYTES_V01
        )
    )
    if terminal["events_written"] != len(raw_records):
        raise FilesystemCaptureFinalizationError(
            "terminal event count disagrees with raw capture"
        )
    events = tuple(
        project_filesystem_open_event(record, context.sensor_instance_id, index)
        for index, record in enumerate(raw_records, 1)
    )
    started = FilesystemSensorHealth(
        sensor_instance_id=context.sensor_instance_id,
        status=FilesystemSensorStatus.STARTED,
        boot_ns=context.started_boot_ns,
        syscall_entries_observed=0,
        objects_enriched=0,
        syscall_exits_observed=0,
        kernel_operations_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
        pending_misses=0,
        pending_update_failures=0,
        error_code=None,
        operation_boundary=terminal.get("operation_boundary"),
    )
    status = (
        FilesystemSensorStatus.STOPPED
        if terminal["disposition"] == "clean"
        else FilesystemSensorStatus.FAILED
    )
    terminal_health = FilesystemSensorHealth(
        sensor_instance_id=context.sensor_instance_id,
        status=status,
        boot_ns=max(
            (record.exit_boot_ns for record in raw_records),
            default=context.started_boot_ns,
        ),
        syscall_entries_observed=terminal["syscall_entries_observed"],
        objects_enriched=terminal["objects_enriched"],
        syscall_exits_observed=terminal["syscall_exits_observed"],
        kernel_operations_observed=terminal["kernel_operations_observed"],
        ring_events_submitted=terminal["ring_events_submitted"],
        ring_reservation_failures=terminal["ring_reservation_failures"],
        userspace_events_received=terminal["userspace_events_received"],
        abi_records_rejected=terminal["abi_records_rejected"],
        events_written=terminal["events_written"],
        userspace_write_failures=terminal["userspace_write_failures"],
        pending_misses=terminal["pending_misses"],
        pending_update_failures=terminal["pending_update_failures"],
        operation_boundary=terminal.get("operation_boundary"),
        unadmitted_exits=terminal.get("unadmitted_exits", 0),
        error_code=(
            None
            if status is FilesystemSensorStatus.STOPPED
            else "collector-incomplete"
        ),
    )
    return (context, started, *events, terminal_health)


def build_filesystem_sensor_stream(
    raw_path: Path,
    terminal_path: Path,
    context: FilesystemSensorContext,
) -> tuple[FilesystemSensorRecord, ...]:
    """Validate raw evidence and return its canonical semantic stream."""

    source = Path(raw_path)
    if source.is_symlink() or not source.is_file():
        raise FilesystemCaptureFinalizationError("raw capture must be a regular file")
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise FilesystemCaptureFinalizationError("raw capture cannot be read") from exc
    terminal_source = Path(terminal_path)
    if terminal_source.is_symlink() or not terminal_source.is_file():
        raise FilesystemCaptureFinalizationError(
            "terminal report must be a regular file"
        )
    try:
        terminal_payload = terminal_source.read_bytes()
    except OSError as exc:
        raise FilesystemCaptureFinalizationError("terminal report is invalid") from exc
    return build_filesystem_sensor_stream_from_bytes(
        payload, terminal_payload, context
    )


def finalize_filesystem_sensor_capture(
    raw_path: Path,
    terminal_path: Path,
    context: FilesystemSensorContext,
    destination: Path,
) -> tuple[FilesystemSensorRecord, ...]:
    """Write one immutable canonical JSONL derivation from raw evidence."""

    records = build_filesystem_sensor_stream(raw_path, terminal_path, context)
    write_filesystem_sensor_stream(destination, records)
    return records
