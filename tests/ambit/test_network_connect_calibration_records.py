from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.network_connect_calibration import (
    NetworkConnectCalibrationRecord,
    NetworkConnectCalibrationValidationError,
    decode_network_connect_calibration_record,
    encode_network_connect_calibration_record,
)


def record() -> NetworkConnectCalibrationRecord:
    return NetworkConnectCalibrationRecord(
        entry_boot_ns=10,
        exit_boot_ns=20,
        cgroup_id=30,
        result=0,
        entry_cpu=1,
        exit_cpu=2,
        pid=100,
        tgid=100,
        uid=1000,
        gid=1000,
        socket_fd=3,
        address_length=16,
        result_errno=0,
        address_family=2,
        port=43210,
        address=b"127.0.0.1",
        comm=b"net-connect",
    )


def test_binary_record_round_trips_exactly() -> None:
    value = record()
    payload = encode_network_connect_calibration_record(value)
    assert len(payload) == 120
    assert decode_network_connect_calibration_record(payload) == value


def test_record_rejects_wrong_family_result_or_timing() -> None:
    value = record()
    for changes, match in (
        ({"address_family": 10}, "IPv4"),
        ({"address": b"::1"}, "IPv4"),
        ({"result": -111, "result_errno": 111}, "successful"),
        ({"exit_boot_ns": 9}, "entry"),
    ):
        with pytest.raises(NetworkConnectCalibrationValidationError, match=match):
            replace(value, **changes)


def test_decoder_rejects_reserved_or_nonzero_address_tail() -> None:
    payload = bytearray(encode_network_connect_calibration_record(record()))
    payload[84] = 1
    with pytest.raises(NetworkConnectCalibrationValidationError, match="tail"):
        decode_network_connect_calibration_record(bytes(payload))
    payload = bytearray(encode_network_connect_calibration_record(record()))
    payload[-1] = 1
    with pytest.raises(NetworkConnectCalibrationValidationError, match="reserved"):
        decode_network_connect_calibration_record(bytes(payload))
