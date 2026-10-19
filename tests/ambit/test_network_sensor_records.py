from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkEventCommon,
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorRecordValidationError,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
    NetworkSensorStatus,
    NetworkSocketEndpoint,
    NetworkSocketEvent,
    NetworkTransport,
    NetworkUnixAddressType,
)


NOW = datetime(2026, 10, 12, tzinfo=timezone.utc)
SHA = "a" * 64


def context() -> NetworkSensorContext:
    return NetworkSensorContext(
        sensor_instance_id="network-sensor:00000000-0000-4000-8000-000000000001",
        cluster_name="white-lion",
        node_name="white-lion-node1",
        collector_pid=123,
        collector_euid=0,
        boot_id="00000000-0000-4000-8000-000000000002",
        sensor_name="ambit-network-sensor",
        sensor_version="0.1",
        sensor_binary_sha256=SHA,
        kernel_release="5.15.0-194-generic",
        btf_sha256=SHA,
        capture_contract="ambit.network-capture/v0.2",
        scope_type=NetworkSensorScopeType.CGROUP_V2,
        scope_match=NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
        maximum_name_bytes=253,
        maximum_unix_address_bytes=108,
        target_cgroup_id=42,
        target_cgroup_path="/system.slice/slurmstepd.scope/job_1",
        started_at_utc=NOW,
        started_boot_ns=100,
    )


def common(sequence: int = 1) -> NetworkEventCommon:
    return NetworkEventCommon(
        sensor_instance_id=context().sensor_instance_id,
        sequence=sequence,
        boot_ns=110,
        cpu=0,
        cgroup_id=42,
        network_namespace_inode=4026532000,
        pid=1001,
        tgid=1001,
        uid=39200065,
        gid=39200065,
        comm=b"worker",
    )


def ipv4(address: bytes, port: int) -> NetworkSocketEndpoint:
    return NetworkSocketEndpoint(
        family=NetworkAddressFamily.IPV4,
        transport=NetworkTransport.TCP,
        address=address,
        port=port,
        unix_address_type=None,
        truncated=False,
    )


def connect_event() -> NetworkSocketEvent:
    return NetworkSocketEvent(
        common=common(),
        socket_fd=3,
        socket_cookie=9001,
        operation=NetworkOperation.CONNECT,
        outcome=NetworkOperationOutcome.SUCCEEDED,
        errno=0,
        local_endpoint=ipv4(b"10.0.0.2", 40000),
        remote_endpoint=ipv4(b"10.0.0.8", 443),
        bytes_transferred=None,
        source="security_socket_connect",
    )


def health(
    status: NetworkSensorStatus = NetworkSensorStatus.STOPPED,
) -> NetworkSensorHealth:
    count = 0 if status is NetworkSensorStatus.STARTED else 1
    return NetworkSensorHealth(
        sensor_instance_id=context().sensor_instance_id,
        status=status,
        boot_ns=100 if status is NetworkSensorStatus.STARTED else 200,
        socket_entries_observed=count,
        socket_exits_observed=count,
        pending_socket_operations=0,
        name_queries_observed=0,
        events_submitted=count,
        ring_reservation_failures=0,
        userspace_events_received=count,
        abi_records_rejected=0,
        events_written=count,
        userspace_write_failures=0,
        error_code=None,
    )


def test_context_freezes_scope_transport_and_capture_limits() -> None:
    value = context()
    assert value.capture_contract == "ambit.network-capture/v0.2"
    assert value.maximum_name_bytes == 253
    with pytest.raises(NetworkSensorRecordValidationError, match="unsupported schema"):
        replace(value, schema_version="ambit.network-sensor/v0.1")
    with pytest.raises(NetworkSensorRecordValidationError, match="unsupported"):
        replace(value, capture_contract="ambit.network-capture/v0.1")
    with pytest.raises(NetworkSensorRecordValidationError, match="power of two"):
        replace(value, ring_buffer_capacity_bytes=100_000)
    with pytest.raises(NetworkSensorRecordValidationError, match="canonical"):
        replace(value, target_cgroup_path="/job/../outside")


def test_ip_endpoints_require_canonical_address_and_port() -> None:
    endpoint = ipv4(b"10.0.0.8", 443)
    assert endpoint.port == 443
    with pytest.raises(NetworkSensorRecordValidationError, match="canonical"):
        replace(endpoint, address=b"010.000.000.008")
    with pytest.raises(NetworkSensorRecordValidationError, match="port"):
        replace(endpoint, port=None)


def test_unix_endpoint_preserves_opaque_abstract_name() -> None:
    endpoint = NetworkSocketEndpoint(
        family=NetworkAddressFamily.UNIX,
        transport=NetworkTransport.UNIX_STREAM,
        address=b"\x00ambit-control",
        port=None,
        unix_address_type=NetworkUnixAddressType.ABSTRACT,
        truncated=False,
    )
    assert endpoint.address == b"\x00ambit-control"
    with pytest.raises(NetworkSensorRecordValidationError, match="abstract"):
        replace(endpoint, address=b"ambit-control")


