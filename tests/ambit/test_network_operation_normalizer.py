from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.network_operation_normalizer import (
    NetworkOperationNormalizationError,
    normalize_network_operations,
)
from src.ambit.schemas.network_operation_records import (
    CanonicalNetworkOperation,
    NetworkNameResolutionOperationRecord,
    NetworkSocketOperationRecord,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkEventCommon,
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
    NetworkSensorStatus,
    NetworkSocketEndpoint,
    NetworkSocketEvent,
    NetworkTransport,
)


def _context() -> NetworkSensorContext:
    return NetworkSensorContext(
        "network-sensor:test", "white-lion", "white-lion-node3", 10, 0,
        "00000000-0000-4000-8000-000000000001", "ambit-network-production",
        "0.1", "a" * 64, "5.15.0", "b" * 64,
        "ambit.network-capture/v0.2", NetworkSensorScopeType.CGROUP_V2,
        NetworkSensorScopeMatch.EXACT, 262_144, 1_000, 253, 108, 42,
        "/sys/fs/cgroup/ambit-test", datetime(2026, 1, 1, tzinfo=timezone.utc), 1,
    )


def _common(sequence: int) -> NetworkEventCommon:
    return NetworkEventCommon(
        "network-sensor:test", sequence, 100 + sequence, 2, 42, 4026531840,
        1001, 1001, 39200065, 39200065, b"worker",
    )


def _endpoint(address: bytes, port: int) -> NetworkSocketEndpoint:
    return NetworkSocketEndpoint(
        NetworkAddressFamily.IPV4, NetworkTransport.TCP, address, port, None, False
    )


def _health(events: int, names: int = 0) -> NetworkSensorHealth:
    sockets = events - names
    return NetworkSensorHealth(
        "network-sensor:test", NetworkSensorStatus.STOPPED, 200,
        sockets, sockets, 0, names, events, 0, events, 0, events, 0, None,
    )


def _started() -> NetworkSensorHealth:
    return NetworkSensorHealth(
        "network-sensor:test", NetworkSensorStatus.STARTED, 2,
        0, 0, 0, 0, 0, 0, 0, 0, 0, 0, None,
    )


def test_normalizer_preserves_socket_attempt_identity_and_endpoints() -> None:
    event = NetworkSocketEvent(
        _common(1), 7, 99, NetworkOperation.CONNECT,
        NetworkOperationOutcome.SUCCEEDED, 0,
        _endpoint(b"127.0.0.1", 40000), _endpoint(b"192.0.2.10", 443),
        None, "security_socket_connect+sys_exit_connect",
    )

    records = normalize_network_operations(
        run_id="run-001", artifact_id="network-jsonl",
        records=(_context(), _started(), event, _health(1)),
    )

    assert len(records) == 1
    result = records[0]
    assert isinstance(result, NetworkSocketOperationRecord)
    assert result.operation is CanonicalNetworkOperation.CONNECT
    assert result.socket_fd == 7
    assert result.socket_cookie == 99
    assert result.socket_identity.startswith("linux-socket-sha256:")
    assert result.local_endpoint is not None
    assert result.remote_endpoint is not None
    assert result.remote_endpoint.endpoint.address == b"192.0.2.10"
    assert result.envelope.raw_evidence_references[0].record_locator == "event-sequence:1"
    assert result.initiator.process_join_key.endswith(":1001")


def test_normalizer_preserves_receive_with_explicitly_absent_peer() -> None:
    event = NetworkSocketEvent(
        _common(1), 7, 99, NetworkOperation.RECEIVE,
        NetworkOperationOutcome.SUCCEEDED, 0,
        None, None, 12, "security_socket_recvmsg+sys_exit_recvfrom",
    )

    records = normalize_network_operations(
        run_id="run-001", artifact_id="network-jsonl",
        records=(_context(), _started(), event, _health(1)),
    )

    result = records[0]
    assert isinstance(result, NetworkSocketOperationRecord)
    assert result.operation is CanonicalNetworkOperation.RECEIVE
    alternate, = normalize_network_operations(
        run_id="run-001", artifact_id="network-jsonl",
        records=(_context(), _started(), replace(event, socket_fd=8), _health(1)),
    )
    assert alternate.socket_identity == result.socket_identity
    assert alternate.envelope.record_id != result.envelope.record_id
    assert result.remote_endpoint is None


def test_normalizer_preserves_dns_outcome_answers_and_truncation() -> None:
    event = NetworkNameResolutionEvent(
        _common(1), b"service.ambit.test", NetworkOperationOutcome.SUCCEEDED, 0,
        (NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"192.0.2.10"),),
        "cgroup_skb_dns_v01", False, True,
    )

    records = normalize_network_operations(
        run_id="run-001", artifact_id="network-jsonl",
        records=(_context(), _started(), event, _health(1, names=1)),
    )

    assert len(records) == 1
    result = records[0]
    assert isinstance(result, NetworkNameResolutionOperationRecord)
    assert result.operation is CanonicalNetworkOperation.RESOLVE
    assert result.query.name == b"service.ambit.test"
    assert result.answers[0].address.address == b"192.0.2.10"
    assert result.answers_truncated is True


def test_normalizer_accepts_mixed_clean_stream_and_rejects_failed_health() -> None:
    socket_event = NetworkSocketEvent(
        _common(1), 7, 99, NetworkOperation.CONNECT,
        NetworkOperationOutcome.FAILED, 111, None,
        _endpoint(b"192.0.2.10", 443), None, "sys_connect",
    )
    dns_event = NetworkNameResolutionEvent(
        _common(2), b"missing.ambit.test", NetworkOperationOutcome.FAILED, 3, (),
        "cgroup_skb_dns_v01", False, False,
    )
    stream = (_context(), _started(), socket_event, dns_event, _health(2, names=1))

    records = normalize_network_operations(
        run_id="run-001", artifact_id="network-jsonl", records=stream
    )
    assert tuple(item.envelope.source_sequence for item in records) == (1, 2)

    failed = replace(stream[-1], status=NetworkSensorStatus.FAILED, error_code="loss")
    with pytest.raises(NetworkOperationNormalizationError, match="clean stopped"):
        normalize_network_operations(
            run_id="run-001", artifact_id="network-jsonl",
            records=stream[:-1] + (failed,),
        )


def test_normalizer_record_ids_change_with_evidence_location() -> None:
    event = NetworkSocketEvent(
        _common(1), 7, 99, NetworkOperation.CONNECT,
        NetworkOperationOutcome.SUCCEEDED, 0, None,
        _endpoint(b"192.0.2.10", 443), None, "sys_connect",
    )
    stream = (_context(), _started(), event, _health(1))

    first = normalize_network_operations(
        run_id="run-001", artifact_id="network-a", records=stream
    )[0]
    second = normalize_network_operations(
        run_id="run-001", artifact_id="network-b", records=stream
    )[0]

    assert first.envelope.record_id != second.envelope.record_id
