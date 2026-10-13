"""Decode the fixed DNS calibration ABI and project canonical DNS events."""

from __future__ import annotations

import struct
import json
from dataclasses import dataclass
from pathlib import Path

from .network_dns_packet_projection import (
    DnsPacketProjectionError,
    parse_dns_query_v01,
    project_dns_response_v01,
)
from .schemas.network_sensor_records import (
    NetworkEventCommon,
    NetworkNameResolutionEvent,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorRecord,
    NetworkSensorStatus,
)
from .storage.jsonl_network_sensor_records import validate_network_sensor_stream


DNS_ABI_V01 = 1
DNS_RECORD_TYPE_V01 = 1
DNS_RECORD_BYTES_V01 = 1120
DNS_PAYLOAD_BYTES_V01 = 512
DNS_COMM_BYTES_V01 = 16
_RECORD = struct.Struct("<HHIQQQQIIIIIIHHHHHHHH16s512s512s")


class NetworkDnsCalibrationCaptureError(ValueError):
    """Raised when native DNS calibration evidence is malformed."""


_TERMINAL_FIELDS = {
    "abi_records_rejected", "disposition", "events_written", "pending_misses",
    "pending_queries", "pending_update_failures", "queries_observed",
    "responses_observed", "ring_events_submitted", "ring_reservation_failures",
    "runtime_status", "schema_version", "userspace_events_received",
    "userspace_write_failures",
}


@dataclass(frozen=True)
class NetworkDnsCalibrationRecordV01:
    query_boot_ns: int
    response_boot_ns: int
    cgroup_id: int
    network_namespace_inode: int
    query_cpu: int
    response_cpu: int
    pid: int
    tgid: int
    uid: int
    gid: int
    comm: bytes
    query_payload: bytes
    response_payload: bytes
    query_payload_truncated: bool
    response_payload_truncated: bool


def _positive(value: int, field: str) -> int:
    if value < 1:
        raise NetworkDnsCalibrationCaptureError(
            f"DNS calibration {field} identity is invalid"
        )
    return value


def _decode_record(payload: bytes) -> NetworkDnsCalibrationRecordV01:
    unpacked = _RECORD.unpack(payload)
    (
        abi_version,
        record_type,
        record_size,
        query_boot_ns,
        response_boot_ns,
        cgroup_id,
        network_namespace_inode,
        query_cpu,
        response_cpu,
        pid,
        tgid,
        uid,
        gid,
        query_length,
        response_length,
        query_truncated,
        response_truncated,
        comm_length,
        reserved0,
        reserved1,
        reserved2,
        raw_comm,
        raw_query,
        raw_response,
    ) = unpacked
    if (abi_version, record_type, record_size) != (
        DNS_ABI_V01,
        DNS_RECORD_TYPE_V01,
        DNS_RECORD_BYTES_V01,
    ):
        raise NetworkDnsCalibrationCaptureError("DNS calibration ABI is invalid")
    for value, field in (
        (query_boot_ns, "query time"),
        (response_boot_ns, "response time"),
        (cgroup_id, "cgroup"),
        (network_namespace_inode, "network namespace"),
        (pid, "PID"),
        (tgid, "TGID"),
    ):
        _positive(value, field)
    if response_boot_ns < query_boot_ns:
        raise NetworkDnsCalibrationCaptureError("DNS response predates query")
    if not 12 <= query_length <= DNS_PAYLOAD_BYTES_V01:
        raise NetworkDnsCalibrationCaptureError("DNS query length is invalid")
    if not 12 <= response_length <= DNS_PAYLOAD_BYTES_V01:
        raise NetworkDnsCalibrationCaptureError("DNS response length is invalid")
    if query_truncated not in (0, 1) or response_truncated not in (0, 1):
        raise NetworkDnsCalibrationCaptureError("DNS truncation flag is invalid")
    if not 1 <= comm_length <= DNS_COMM_BYTES_V01:
        raise NetworkDnsCalibrationCaptureError("DNS comm length is invalid")
    if (reserved0, reserved1, reserved2) != (0, 0, 0):
        raise NetworkDnsCalibrationCaptureError("DNS reserved fields are nonzero")
    if (
        any(raw_comm[comm_length:])
        or any(raw_query[query_length:])
        or any(raw_response[response_length:])
    ):
        raise NetworkDnsCalibrationCaptureError("DNS binary record zero tail is invalid")
    comm = raw_comm[:comm_length]
    if b"\0" in comm:
        raise NetworkDnsCalibrationCaptureError("DNS comm is invalid")
    return NetworkDnsCalibrationRecordV01(
        query_boot_ns,
        response_boot_ns,
        cgroup_id,
        network_namespace_inode,
        query_cpu,
        response_cpu,
        pid,
        tgid,
        uid,
        gid,
        comm,
        raw_query[:query_length],
        raw_response[:response_length],
        bool(query_truncated),
        bool(response_truncated),
    )


def decode_dns_calibration_records_v01(
    payload: bytes,
) -> tuple[NetworkDnsCalibrationRecordV01, ...]:
    """Decode a complete sequence of fixed-size native records."""

    if not isinstance(payload, bytes) or len(payload) % DNS_RECORD_BYTES_V01:
        raise NetworkDnsCalibrationCaptureError(
            "DNS raw byte count is not a record multiple"
        )
    return tuple(
        _decode_record(payload[offset : offset + DNS_RECORD_BYTES_V01])
        for offset in range(0, len(payload), DNS_RECORD_BYTES_V01)
    )


