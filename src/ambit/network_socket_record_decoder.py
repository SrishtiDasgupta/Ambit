"""Closed dispatch of explicitly versioned socket wire subtypes."""
import struct

from .network_socket_operation_v03 import (
    NetworkSocketOperationRecordV03,NetworkSocketOperationV03ValidationError,
    decode_network_socket_operation_record_v03,
)
from .network_socket_disconnect_v01 import decode_network_socket_disconnect_record_v01
from .network_socket_peerless_failure_v01 import decode_network_socket_peerless_failure_record_v01


def decode_network_socket_record(payload: bytes) -> NetworkSocketOperationRecordV03:
    if not isinstance(payload,bytes) or len(payload)!=352:
        raise NetworkSocketOperationV03ValidationError('binary record size is invalid')
    decoder={1:decode_network_socket_operation_record_v03,
             2:decode_network_socket_disconnect_record_v01,
             3:decode_network_socket_peerless_failure_record_v01}.get(struct.unpack_from('<H',payload,2)[0])
    if decoder is None:
        raise NetworkSocketOperationV03ValidationError('socket record subtype is unsupported')
    return decoder(payload)
