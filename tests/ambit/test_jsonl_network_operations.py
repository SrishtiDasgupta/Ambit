from __future__ import annotations

import json

import pytest

from src.ambit.network_operation_normalizer import normalize_network_operations
from src.ambit.storage.jsonl_network_operations import (
    NetworkOperationDecodeError,
    decode_network_operation_record,
    decode_network_operation_stream,
    encode_network_operation_record,
    read_network_operation_stream,
    write_network_operation_stream,
)
from tests.ambit.test_network_operation_normalizer import (
    _common,
    _context,
    _endpoint,
    _health,
    _started,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkAddressFamily,
    NetworkSocketEvent,
)


RUN_ID = "run-001"


def _records():
    socket = NetworkSocketEvent(
        _common(1), 7, 99, NetworkOperation.CONNECT,
        NetworkOperationOutcome.SUCCEEDED, 0,
        _endpoint(b"127.0.0.1", 40000), _endpoint(b"192.0.2.10", 443),
        None, "security_socket_connect+sys_exit_connect",
    )
    name = NetworkNameResolutionEvent(
        _common(2), b"service.ambit.test", NetworkOperationOutcome.SUCCEEDED, 0,
        (NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"192.0.2.10"),),
        "cgroup_skb_dns_v01", False, True,
    )
    return normalize_network_operations(
        run_id=RUN_ID,
        artifact_id="network-collector/network.jsonl",
        records=(_context(), _started(), socket, name, _health(2, names=1)),
    )


def test_network_operation_records_round_trip_canonically() -> None:
    for record in _records():
        payload = encode_network_operation_record(record)
        assert payload.endswith(b"\n")
        assert decode_network_operation_record(payload) == record
        assert encode_network_operation_record(
            decode_network_operation_record(payload)
        ) == payload


def test_network_operation_stream_is_write_once_and_round_trips(tmp_path) -> None:
    path = tmp_path / "network-operations.jsonl"
    records = _records()
    write_network_operation_stream(path, records, expected_run_id=RUN_ID)
    assert read_network_operation_stream(path, expected_run_id=RUN_ID) == records
    with pytest.raises(FileExistsError):
        write_network_operation_stream(path, records, expected_run_id=RUN_ID)


def test_network_operation_decoder_rejects_tampering_and_noncanonical_json() -> None:
    payload = encode_network_operation_record(_records()[0])
    data = json.loads(payload)
    data["payload"]["source_observation"] = "tampered-observation"
    tampered = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(NetworkOperationDecodeError, match="identity disagrees"):
        decode_network_operation_record(tampered)
    with pytest.raises(NetworkOperationDecodeError, match="not canonical"):
        decode_network_operation_record(payload.replace(b'"envelope":', b'"envelope" :'))


def test_network_operation_stream_rejects_reordered_source_sequences() -> None:
    records = _records()
    payload = b"".join(encode_network_operation_record(item) for item in reversed(records))
    with pytest.raises(NetworkOperationDecodeError, match="source sequence"):
        decode_network_operation_stream(payload, expected_run_id=RUN_ID)
