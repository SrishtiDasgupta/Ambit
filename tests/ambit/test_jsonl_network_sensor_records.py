from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkNameResolutionEvent,
    NetworkResolvedAddress,
    NetworkSensorScopeMatch,
    NetworkSensorStatus,
    NetworkSocketEndpoint,
    NetworkTransport,
    NetworkUnixAddressType,
)
from src.ambit.storage.jsonl_network_sensor_records import (
    NetworkSensorRecordDecodeError,
    NetworkSensorStreamValidationError,
    decode_network_sensor_record,
    encode_network_sensor_record,
    read_network_sensor_stream,
    validate_network_sensor_stream,
    write_network_sensor_stream,
)
from tests.ambit.test_network_sensor_records import (
    common,
    connect_event,
    context,
    health,
)


def resolution_event() -> NetworkNameResolutionEvent:
    return NetworkNameResolutionEvent(
        common=replace(common(), sequence=2, boot_ns=120),
        query_name=b"service.internal",
        outcome=connect_event().outcome,
        resolver_code=0,
        answers=(
            NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"10.0.0.8"),
        ),
        source="getaddrinfo",
        query_truncated=False,
        answers_truncated=False,
    )


def records():
    return (
        context(),
        health(NetworkSensorStatus.STARTED),
        connect_event(),
        resolution_event(),
        replace(
            health(),
            socket_entries_observed=1,
            socket_exits_observed=1,
            name_queries_observed=1,
            events_submitted=2,
            userspace_events_received=2,
            events_written=2,
        ),
    )


@pytest.mark.parametrize("record", records())
def test_records_round_trip_as_canonical_jsonl(record) -> None:
    payload = encode_network_sensor_record(record)
    assert payload.endswith(b"\n")
    assert decode_network_sensor_record(payload) == record
    assert encode_network_sensor_record(decode_network_sensor_record(payload)) == payload


def test_opaque_unix_and_query_bytes_are_base64() -> None:
    event = resolution_event()
    changed = replace(event, query_name=b"service-\xff")
    data = json.loads(encode_network_sensor_record(changed))
    assert data["payload"]["query_name"] == {
        "data": "c2VydmljZS3/",
        "encoding": "base64",
    }

    local = NetworkSocketEndpoint(
        family=NetworkAddressFamily.UNIX,
        transport=NetworkTransport.UNIX_STREAM,
        address=b"",
        port=None,
        unix_address_type=NetworkUnixAddressType.UNNAMED,
        truncated=False,
    )
    remote = replace(
        local,
        address=b"\x00ambit-\xff",
        unix_address_type=NetworkUnixAddressType.ABSTRACT,
    )
    socket_data = json.loads(
        encode_network_sensor_record(
            replace(connect_event(), local_endpoint=local, remote_endpoint=remote)
        )
    )
    assert socket_data["payload"]["remote_endpoint"]["address"] == {
        "data": "AGFtYml0Lf8=",
        "encoding": "base64",
    }


