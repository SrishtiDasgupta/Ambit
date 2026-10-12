from __future__ import annotations

import pytest

from src.ambit.network_connect_qualification import (
    NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01,
    NetworkConnectQualificationRecord,
    NetworkConnectQualificationValidationError,
    decode_network_connect_qualification_record,
    encode_network_connect_qualification_record,
)


def record() -> NetworkConnectQualificationRecord:
    return NetworkConnectQualificationRecord(
        entry_boot_ns=10,
        exit_boot_ns=20,
        cgroup_id=30,
        network_namespace_inode=40,
        entry_cpu=1,
        exit_cpu=2,
        pid=100,
        tgid=100,
        uid=1000,
        gid=1000,
        socket_fd=3,
        result_errno=0,
        socket_cookie=50,
        local_port=49152,
        remote_port=43210,
        local_address=b"\x7f\0\0\x01",
        remote_address=b"\x7f\0\0\x01",
        comm=b"net-workload",
    )


def test_binary_record_round_trips_and_projects_one_canonical_event() -> None:
    payload = encode_network_connect_qualification_record(record())

    assert len(payload) == NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01
    decoded = decode_network_connect_qualification_record(payload)
    assert decoded == record()
    event = decoded.to_network_socket_event(
        sensor_instance_id="network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        sequence=1,
    )
    assert event.operation.value == "connect"
    assert event.outcome.value == "succeeded"
    assert event.common.network_namespace_inode == 40
    assert event.local_endpoint is not None
    assert event.local_endpoint.port == 49152
    assert event.remote_endpoint is not None
    assert event.remote_endpoint.port == 43210


@pytest.mark.parametrize(
    ("changed", "match"),
    (
        (lambda payload: payload[:-1], "size"),
        (lambda payload: b"\0\0" + payload[2:], "header"),
        (lambda payload: payload[:112] + b"\x01" + payload[113:], "tail"),
        (
            lambda payload: payload[:136] + b"\x01\0\0\0" + payload[140:],
            "reserved",
        ),
    ),
)
def test_binary_record_fails_closed(changed, match: str) -> None:
    with pytest.raises(NetworkConnectQualificationValidationError, match=match):
        decode_network_connect_qualification_record(
            changed(encode_network_connect_qualification_record(record()))
        )
