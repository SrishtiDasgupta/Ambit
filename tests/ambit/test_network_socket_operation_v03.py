from __future__ import annotations

import ctypes
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.network_socket_operation_v03 import (
    NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03,
    NetworkSocketOperationRecordV03,
    NetworkSocketOperationV03ValidationError,
    decode_network_socket_operation_record_v03,
    encode_network_socket_operation_record_v03,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperation,
    NetworkSocketEndpoint,
    NetworkTransport,
    NetworkUnixAddressType,
)


def ipv4(port: int) -> NetworkSocketEndpoint:
    return NetworkSocketEndpoint(
        NetworkAddressFamily.IPV4,
        NetworkTransport.TCP,
        b"127.0.0.1",
        port,
        None,
        False,
    )


def record(**changes: object) -> NetworkSocketOperationRecordV03:
    values: dict[str, object] = {
        "entry_boot_ns": 10,
        "exit_boot_ns": 20,
        "cgroup_id": 30,
        "network_namespace_inode": 40,
        "entry_cpu": 1,
        "exit_cpu": 2,
        "pid": 100,
        "tgid": 100,
        "uid": 1000,
        "gid": 1000,
        "socket_fd": 3,
        "result_errno": 0,
        "socket_cookie": 50,
        "operation": NetworkOperation.CONNECT,
        "transport": NetworkTransport.TCP,
        "local_endpoint": None,
        "remote_endpoint": ipv4(43210),
        "bytes_transferred": None,
        "comm": b"net-workload",
    }
    values.update(changes)
    return NetworkSocketOperationRecordV03(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("value", "operation"),
    (
        (record(operation=NetworkOperation.BIND, local_endpoint=ipv4(41000), remote_endpoint=None), "bind"),
        (record(operation=NetworkOperation.LISTEN, local_endpoint=ipv4(41000), remote_endpoint=None), "listen"),
        (record(operation=NetworkOperation.ACCEPT, local_endpoint=ipv4(41000), remote_endpoint=ipv4(41001)), "accept"),
        (record(operation=NetworkOperation.SHUTDOWN), "shutdown"),
    ),
)
def test_v03_round_trips_server_lifecycle_operations(
    value: NetworkSocketOperationRecordV03,
    operation: str,
) -> None:
    payload = encode_network_socket_operation_record_v03(value)

    assert len(payload) == NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03
    assert decode_network_socket_operation_record_v03(payload) == value
    event = value.to_network_socket_event(
        sensor_instance_id="network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        sequence=1,
    )
    assert event.operation.value == operation
    assert event.outcome.value == "succeeded"


@pytest.mark.parametrize(
    "operation",
    (NetworkOperation.BIND, NetworkOperation.LISTEN),
)
def test_v03_preserves_ephemeral_ip_bind_and_listen_ports(
    operation: NetworkOperation,
) -> None:
    value = record(
        operation=operation,
        local_endpoint=ipv4(0),
        remote_endpoint=None,
    )

    assert decode_network_socket_operation_record_v03(
        encode_network_socket_operation_record_v03(value)
    ) == value


def test_v03_round_trips_transfer_bytes_and_permission_denial() -> None:
    udp_local = replace(ipv4(41000), transport=NetworkTransport.UDP)
    udp_remote = replace(ipv4(41001), transport=NetworkTransport.UDP)
    sent = record(
        operation=NetworkOperation.SEND,
        transport=NetworkTransport.UDP,
        local_endpoint=udp_local,
        remote_endpoint=udp_remote,
        bytes_transferred=17,
    )
    denied = record(result_errno=1)

    assert decode_network_socket_operation_record_v03(
        encode_network_socket_operation_record_v03(sent)
    ) == sent
    event = decode_network_socket_operation_record_v03(
        encode_network_socket_operation_record_v03(denied)
    ).to_network_socket_event(
        sensor_instance_id="network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        sequence=2,
    )
    assert event.outcome.value == "denied"
    assert event.errno == 1


def test_v03_receive_may_preserve_an_explicitly_absent_peer() -> None:
    received = record(
        operation=NetworkOperation.RECEIVE,
        remote_endpoint=None,
        bytes_transferred=17,
    )

    decoded = decode_network_socket_operation_record_v03(
        encode_network_socket_operation_record_v03(received)
    )

    assert decoded == received
    assert decoded.remote_endpoint is None


@pytest.mark.parametrize("operation", (NetworkOperation.SEND, NetworkOperation.RECEIVE))
def test_unix_seqpacket_transfers_keep_transport_and_message_result(operation):
    from src.ambit.network_socket_record_decoder import decode_network_socket_record, encode_network_socket_path_record

    transport = NetworkTransport("unix-seqpacket")
    peer = NetworkSocketEndpoint(NetworkAddressFamily.UNIX, transport, b"", None, NetworkUnixAddressType.UNNAMED, False)
    for count, error in [(1, 0), (0, 0), (None, 11)]:
        value = record(operation=operation, transport=transport, remote_endpoint=peer,
                       bytes_transferred=count, result_errno=error)
        for wire in (encode_network_socket_operation_record_v03(value), encode_network_socket_path_record(value)):
            decoded = decode_network_socket_record(wire)
            assert decoded == value
            event = decoded.to_network_socket_event(
                sensor_instance_id="network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", sequence=1)
            assert event.remote_endpoint.transport is transport and event.bytes_transferred == count and event.errno == error
    with pytest.raises(ValueError):
        replace(ipv4(41000), transport=transport)
    with pytest.raises(ValueError):
        record(operation=NetworkOperation.RECEIVE, transport=transport, remote_endpoint=None, bytes_transferred=1)


