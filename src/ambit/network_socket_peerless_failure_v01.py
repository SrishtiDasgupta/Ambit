"""Known failed socket call with no established destination, never a success."""
from dataclasses import dataclass

from .network_socket_operation_v03 import (
    NetworkSocketOperationRecordV03, _decode_socket_record, _encode_socket_record,
)
from .schemas.network_sensor_records import NetworkOperation


@dataclass(frozen=True)
class NetworkSocketPeerlessFailureRecordV01(NetworkSocketOperationRecordV03):
    def __post_init__(self) -> None:
        self._validate(peerless_failure=True)


def encode_network_socket_peerless_failure_record_v01(value: NetworkSocketPeerlessFailureRecordV01) -> bytes:
    if type(value) is not NetworkSocketPeerlessFailureRecordV01:
        raise TypeError('peerless failed socket record required')
    return _encode_socket_record(value, record_type=3,
        operations={NetworkOperation.SEND:5,NetworkOperation.SHUTDOWN:7})


def decode_network_socket_peerless_failure_record_v01(payload: bytes) -> NetworkSocketPeerlessFailureRecordV01:
    return _decode_socket_record(payload, record_type=3,
        operations={5:NetworkOperation.SEND,7:NetworkOperation.SHUTDOWN},
        record_class=NetworkSocketPeerlessFailureRecordV01)