def test_netlink_endpoint_preserves_protocol_port_id_and_group_mask() -> None:
    endpoint = NetworkSocketEndpoint(
        family=NetworkAddressFamily.NETLINK,
        transport=NetworkTransport.NETLINK_RAW,
        # NETLINK_ROUTE, port ID 42, groups mask 4; all values are big-endian.
        address=b"\x00\x00\x00\x00\x00*\x00\x00\x00\x04",
        port=None,
        unix_address_type=None,
        truncated=False,
    )

    assert endpoint.address[2:6] == (42).to_bytes(4, "big")
    with pytest.raises(NetworkSensorRecordValidationError, match="10 bytes"):
        replace(endpoint, address=endpoint.address[:-1])
    with pytest.raises(NetworkSensorRecordValidationError, match="Netlink transport"):
        replace(endpoint, transport=NetworkTransport.TCP)


def test_connect_keeps_attempt_outcome_separate_from_endpoint() -> None:
    event = connect_event()
    assert event.operation is NetworkOperation.CONNECT
    assert event.remote_endpoint is not None
    assert event.remote_endpoint.port == 443
    assert event.socket_fd == 3
    assert event.socket_cookie == 9001

    with pytest.raises(NetworkSensorRecordValidationError, match="remote endpoint"):
        replace(event, remote_endpoint=None)
    with pytest.raises(NetworkSensorRecordValidationError, match="errno"):
        replace(event, outcome=NetworkOperationOutcome.FAILED)


def test_send_and_receive_require_success_byte_count_only() -> None:
    event = replace(
        connect_event(),
        operation=NetworkOperation.SEND,
        bytes_transferred=12,
    )
    assert event.bytes_transferred == 12
    with pytest.raises(NetworkSensorRecordValidationError, match="bytes_transferred"):
        replace(event, bytes_transferred=None)
    failed = replace(
        event,
        outcome=NetworkOperationOutcome.FAILED,
        errno=32,
        bytes_transferred=None,
    )
    assert failed.errno == 32


def test_receive_preserves_absent_peer_without_weakening_other_operations() -> None:
    receive = replace(
        connect_event(),
        operation=NetworkOperation.RECEIVE,
        remote_endpoint=None,
        bytes_transferred=12,
    )
    assert receive.remote_endpoint is None

    with pytest.raises(NetworkSensorRecordValidationError, match="remote endpoint"):
        replace(
            connect_event(),
            operation=NetworkOperation.SEND,
            remote_endpoint=None,
            bytes_transferred=12,
        )


def test_dns_resolution_is_not_a_connection_or_service_claim() -> None:
    event = NetworkNameResolutionEvent(
        common=common(),
        query_name=b"service.internal",
        outcome=NetworkOperationOutcome.SUCCEEDED,
        resolver_code=0,
        answers=(
            NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"10.0.0.8"),
        ),
        source="getaddrinfo",
        query_truncated=False,
        answers_truncated=False,
    )
    assert event.answers[0].address == b"10.0.0.8"
    assert not hasattr(event, "service_name")
    with pytest.raises(NetworkSensorRecordValidationError, match="resolver_code"):
        replace(event, resolver_code=1)


def test_failed_dns_lookup_has_code_and_no_invented_answer() -> None:
    event = NetworkNameResolutionEvent(
        common=common(),
        query_name=b"missing.invalid",
        outcome=NetworkOperationOutcome.FAILED,
        resolver_code=-2,
        answers=(),
        source="getaddrinfo",
        query_truncated=False,
        answers_truncated=False,
    )
    assert event.answers == ()
    with pytest.raises(NetworkSensorRecordValidationError, match="answers"):
        replace(
            event,
            answers=(NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"10.0.0.9"),),
        )


def test_clean_terminal_health_requires_loss_free_pipeline() -> None:
    with pytest.raises(NetworkSensorRecordValidationError, match="submitted"):
        replace(health(), events_submitted=0)
    with pytest.raises(NetworkSensorRecordValidationError, match="loss-free"):
        replace(
            health(),
            events_submitted=0,
            ring_reservation_failures=1,
            userspace_events_received=0,
            events_written=0,
        )


def test_started_health_is_explicit_zero_not_missing() -> None:
    value = health(NetworkSensorStatus.STARTED)
    assert value.socket_entries_observed == 0
    assert value.events_written == 0


def test_event_identity_includes_network_namespace_fd_and_socket_cookie() -> None:
    event = connect_event()
    assert event.common.network_namespace_inode == 4026532000
    with pytest.raises(NetworkSensorRecordValidationError, match="namespace"):
        replace(event, common=replace(event.common, network_namespace_inode=0))
    with pytest.raises(NetworkSensorRecordValidationError, match="socket_fd"):
        replace(event, socket_fd=-1)
    with pytest.raises(NetworkSensorRecordValidationError, match="socket_cookie"):
        replace(event, socket_cookie=0)


def test_failed_health_can_prove_an_interrupted_inflight_socket_operation() -> None:
    interrupted = replace(
        health(),
        status=NetworkSensorStatus.FAILED,
        socket_entries_observed=2,
        socket_exits_observed=1,
        pending_socket_operations=1,
        error_code="interrupted-inflight",
    )
    assert interrupted.pending_socket_operations == 1
    with pytest.raises(NetworkSensorRecordValidationError, match="entry/exit"):
        replace(interrupted, pending_socket_operations=0)
