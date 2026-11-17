"""Explicit disassociation subtype on the unchanged 352-byte socket wire layout.

Legacy completed-peer-operation subtype1 remains strict. Subtype2/operation8 is
a connect(AF_UNSPEC) attempt with actual errno and no requested target peer.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct

from .network_socket_operation_v03 import (
    NetworkSocketOperationRecordV03, NetworkSocketOperationV03ValidationError,
    _decode_socket_record, _encode_socket_record, decode_network_socket_operation_record_v03,
)
from .schemas.network_sensor_records import NetworkOperation


@dataclass(frozen=True)
class NetworkSocketDisconnectRecordV01(NetworkSocketOperationRecordV03):
    def __post_init__(self) -> None:
        self._validate(disconnect=True)


def encode_network_socket_disconnect_record_v01(value: NetworkSocketDisconnectRecordV01) -> bytes:
    if type(value) is not NetworkSocketDisconnectRecordV01:
        raise TypeError('disconnect record required')
    return _encode_socket_record(value, record_type=2, operations={NetworkOperation.DISCONNECT: 8})


def decode_network_socket_disconnect_record_v01(payload: bytes) -> NetworkSocketDisconnectRecordV01:
    return _decode_socket_record(payload, record_type=2, operations={8: NetworkOperation.DISCONNECT},
                                 record_class=NetworkSocketDisconnectRecordV01)


def decode_network_socket_record(payload: bytes) -> NetworkSocketOperationRecordV03:
    if not isinstance(payload, bytes) or len(payload) != 352:
        raise NetworkSocketOperationV03ValidationError('binary record size is invalid')
    if struct.unpack_from('<H', payload, 2)[0] == 2:
        return decode_network_socket_disconnect_record_v01(payload)
    return decode_network_socket_operation_record_v03(payload)
