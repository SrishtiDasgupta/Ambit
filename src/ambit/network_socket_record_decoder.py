"""Closed dispatch of explicitly versioned socket wire subtypes."""
from dataclasses import astuple, replace
import struct

from .network_socket_operation_v03 import (
    NetworkSocketOperationRecordV03,NetworkSocketOperationV03ValidationError,
    NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03,
    decode_network_socket_listener_shutdown_record_v01,
    decode_network_socket_operation_record_v03,
    encode_network_socket_operation_record_v03,
)
from .network_socket_disconnect_v01 import decode_network_socket_disconnect_record_v01
from .network_socket_peerless_failure_v01 import decode_network_socket_peerless_failure_record_v01
from .schemas.network_sensor_records import NetworkOperation, NetworkSensorContext, UnixSocketPathContext


_UNIX_PATH = struct.Struct('<QQQIIIIQ')
SOCKET_PATH_CONTEXT_SENSOR_VERSION = 'dynamic-v2-pathname'
NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04 = NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03 + _UNIX_PATH.size


def socket_record_bytes(context: NetworkSensorContext) -> int:
    return (NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04 if context.sensor_version == SOCKET_PATH_CONTEXT_SENSOR_VERSION
            else NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03)


def _decode_legacy(payload: bytes) -> NetworkSocketOperationRecordV03:
    if len(payload) != NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03:
        raise NetworkSocketOperationV03ValidationError('binary record size is invalid')
    decoder={1:decode_network_socket_operation_record_v03,
             2:decode_network_socket_disconnect_record_v01,
             3:decode_network_socket_peerless_failure_record_v01,
             4:decode_network_socket_listener_shutdown_record_v01}.get(struct.unpack_from('<H',payload,2)[0])
    if decoder is None:
        raise NetworkSocketOperationV03ValidationError('socket record subtype is unsupported')
    return decoder(payload)


def decode_network_socket_record(payload: bytes) -> NetworkSocketOperationRecordV03:
    if not isinstance(payload, bytes):
        raise NetworkSocketOperationV03ValidationError('binary record requires bytes')
    if len(payload) != NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04:
        return _decode_legacy(payload)
    abi, subtype, width = struct.unpack_from('<HHI', payload)
    if abi != 4 or width != NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04:
        raise NetworkSocketOperationV03ValidationError('invalid v0.4 socket ABI or record size')
    legacy = struct.pack('<HHI', 3, subtype, NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03)
    record = _decode_legacy(legacy + payload[8:NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03])
    fields = _UNIX_PATH.unpack_from(payload, NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03)
    if not any(fields):
        return record
    witness = UnixSocketPathContext(*fields)
    if (subtype != 1 or record.remote_endpoint is None
            or witness.lookup_boot_ns > record.exit_boot_ns
            or (record.operation is NetworkOperation.CONNECT and (
                record.result_errno or witness.lookup_boot_ns < record.entry_boot_ns))
            or (record.operation in (NetworkOperation.SEND, NetworkOperation.RECEIVE)
                and witness.lookup_boot_ns > record.entry_boot_ns)
            or record.operation not in (NetworkOperation.CONNECT, NetworkOperation.SEND, NetworkOperation.RECEIVE)):
        raise NetworkSocketOperationV03ValidationError('pathname witness disagrees with the native operation interval')
    return replace(record, remote_endpoint=replace(record.remote_endpoint, unix_path_context=witness))


def encode_network_socket_path_record(record: NetworkSocketOperationRecordV03) -> bytes:
    """Encode an enriched operation for fixture and round-trip validation."""
    remote = record.remote_endpoint
    fields = astuple(remote.unix_path_context) if remote is not None and remote.unix_path_context is not None else (0,) * 8
    clean = replace(record, remote_endpoint=replace(remote, unix_path_context=None) if remote is not None else None)
    legacy = encode_network_socket_operation_record_v03(clean)
    wire = struct.pack('<HHI', 4, 1, NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04) + legacy[8:] + _UNIX_PATH.pack(*fields)
    if decode_network_socket_record(wire) != record:
        raise NetworkSocketOperationV03ValidationError('pathname witness does not round trip')
    return wire
