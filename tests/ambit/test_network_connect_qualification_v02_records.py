from __future__ import annotations

from pathlib import Path

from src.ambit.network_connect_qualification_v02 import (
    NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02,
    NetworkConnectQualificationRecordV02,
    decode_network_connect_qualification_record_v02,
    encode_network_connect_qualification_record_v02,
)


def record(**changes: object) -> NetworkConnectQualificationRecordV02:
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
        "address_family": "ipv4",
        "transport": "tcp",
        "remote_address": b"\x7f\0\0\x01",
        "remote_port": 43210,
        "comm": b"net-workload",
    }
    values.update(changes)
    return NetworkConnectQualificationRecordV02(**values)  # type: ignore[arg-type]


def test_v02_round_trips_failed_ipv4_connect_and_projects_failed_outcome() -> None:
    value = record(result_errno=111)

    payload = encode_network_connect_qualification_record_v02(value)

    assert len(payload) == NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02
    decoded = decode_network_connect_qualification_record_v02(payload)
    assert decoded == value
    event = decoded.to_network_socket_event(
        sensor_instance_id="network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        sequence=1,
    )
    assert event.operation.value == "connect"
    assert event.outcome.value == "failed"
    assert event.errno == 111


def test_v02_round_trips_ipv6_and_abstract_unix_connect_endpoints() -> None:
    ipv6 = record(
        address_family="ipv6",
        remote_address=bytes.fromhex("00000000000000000000000000000001"),
        remote_port=443,
    )
    unix = record(
        address_family="unix-abstract",
        transport="unix-stream",
        remote_address=b"\0ambit-test",
        remote_port=None,
    )

    ipv6_event = decode_network_connect_qualification_record_v02(
        encode_network_connect_qualification_record_v02(ipv6)
    ).to_network_socket_event(
        sensor_instance_id="network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        sequence=1,
    )
    unix_event = decode_network_connect_qualification_record_v02(
        encode_network_connect_qualification_record_v02(unix)
    ).to_network_socket_event(
        sensor_instance_id="network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        sequence=2,
    )

    assert ipv6_event.remote_endpoint is not None
    assert ipv6_event.remote_endpoint.address == b"::1"
    assert unix_event.remote_endpoint is not None
    assert unix_event.remote_endpoint.unix_address_type.value == "abstract"
    assert unix_event.remote_endpoint.address == b"\0ambit-test"


def test_v02_c_header_freezes_the_same_fixed_record_size() -> None:
    header = (
        Path(__file__).resolve().parents[2]
        / "src/ambit/sensors/network/connect_qualification_abi_v02.h"
    ).read_text(encoding="utf-8")

    assert "AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02 224U" in header
    assert "remote_address_length" in header
    assert "endpoint_kind" in header
    assert "result_errno" in header
    assert "_Static_assert" in header
