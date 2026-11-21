from __future__ import annotations

import json
from dataclasses import replace

import pytest

from src.ambit.network_connect_qualification import (
    encode_network_connect_qualification_record,
)
from src.ambit.network_connect_qualification_capture import (
    NetworkConnectQualificationCaptureError,
    build_network_connect_qualification_stream,
    build_network_connect_qualification_v02_stream_from_files,
    build_network_connect_qualification_v02_stream,
    build_network_socket_operation_v03_stream,
)
from src.ambit.network_connect_qualification_v02 import (
    encode_network_connect_qualification_record_v02,
)
from tests.ambit.test_network_connect_qualification_v02_records import record as v02_record
from src.ambit.network_socket_operation_v03 import (
    encode_network_socket_operation_record_v03,
)
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkSensorStatus
from src.ambit.storage.jsonl_network_sensor_records import (
    decode_network_sensor_stream, encode_network_sensor_record,
)
from tests.ambit.test_network_connect_qualification_records import record
from tests.ambit.test_network_sensor_records import context
from tests.ambit.test_network_socket_operation_v03 import ipv4, record as v03_record


def terminal(**changes: object) -> bytes:
    value: dict[str, object] = {
        "abi_records_rejected": 0,
        "disposition": "clean",
        "events_written": 1,
        "kernel_operations_observed": 1,
        "pending_misses": 0,
        "pending_update_failures": 0,
        "ring_events_submitted": 1,
        "ring_reservation_failures": 0,
        "runtime_status": 0,
        "schema_version": "ambit.network-connect-qualification-terminal/v0.1",
        "syscall_entries_observed": 1,
        "syscall_exits_observed": 1,
        "userspace_events_received": 1,
        "userspace_write_failures": 0,
    }
    value.update(changes)
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def test_finalizer_builds_a_clean_canonical_stream_from_fixed_raw_abi() -> None:
    source_context = replace(context(), target_cgroup_id=30, started_boot_ns=1)

    stream = build_network_connect_qualification_stream(
        source_context,
        encode_network_connect_qualification_record(record()),
        terminal(),
    )

    assert len(stream) == 4
    assert stream[-1].status is NetworkSensorStatus.STOPPED
    assert stream[2].common.cgroup_id == 30
    assert stream[2].local_endpoint is None


def test_finalizer_represents_a_complete_but_lossy_observation_as_failed() -> None:
    stream = build_network_connect_qualification_stream(
        replace(context(), target_cgroup_id=30, started_boot_ns=1),
        encode_network_connect_qualification_record(record()),
        terminal(pending_misses=1, disposition="detected-incomplete"),
    )

    assert stream[-1].status is NetworkSensorStatus.FAILED
    assert stream[-1].error_code == "collector-terminal-incomplete"


def test_finalizer_preserves_retained_events_with_accounted_unmatched_exits() -> None:
    ctx = replace(context(), target_cgroup_id=42, started_boot_ns=1)
    payload = encode_network_socket_operation_record_v03(v03_record())
    loss = dict(disposition="detected-incomplete", pending_misses=2,
                syscall_entries_observed=3, syscall_exits_observed=3, kernel_operations_observed=3)
    records = build_network_socket_operation_v03_stream(ctx, payload, terminal(**loss))
    assert len(records) == 4
    health = records[-1]
    assert health.status is NetworkSensorStatus.FAILED
    assert health.socket_exits_observed == 3
    assert health.events_written == 1
    assert health.ring_reservation_failures == 0
    assert health.unmatched_socket_exits == 2
    assert decode_network_sensor_stream(b"".join(map(encode_network_sensor_record, records))) == records
    loss['pending_misses'] = 1
    with pytest.raises(ValueError, match='accounting'):
        build_network_socket_operation_v03_stream(ctx, payload, terminal(**loss))


def test_v02_finalizer_preserves_a_refused_connect_as_a_failed_event() -> None:
    stream = build_network_connect_qualification_v02_stream(
        replace(context(), target_cgroup_id=30, started_boot_ns=1),
        encode_network_connect_qualification_record_v02(v02_record(result_errno=111)),
        terminal(),
    )

    assert stream[2].outcome.value == "failed"
    assert stream[2].errno == 111
    assert stream[-1].status is NetworkSensorStatus.STOPPED


def test_v02_file_finalizer_uses_the_v02_abi(tmp_path) -> None:
    raw = tmp_path / "network.raw"
    terminal_path = tmp_path / "collector-terminal.json"
    raw.write_bytes(
        encode_network_connect_qualification_record_v02(
            v02_record(address_family="ipv6", remote_address=b"\0" * 15 + b"\1")
        )
    )
    terminal_path.write_bytes(terminal())

    stream = build_network_connect_qualification_v02_stream_from_files(
        replace(context(), target_cgroup_id=30, started_boot_ns=1),
        raw,
        terminal_path,
    )

    assert stream[2].remote_endpoint is not None
    assert stream[2].remote_endpoint.family.value == "ipv6"


def test_v03_finalizer_preserves_server_operation_and_terminal_accounting() -> None:
    value = v03_record(
        operation=NetworkOperation.BIND,
        local_endpoint=ipv4(41000),
        remote_endpoint=None,
    )

    stream = build_network_socket_operation_v03_stream(
        replace(context(), target_cgroup_id=30, started_boot_ns=1),
        encode_network_socket_operation_record_v03(value),
        terminal(),
    )

    assert stream[2].operation is NetworkOperation.BIND
    assert stream[2].local_endpoint == ipv4(41000)
    assert stream[-1].status is NetworkSensorStatus.STOPPED


@pytest.mark.parametrize(
    "payload, terminal_payload, match",
    (
        (b"x", terminal(), "partial"),
        (encode_network_connect_qualification_record(record()), b"{}\n", "field set"),
    ),
)
def test_finalizer_fails_closed_on_partial_or_malformed_evidence(
    payload: bytes, terminal_payload: bytes, match: str
) -> None:
    with pytest.raises(NetworkConnectQualificationCaptureError, match=match):
        build_network_connect_qualification_stream(
            replace(context(), target_cgroup_id=30, started_boot_ns=1),
            payload,
            terminal_payload,
        )
