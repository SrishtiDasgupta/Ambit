"""Fail-closed finalization for the narrow network-connect qualification collector."""

from __future__ import annotations

import json
from pathlib import Path

from .network_connect_qualification import (
    NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01,
    NetworkConnectQualificationValidationError,
    decode_network_connect_qualification_record,
)
from .network_connect_qualification_v02 import (
    NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02,
    NetworkConnectQualificationV02ValidationError,
    decode_network_connect_qualification_record_v02,
)
from .network_socket_operation_v03 import (
    NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03,
    NetworkSocketOperationV03ValidationError,
    decode_network_socket_operation_record_v03,
)
from .network_socket_record_decoder import decode_network_socket_record, socket_record_bytes
from .schemas.network_sensor_records import (
    NETWORK_SENSOR_SCHEMA_V02,
    NETWORK_SENSOR_SCHEMA_V05,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorRecord,
    NetworkSensorStatus,
)
from .storage.jsonl_network_sensor_records import validate_network_sensor_stream


_TERMINAL_SCHEMA = "ambit.network-connect-qualification-terminal/v0.1"
_TERMINAL_FIELDS = {
    "abi_records_rejected",
    "disposition",
    "events_written",
    "kernel_operations_observed",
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


class NetworkConnectQualificationCaptureError(ValueError):
    """Raised when collector output cannot become a canonical evidence stream."""


def _integer(value: object, field: str) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
        or value > (1 << 64) - 1
    ):
        raise NetworkConnectQualificationCaptureError(f"terminal {field} is invalid")
    return value