@pytest.mark.parametrize(
    "operation",
    (
        NetworkOperation.CONNECT,
        NetworkOperation.ACCEPT,
        NetworkOperation.SEND,
        NetworkOperation.SHUTDOWN,
    ),
)
def test_v03_non_receive_peer_operations_still_require_remote_endpoint(
    operation: NetworkOperation,
) -> None:
    with pytest.raises(
        NetworkSocketOperationV03ValidationError,
        match="remote endpoint",
    ):
        record(operation=operation, remote_endpoint=None)


def test_v03_preserves_all_unix_endpoint_forms() -> None:
    forms = (
        NetworkSocketEndpoint(NetworkAddressFamily.UNIX, NetworkTransport.UNIX_DATAGRAM, b"/tmp/a", None, NetworkUnixAddressType.PATHNAME, False),
        NetworkSocketEndpoint(NetworkAddressFamily.UNIX, NetworkTransport.UNIX_DATAGRAM, b"\0ambit", None, NetworkUnixAddressType.ABSTRACT, False),
        NetworkSocketEndpoint(NetworkAddressFamily.UNIX, NetworkTransport.UNIX_DATAGRAM, b"", None, NetworkUnixAddressType.UNNAMED, False),
    )
    for index, endpoint in enumerate(forms, 1):
        value = record(
            operation=NetworkOperation.RECEIVE,
            transport=NetworkTransport.UNIX_DATAGRAM,
            local_endpoint=forms[0],
            remote_endpoint=endpoint,
            bytes_transferred=index,
        )
        assert decode_network_socket_operation_record_v03(
            encode_network_socket_operation_record_v03(value)
        ) == value


@pytest.mark.parametrize(
    "transport",
    (NetworkTransport.NETLINK_RAW, NetworkTransport.NETLINK_DATAGRAM),
)
def test_v03_round_trips_canonical_netlink_endpoint(
    transport: NetworkTransport,
) -> None:
    # NETLINK_ROUTE, port ID 42, multicast groups mask 4, all big-endian.
    endpoint = NetworkSocketEndpoint(
        NetworkAddressFamily.NETLINK,
        transport,
        b"\x00\x00\x00\x00\x00*\x00\x00\x00\x04",
        None,
        None,
        False,
    )
    value = record(
        operation=NetworkOperation.SEND,
        transport=transport,
        local_endpoint=None,
        remote_endpoint=endpoint,
        bytes_transferred=1,
    )

    payload = encode_network_socket_operation_record_v03(value)

    assert decode_network_socket_operation_record_v03(payload) == value


def test_v03_rejects_noncanonical_padding_and_invalid_operation_shape() -> None:
    payload = bytearray(encode_network_socket_operation_record_v03(record()))
    payload[-1] = 1
    with pytest.raises(
        NetworkSocketOperationV03ValidationError,
        match="encoding",
    ):
        decode_network_socket_operation_record_v03(bytes(payload))

    with pytest.raises(
        NetworkSocketOperationV03ValidationError,
        match="bind/listen",
    ):
        record(operation=NetworkOperation.BIND)


def test_v03_c_header_freezes_the_same_fixed_record_size() -> None:
    header = (
        Path(__file__).resolve().parents[2]
        / "src/ambit/sensors/network/network_socket_operation_abi_v03.h"
    ).read_text(encoding="utf-8")

    assert "AMBIT_NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03 352U" in header
    assert "local_address[AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03]" in header
    assert "remote_address[AMBIT_NETWORK_SOCKET_ADDRESS_BYTES_V03]" in header
    assert "bytes_transferred" in header
    assert "_Static_assert" in header


def test_v03_native_c_layout_has_no_implicit_padding() -> None:
    class NativeRecord(ctypes.Structure):
        _fields_ = [
            ("abi_version", ctypes.c_uint16),
            ("record_type", ctypes.c_uint16),
            ("record_size", ctypes.c_uint32),
            ("entry_boot_ns", ctypes.c_uint64),
            ("exit_boot_ns", ctypes.c_uint64),
            ("cgroup_id", ctypes.c_uint64),
            ("network_namespace_inode", ctypes.c_uint64),
            ("entry_cpu", ctypes.c_uint32),
            ("exit_cpu", ctypes.c_uint32),
            ("pid", ctypes.c_uint32),
            ("tgid", ctypes.c_uint32),
            ("uid", ctypes.c_uint32),
            ("gid", ctypes.c_uint32),
            ("socket_fd", ctypes.c_int32),
            ("result_errno", ctypes.c_uint32),
            ("socket_cookie", ctypes.c_uint64),
            ("bytes_transferred", ctypes.c_uint64),
            ("operation", ctypes.c_uint16),
            ("transport_protocol", ctypes.c_uint16),
            ("local_address_family", ctypes.c_uint16),
            ("local_endpoint_kind", ctypes.c_uint16),
            ("local_port", ctypes.c_uint16),
            ("local_address_length", ctypes.c_uint16),
            ("remote_address_family", ctypes.c_uint16),
            ("remote_endpoint_kind", ctypes.c_uint16),
            ("remote_port", ctypes.c_uint16),
            ("remote_address_length", ctypes.c_uint16),
            ("has_bytes_transferred", ctypes.c_uint16),
            ("comm_length", ctypes.c_uint16),
            ("local_address", ctypes.c_uint8 * 108),
            ("remote_address", ctypes.c_uint8 * 108),
            ("comm", ctypes.c_uint8 * 16),
            ("reserved", ctypes.c_uint8 * 8),
        ]

    assert ctypes.sizeof(NativeRecord) == NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03
    assert NativeRecord.bytes_transferred.offset == 80
    assert NativeRecord.operation.offset == 88
