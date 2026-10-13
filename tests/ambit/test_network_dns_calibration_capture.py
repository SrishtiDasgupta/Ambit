from __future__ import annotations

import struct
import json
from datetime import datetime, timezone

import pytest

from src.ambit.network_dns_calibration_capture import (
    DNS_RECORD_BYTES_V01,
    NetworkDnsCalibrationCaptureError,
    decode_dns_calibration_records_v01,
    project_dns_calibration_record_v01,
    build_dns_calibration_stream_v01,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkOperationOutcome,
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
    NetworkSensorStatus,
)


def dns_name(value: str) -> bytes:
    return b"".join(bytes((len(part),)) + part.encode() for part in value.split(".")) + b"\0"


def query() -> bytes:
    return b"\x12\x34\x01\0\0\1\0\0\0\0\0\0" + dns_name("success.ambit.test") + b"\0\1\0\1"


def response() -> bytes:
    return (
        b"\x12\x34\x81\x80\0\1\0\1\0\0\0\0"
        + dns_name("success.ambit.test")
        + b"\0\1\0\1"
        + b"\xc0\x0c\0\1\0\1\0\0\0<\0\4\xc0\0\2\x0a"
    )


def raw_record() -> bytes:
    request = query()
    reply = response()
    comm = b"dns-workload"
    return struct.pack(
        "<HHIQQQQIIIIIIHHHHHHHH16s512s512s",
        1,
        1,
        DNS_RECORD_BYTES_V01,
        100,
        200,
        42,
        4026531840,
        1,
        2,
        1001,
        1001,
        39200065,
        39200065,
        len(request),
        len(reply),
        0,
        0,
        len(comm),
        0,
        0,
        0,
        comm.ljust(16, b"\0"),
        request.ljust(512, b"\0"),
        reply.ljust(512, b"\0"),
    )


def test_binary_record_projects_one_exact_resolution_event() -> None:
    decoded = decode_dns_calibration_records_v01(raw_record())
    event = project_dns_calibration_record_v01(
        decoded[0],
        "network-sensor:00000000-0000-4000-8000-000000000001",
        1,
    )

    assert event.query_name == b"success.ambit.test"
    assert event.outcome is NetworkOperationOutcome.SUCCEEDED
    assert event.answers[0].address == b"192.0.2.10"
    assert event.common.cgroup_id == 42
    assert event.common.network_namespace_inode == 4026531840
    assert event.common.pid == 1001
    assert event.source == "cgroup_skb_dns_v01"


def test_binary_record_rejects_size_tail_and_identity_corruption() -> None:
    with pytest.raises(NetworkDnsCalibrationCaptureError, match="multiple"):
        decode_dns_calibration_records_v01(raw_record()[:-1])

    changed = bytearray(raw_record())
    changed[96 + len(query())] = 1
    with pytest.raises(NetworkDnsCalibrationCaptureError, match="zero tail"):
        decode_dns_calibration_records_v01(bytes(changed))


def test_complete_dns_stream_requires_exact_loss_free_terminal_accounting() -> None:
    context = NetworkSensorContext(
        sensor_instance_id="network-dns-sensor:test",
        cluster_name="white-lion",
        node_name="node3",
        collector_pid=10,
        collector_euid=0,
        boot_id="00000000-0000-4000-8000-000000000001",
        sensor_name="ambit-network-dns-calibration",
        sensor_version="0.1",
        sensor_binary_sha256="a" * 64,
        kernel_release="5.15.0",
        btf_sha256="b" * 64,
        capture_contract="ambit.network-capture/v0.2",
        scope_type=NetworkSensorScopeType.CGROUP_V2,
        scope_match=NetworkSensorScopeMatch.EXACT,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        maximum_name_bytes=253,
        maximum_unix_address_bytes=108,
        target_cgroup_id=42,
        target_cgroup_path="/sys/fs/cgroup/ambit-test",
        started_at_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
        started_boot_ns=1,
    )
    terminal = {
        "abi_records_rejected": 0,
        "disposition": "clean",
        "events_written": 1,
        "pending_misses": 0,
        "pending_queries": 0,
        "pending_update_failures": 0,
        "queries_observed": 1,
        "responses_observed": 1,
        "ring_events_submitted": 1,
        "ring_reservation_failures": 0,
        "runtime_status": 0,
        "schema_version": "ambit.network-dns-collector-terminal/v0.1",
        "userspace_events_received": 1,
        "userspace_write_failures": 0,
    }
    payload = (json.dumps(terminal, sort_keys=True, separators=(",", ":")) + "\n").encode()
    stream = build_dns_calibration_stream_v01(context, raw_record(), payload)

    assert len(stream) == 4
    assert stream[-1].status is NetworkSensorStatus.STOPPED

    terminal["pending_misses"] = 1
    terminal["disposition"] = "detected-incomplete"
    terminal["runtime_status"] = 12
    failed = (json.dumps(terminal, sort_keys=True, separators=(",", ":")) + "\n").encode()
    failed_stream = build_dns_calibration_stream_v01(context, raw_record(), failed)
    assert failed_stream[-1].status is NetworkSensorStatus.FAILED
    assert failed_stream[-1].error_code == "dns-collector-terminal-incomplete"

    changed = bytearray(raw_record())
    changed[48:52] = b"\0\0\0\0"
    with pytest.raises(NetworkDnsCalibrationCaptureError, match="identity"):
        decode_dns_calibration_records_v01(bytes(changed))