def project_dns_calibration_record_v01(
    record: NetworkDnsCalibrationRecordV01,
    sensor_instance_id: str,
    sequence: int,
) -> NetworkNameResolutionEvent:
    """Project one joined raw query/response record into the canonical stream."""

    if not isinstance(record, NetworkDnsCalibrationRecordV01):
        raise NetworkDnsCalibrationCaptureError("DNS calibration record is invalid")
    try:
        query = parse_dns_query_v01(record.query_payload)
        response = project_dns_response_v01(query, record.response_payload)
        return NetworkNameResolutionEvent(
            common=NetworkEventCommon(
                sensor_instance_id=sensor_instance_id,
                sequence=sequence,
                boot_ns=record.response_boot_ns,
                cpu=record.response_cpu,
                cgroup_id=record.cgroup_id,
                network_namespace_inode=record.network_namespace_inode,
                pid=record.pid,
                tgid=record.tgid,
                uid=record.uid,
                gid=record.gid,
                comm=record.comm,
            ),
            query_name=query.query_name,
            outcome=response.outcome,
            resolver_code=response.resolver_code,
            answers=response.answers,
            source="cgroup_skb_dns_v01",
            query_truncated=(
                record.query_payload_truncated or response.query_truncated
            ),
            answers_truncated=(
                record.response_payload_truncated or response.answers_truncated
            ),
        )
    except (DnsPacketProjectionError, TypeError, ValueError) as exc:
        raise NetworkDnsCalibrationCaptureError(
            "DNS packet evidence cannot be projected"
        ) from exc


def _terminal(payload: bytes) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkDnsCalibrationCaptureError("DNS terminal JSON is invalid") from exc
    if not isinstance(value, dict) or set(value) != _TERMINAL_FIELDS:
        raise NetworkDnsCalibrationCaptureError("DNS terminal fields are invalid")
    canonical = (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")
    if payload != canonical or value["schema_version"] != "ambit.network-dns-collector-terminal/v0.1":
        raise NetworkDnsCalibrationCaptureError("DNS terminal is noncanonical")
    for field in _TERMINAL_FIELDS - {"disposition", "schema_version"}:
        item = value[field]
        if isinstance(item, bool) or not isinstance(item, int) or item < 0:
            raise NetworkDnsCalibrationCaptureError(f"DNS terminal {field} is invalid")
    if value["disposition"] not in {"clean", "detected-incomplete"}:
        raise NetworkDnsCalibrationCaptureError("DNS terminal disposition is invalid")
    return value


def build_dns_calibration_stream_v01(
    context: NetworkSensorContext,
    raw_payload: bytes,
    terminal_payload: bytes,
) -> tuple[NetworkSensorRecord, ...]:
    """Finalize immutable DNS packet records with exact terminal accounting."""

    if not isinstance(context, NetworkSensorContext):
        raise TypeError("context must be NetworkSensorContext")
    records = decode_dns_calibration_records_v01(raw_payload)
    events = tuple(
        project_dns_calibration_record_v01(record, context.sensor_instance_id, index)
        for index, record in enumerate(records, 1)
    )
    terminal = _terminal(terminal_payload)
    queries = int(terminal["queries_observed"])
    responses = int(terminal["responses_observed"])
    submitted = int(terminal["ring_events_submitted"])
    received = int(terminal["userspace_events_received"])
    written = int(terminal["events_written"])
    ring_loss = int(terminal["ring_reservation_failures"])
    rejected = int(terminal["abi_records_rejected"])
    write_failures = int(terminal["userspace_write_failures"])
    incomplete = (
        terminal["disposition"] != "clean"
        or int(terminal["runtime_status"]) != 0
        or queries != responses
        or responses != submitted
        or submitted != received
        or written != len(events)
        or received != written + rejected + write_failures
        or ring_loss != 0
        or int(terminal["pending_queries"]) != 0
        or int(terminal["pending_misses"]) != 0
        or int(terminal["pending_update_failures"]) != 0
    )
    started = NetworkSensorHealth(
        context.sensor_instance_id, NetworkSensorStatus.STARTED,
        context.started_boot_ns, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, None,
    )
    stopped = NetworkSensorHealth(
        context.sensor_instance_id,
        NetworkSensorStatus.FAILED if incomplete else NetworkSensorStatus.STOPPED,
        max((item.common.boot_ns for item in events), default=context.started_boot_ns),
        0, 0, 0, queries, submitted, ring_loss, received, rejected, written,
        write_failures, "dns-collector-terminal-incomplete" if incomplete else None,
    )
    try:
        return validate_network_sensor_stream((context, started, *events, stopped))
    except ValueError as exc:
        raise NetworkDnsCalibrationCaptureError(
            "DNS terminal accounting cannot form a canonical stream"
        ) from exc


def build_dns_calibration_stream_from_files_v01(
    context: NetworkSensorContext,
    raw_path: Path,
    terminal_path: Path,
) -> tuple[NetworkSensorRecord, ...]:
    """Read only absolute regular non-symlink collector artifacts."""

    paths = (Path(raw_path), Path(terminal_path))
    if any(not path.is_absolute() or path.is_symlink() or not path.is_file() for path in paths):
        raise NetworkDnsCalibrationCaptureError("DNS collector artifact is unsafe")
    return build_dns_calibration_stream_v01(
        context, paths[0].read_bytes(), paths[1].read_bytes()
    )