def test_decoder_rejects_unknown_fields_and_noncanonical_bytes() -> None:
    payload = encode_network_sensor_record(connect_event())
    data = json.loads(payload)
    data["payload"]["unknown"] = 1
    with pytest.raises(NetworkSensorRecordDecodeError, match="unexpected"):
        decode_network_sensor_record(
            (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(NetworkSensorRecordDecodeError, match="canonical"):
        decode_network_sensor_record(payload.replace(b'":', b'": ', 1))

    legacy = json.loads(payload)
    legacy["schema_version"] = "ambit.network-sensor-jsonl/v0.1"
    with pytest.raises(NetworkSensorRecordDecodeError, match="unsupported"):
        decode_network_sensor_record(
            (json.dumps(legacy, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )


def test_stream_requires_context_contiguous_events_and_terminal_health() -> None:
    value = records()
    assert validate_network_sensor_stream(value) == value
    with pytest.raises(NetworkSensorStreamValidationError, match="context"):
        validate_network_sensor_stream(value[1:])
    with pytest.raises(NetworkSensorStreamValidationError, match="sequence"):
        validate_network_sensor_stream(
            (
                value[0],
                value[1],
                replace(value[2], common=replace(common(), sequence=2)),
                value[-1],
            )
        )
    with pytest.raises(NetworkSensorStreamValidationError, match="terminal"):
        validate_network_sensor_stream(value[:-1])


def test_stream_rejects_cross_instance_and_counter_disagreement() -> None:
    value = records()
    with pytest.raises(NetworkSensorStreamValidationError, match="instance"):
        validate_network_sensor_stream(
            (
                value[0],
                value[1],
                replace(
                    value[2],
                    common=replace(common(), sensor_instance_id="network-sensor:other"),
                ),
                value[-1],
            )
        )
    with pytest.raises(NetworkSensorStreamValidationError, match="event count"):
        validate_network_sensor_stream(
            (
                *value[:-1],
                replace(
                    value[-1],
                    status=NetworkSensorStatus.FAILED,
                    events_written=1,
                    error_code="incomplete-write",
                ),
            )
        )


def test_nonterminal_health_snapshots_are_monotonic() -> None:
    value = records()
    snapshot = replace(
        health(NetworkSensorStatus.COUNTER_SNAPSHOT),
        boot_ns=115,
        socket_entries_observed=1,
        socket_exits_observed=1,
        events_submitted=1,
        userspace_events_received=1,
        events_written=1,
    )
    stream = (value[0], value[1], value[2], snapshot, value[3], value[4])
    assert validate_network_sensor_stream(stream) == stream
    with pytest.raises(NetworkSensorStreamValidationError, match="monotonic"):
        validate_network_sensor_stream(
            (
                *stream[:-1],
                replace(
                    stream[-1],
                    socket_entries_observed=0,
                    socket_exits_observed=0,
                    name_queries_observed=2,
                ),
            )
        )


def test_pending_operation_gauge_may_decrease_when_the_exit_arrives() -> None:
    pending = replace(
        health(NetworkSensorStatus.COUNTER_SNAPSHOT),
        boot_ns=105,
        socket_entries_observed=1,
        socket_exits_observed=0,
        pending_socket_operations=1,
        events_submitted=0,
        userspace_events_received=0,
        events_written=0,
    )
    stream = (
        context(),
        health(NetworkSensorStatus.STARTED),
        pending,
        connect_event(),
        health(),
    )
    assert validate_network_sensor_stream(stream) == stream


def test_exact_scope_and_declared_capacity_are_enforced() -> None:
    scoped = replace(context(), scope_match=NetworkSensorScopeMatch.EXACT)
    outside = replace(connect_event(), common=replace(common(), cgroup_id=43))
    terminal = replace(
        health(),
        socket_entries_observed=1,
        socket_exits_observed=1,
        events_submitted=1,
        userspace_events_received=1,
        events_written=1,
    )
    with pytest.raises(NetworkSensorStreamValidationError, match="wrong cgroup"):
        validate_network_sensor_stream(
            (scoped, health(NetworkSensorStatus.STARTED), outside, terminal)
        )

    limited = replace(context(), maximum_name_bytes=4)
    resolution = replace(
        resolution_event(), common=replace(resolution_event().common, sequence=1)
    )
    resolution_terminal = replace(
        health(),
        socket_entries_observed=0,
        socket_exits_observed=0,
        name_queries_observed=1,
        events_submitted=1,
        userspace_events_received=1,
        events_written=1,
    )
    with pytest.raises(NetworkSensorStreamValidationError, match="query name"):
        validate_network_sensor_stream(
            (
                limited,
                health(NetworkSensorStatus.STARTED),
                resolution,
                resolution_terminal,
            )
        )


def test_healthy_empty_and_failed_loss_streams_are_explicit() -> None:
    stopped_empty = replace(
        health(),
        socket_entries_observed=0,
        socket_exits_observed=0,
        events_submitted=0,
        userspace_events_received=0,
        events_written=0,
    )
    empty = (context(), health(NetworkSensorStatus.STARTED), stopped_empty)
    assert validate_network_sensor_stream(empty) == empty
    failed = replace(
        health(),
        status=NetworkSensorStatus.FAILED,
        socket_entries_observed=1,
        socket_exits_observed=1,
        events_submitted=0,
        ring_reservation_failures=1,
        userspace_events_received=0,
        events_written=0,
        error_code="ring-reservation-loss",
    )
    loss = (context(), health(NetworkSensorStatus.STARTED), failed)
    assert validate_network_sensor_stream(loss) == loss


def test_stream_preserves_fd_reuse_as_distinct_socket_identities() -> None:
    first = connect_event()
    second = replace(
        first,
        common=replace(first.common, sequence=2, boot_ns=120),
        socket_cookie=9002,
    )
    terminal = replace(
        health(),
        socket_entries_observed=2,
        socket_exits_observed=2,
        events_submitted=2,
        userspace_events_received=2,
        events_written=2,
    )
    stream = (context(), health(NetworkSensorStatus.STARTED), first, second, terminal)
    assert validate_network_sensor_stream(stream) == stream
    assert first.socket_fd == second.socket_fd
    assert first.socket_cookie != second.socket_cookie


def test_write_once_stream_is_private_and_rejects_symlink(tmp_path: Path) -> None:
    destination = tmp_path / "network.jsonl"
    write_network_sensor_stream(destination, records())
    assert destination.stat().st_mode & 0o777 == 0o600
    assert read_network_sensor_stream(destination) == records()
    with pytest.raises(FileExistsError):
        write_network_sensor_stream(destination, records())

    link = tmp_path / "link.jsonl"
    link.symlink_to(destination)
    with pytest.raises(NetworkSensorRecordDecodeError, match="regular"):
        read_network_sensor_stream(link)