def _terminal(payload: bytes) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkConnectQualificationCaptureError("terminal JSON is invalid") from exc
    if not isinstance(value, dict) or set(value) != _TERMINAL_FIELDS:
        raise NetworkConnectQualificationCaptureError("terminal field set is invalid")
    canonical = (
        json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")
    if payload != canonical:
        raise NetworkConnectQualificationCaptureError("terminal JSON is not canonical")
    if value["schema_version"] != _TERMINAL_SCHEMA:
        raise NetworkConnectQualificationCaptureError("terminal schema is invalid")
    if value["disposition"] not in {"clean", "detected-incomplete"}:
        raise NetworkConnectQualificationCaptureError("terminal disposition is invalid")
    for field in _TERMINAL_FIELDS - {"schema_version", "disposition"}:
        _integer(value[field], field)
    return value


def _build_network_connect_qualification_stream(
    context: NetworkSensorContext,
    raw_payload: bytes,
    terminal_payload: bytes,
    *,
    record_bytes: int,
    decoder: object,
) -> tuple[NetworkSensorRecord, ...]:
    """Convert immutable raw records plus terminal accounting into canonical JSONL records."""

    if not isinstance(context, NetworkSensorContext):
        raise TypeError("context must be a NetworkSensorContext")
    if not isinstance(raw_payload, bytes) or not isinstance(terminal_payload, bytes):
        raise TypeError("collector artifacts must be bytes")
    if len(raw_payload) % record_bytes:
        raise NetworkConnectQualificationCaptureError("raw payload has a partial record")
    terminal = _terminal(terminal_payload)
    try:
        decoded = tuple(
            decoder(  # type: ignore[operator]
                raw_payload[offset : offset + record_bytes]
            )
            for offset in range(0, len(raw_payload), record_bytes)
        )
        events = tuple(
            record.to_network_socket_event(
                sensor_instance_id=context.sensor_instance_id,
                sequence=index,
            )
            for index, record in enumerate(decoded, 1)
        )
    except (
        NetworkConnectQualificationValidationError,
        NetworkConnectQualificationV02ValidationError,
        NetworkSocketOperationV03ValidationError,
    ) as exc:
        raise NetworkConnectQualificationCaptureError("raw ABI record is invalid") from exc
    entries = _integer(terminal["syscall_entries_observed"], "syscall_entries_observed")
    exits = _integer(terminal["syscall_exits_observed"], "syscall_exits_observed")
    submitted = _integer(terminal["ring_events_submitted"], "ring_events_submitted")
    received = _integer(terminal["userspace_events_received"], "userspace_events_received")
    written = _integer(terminal["events_written"], "events_written")
    rejected = _integer(terminal["abi_records_rejected"], "abi_records_rejected")
    write_failures = _integer(terminal["userspace_write_failures"], "userspace_write_failures")
    ring_failures = _integer(terminal["ring_reservation_failures"], "ring_reservation_failures")
    pending_misses = _integer(terminal["pending_misses"], "pending_misses")
    kernel_operations = _integer(terminal["kernel_operations_observed"], "kernel_operations_observed")
    unaccounted_exits = exits - submitted - ring_failures
    unmatched_exits = 0
    if unaccounted_exits:
        if (unaccounted_exits <= 0 or unaccounted_exits != pending_misses
                or kernel_operations != exits or terminal["disposition"] != "detected-incomplete"):
            raise NetworkConnectQualificationCaptureError("terminal exit accounting is inconsistent")
        unmatched_exits = unaccounted_exits
    incomplete = (
        terminal["disposition"] != "clean"
        or _integer(terminal["runtime_status"], "runtime_status") != 0
        or kernel_operations != exits
        or entries < exits
        or submitted != exits
        or received != submitted
        or written != len(events)
        or rejected != 0
        or write_failures != 0
        or ring_failures != 0
        or pending_misses != 0
        or _integer(terminal["pending_update_failures"], "pending_update_failures") != 0
    )
    terminal_boot_ns = max(
        (event.common.boot_ns for event in events), default=context.started_boot_ns
    )
    terminal_health = NetworkSensorHealth(
        sensor_instance_id=context.sensor_instance_id,
        status=NetworkSensorStatus.FAILED if incomplete else NetworkSensorStatus.STOPPED,
        boot_ns=terminal_boot_ns,
        socket_entries_observed=entries,
        socket_exits_observed=exits,
        pending_socket_operations=entries - exits,
        name_queries_observed=0,
        events_submitted=submitted,
        ring_reservation_failures=ring_failures,
        userspace_events_received=received,
        abi_records_rejected=rejected,
        events_written=written,
        userspace_write_failures=write_failures,
        error_code="collector-terminal-incomplete" if incomplete else None,
        schema_version=NETWORK_SENSOR_SCHEMA_V05 if unmatched_exits else NETWORK_SENSOR_SCHEMA_V02,
        unmatched_socket_exits=unmatched_exits,
    )
    try:
        return validate_network_sensor_stream((
            context,
            NetworkSensorHealth(
                sensor_instance_id=context.sensor_instance_id,
                status=NetworkSensorStatus.STARTED,
                boot_ns=context.started_boot_ns,
                socket_entries_observed=0,
                socket_exits_observed=0,
                pending_socket_operations=0,
                name_queries_observed=0,
                events_submitted=0,
                ring_reservation_failures=0,
                userspace_events_received=0,
                abi_records_rejected=0,
                events_written=0,
                userspace_write_failures=0,
                error_code=None,
            ),
            *events,
            terminal_health,
        ))
    except ValueError as exc:
        raise NetworkConnectQualificationCaptureError(
            "terminal accounting cannot form a canonical stream"
        ) from exc


def build_network_connect_qualification_stream(
    context: NetworkSensorContext,
    raw_payload: bytes,
    terminal_payload: bytes,
) -> tuple[NetworkSensorRecord, ...]:
    """Finalize the immutable v0.1 successful-IPv4/TCP raw stream."""

    return _build_network_connect_qualification_stream(
        context, raw_payload, terminal_payload,
        record_bytes=NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01,
        decoder=decode_network_connect_qualification_record,
    )


def build_network_connect_qualification_v02_stream(
    context: NetworkSensorContext,
    raw_payload: bytes,
    terminal_payload: bytes,
) -> tuple[NetworkSensorRecord, ...]:
    """Finalize the versioned general-connect raw stream without changing v0.1."""

    return _build_network_connect_qualification_stream(
        context, raw_payload, terminal_payload,
        record_bytes=NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02,
        decoder=decode_network_connect_qualification_record_v02,
    )


def build_network_socket_operation_v03_stream(
    context: NetworkSensorContext,
    raw_payload: bytes,
    terminal_payload: bytes,
) -> tuple[NetworkSensorRecord, ...]:
    """Finalize the generic v0.3 socket-operation stream."""

    return _build_network_connect_qualification_stream(
        context,
        raw_payload,
        terminal_payload,
        record_bytes=NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03,
        decoder=decode_network_socket_operation_record_v03,
    )


def build_network_socket_operation_stream(context: NetworkSensorContext, raw_payload: bytes,
                                         terminal_payload: bytes) -> tuple[NetworkSensorRecord, ...]:
    """Admit explicit peer-operation and disconnect subtypes without coercion."""
    return _build_network_connect_qualification_stream(context, raw_payload, terminal_payload,
        record_bytes=socket_record_bytes(context), decoder=decode_network_socket_record)


def build_network_connect_qualification_stream_from_files(
    context: NetworkSensorContext,
    raw_path: Path,
    terminal_path: Path,
) -> tuple[NetworkSensorRecord, ...]:
    """Read only regular non-symlink collector artifacts before finalization."""

    for path, label in ((Path(raw_path), "raw"), (Path(terminal_path), "terminal")):
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise NetworkConnectQualificationCaptureError(
                f"{label} artifact must be an absolute regular non-symlink file"
            )
    try:
        return build_network_connect_qualification_stream(
            context, Path(raw_path).read_bytes(), Path(terminal_path).read_bytes()
        )
    except OSError as exc:
        raise NetworkConnectQualificationCaptureError("collector artifacts cannot be read") from exc


def build_network_connect_qualification_v02_stream_from_files(
    context: NetworkSensorContext,
    raw_path: Path,
    terminal_path: Path,
) -> tuple[NetworkSensorRecord, ...]:
    """Read trusted v0.2 collector files and finalize the general-connect stream."""

    for path, label in ((Path(raw_path), "raw"), (Path(terminal_path), "terminal")):
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise NetworkConnectQualificationCaptureError(
                f"{label} artifact must be an absolute regular non-symlink file"
            )
    try:
        return build_network_connect_qualification_v02_stream(
            context, Path(raw_path).read_bytes(), Path(terminal_path).read_bytes()
        )
    except OSError as exc:
        raise NetworkConnectQualificationCaptureError("collector artifacts cannot be read") from exc


def build_network_socket_operation_v03_stream_from_files(
    context: NetworkSensorContext,
    raw_path: Path,
    terminal_path: Path,
) -> tuple[NetworkSensorRecord, ...]:
    """Read trusted v0.3 collector files and finalize generic socket operations."""

    for path, label in ((Path(raw_path), "raw"), (Path(terminal_path), "terminal")):
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise NetworkConnectQualificationCaptureError(
                f"{label} artifact must be an absolute regular non-symlink file"
            )
    try:
        return build_network_socket_operation_v03_stream(
            context,
            Path(raw_path).read_bytes(),
            Path(terminal_path).read_bytes(),
        )
    except OSError as exc:
        raise NetworkConnectQualificationCaptureError(
            "collector artifacts cannot be read"
        ) from exc
