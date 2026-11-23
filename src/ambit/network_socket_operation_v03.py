"""Strict generic raw ABI for completed network socket operations."""

from __future__ import annotations

import errno
import ipaddress
import struct
from dataclasses import dataclass

from .schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkEventCommon,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkSocketEndpoint,
    NetworkSocketEvent,
    NetworkTransport,
    NetworkUnixAddressType,
    NETWORK_SENSOR_SCHEMA_V02, NETWORK_SENSOR_SCHEMA_V03, NETWORK_SENSOR_SCHEMA_V04, NETWORK_SENSOR_SCHEMA_V06,
    is_tcp_listener_binding,
)


NETWORK_SOCKET_OPERATION_ABI_V03 = 3
NETWORK_SOCKET_OPERATION_RECORD_TYPE_V03 = 1
NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03 = 352
NETWORK_SOCKET_ADDRESS_BYTES_V03 = 108
NETWORK_SOCKET_COMM_BYTES_V03 = 16

_RECORD = struct.Struct("<HHIQQQQIIIIIIiIQQHHHHHHHHHHHH108s108s16s8s")
assert _RECORD.size == NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03

_OPERATIONS = {
    NetworkOperation.BIND: 1,
    NetworkOperation.LISTEN: 2,
    NetworkOperation.CONNECT: 3,
    NetworkOperation.ACCEPT: 4,
    NetworkOperation.SEND: 5,
    NetworkOperation.RECEIVE: 6,
    NetworkOperation.SHUTDOWN: 7,
}
_OPERATIONS_BY_ID = {value: key for key, value in _OPERATIONS.items()}
_TRANSPORTS = {
    NetworkTransport.TCP: 6,
    NetworkTransport.UDP: 17,
    NetworkTransport.UNIX_STREAM: 1,
    NetworkTransport.UNIX_DATAGRAM: 2,
    NetworkTransport.UNIX_SEQPACKET: 5,
    NetworkTransport.NETLINK_RAW: 3,
    NetworkTransport.NETLINK_DATAGRAM: 4,
}
_TRANSPORTS_BY_ID = {value: key for key, value in _TRANSPORTS.items()}
_TRUNCATED = 0x8000


class NetworkSocketOperationV03ValidationError(ValueError):
    """Raised when a v0.3 socket-operation record is ambiguous or malformed."""


def _integer(value: object, field: str, minimum: int, maximum: int) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or value > maximum
    ):
        raise NetworkSocketOperationV03ValidationError(f"{field} is invalid")
    return value


def _endpoint_shape(
    endpoint: NetworkSocketEndpoint | None,
    transport: NetworkTransport,
) -> None:
    if endpoint is not None and endpoint.transport is not transport:
        raise NetworkSocketOperationV03ValidationError(
            "endpoint transport disagrees with record transport"
        )


@dataclass(frozen=True)
class NetworkSocketOperationRecordV03:
    entry_boot_ns: int
    exit_boot_ns: int
    cgroup_id: int
    network_namespace_inode: int
    entry_cpu: int
    exit_cpu: int
    pid: int
    tgid: int
    uid: int
    gid: int
    socket_fd: int
    result_errno: int
    socket_cookie: int
    operation: NetworkOperation
    transport: NetworkTransport
    local_endpoint: NetworkSocketEndpoint | None
    remote_endpoint: NetworkSocketEndpoint | None
    bytes_transferred: int | None
    comm: bytes

    def __post_init__(self) -> None:
        self._validate()

    def _validate(self, *, disconnect: bool = False, peerless_failure: bool = False,
                  listener_shutdown: bool = False) -> None:
        for field in (
            "entry_boot_ns",
            "exit_boot_ns",
            "cgroup_id",
            "network_namespace_inode",
            "socket_cookie",
        ):
            _integer(getattr(self, field), field, 1, (1 << 64) - 1)
        for field in ("entry_cpu", "exit_cpu", "pid", "tgid", "uid", "gid"):
            _integer(getattr(self, field), field, 0, (1 << 32) - 1)
        _integer(self.socket_fd, "socket_fd", 0, (1 << 31) - 1)
        _integer(self.result_errno, "result_errno", 0, 4095)
        if self.pid == 0 or self.tgid == 0 or self.entry_boot_ns > self.exit_boot_ns:
            raise NetworkSocketOperationV03ValidationError(
                "process or interval is invalid"
            )
        if not isinstance(self.operation, NetworkOperation):
            raise NetworkSocketOperationV03ValidationError("operation is invalid")
        if disconnect:
            if self.operation is not NetworkOperation.DISCONNECT or self.remote_endpoint is not None:
                raise NetworkSocketOperationV03ValidationError('disconnect requires its own operation and no peer')
        elif peerless_failure:
            if (self.operation not in (NetworkOperation.SEND, NetworkOperation.SHUTDOWN)
                    or self.result_errno == 0 or self.remote_endpoint is not None):
                raise NetworkSocketOperationV03ValidationError('peerless failure requires a failed send/shutdown and no peer')
        elif listener_shutdown:
            if (self.operation is not NetworkOperation.SHUTDOWN or self.result_errno != 0
                    or self.transport is not NetworkTransport.TCP or self.remote_endpoint is not None
                    or not is_tcp_listener_binding(self.local_endpoint)):
                raise NetworkSocketOperationV03ValidationError('listener shutdown requires a successful local TCP shutdown')
        elif self.operation not in _OPERATIONS:
            raise NetworkSocketOperationV03ValidationError('operation is not admitted by the legacy subtype')
        if not isinstance(self.transport, NetworkTransport):
            raise NetworkSocketOperationV03ValidationError("transport is invalid")
        if self.transport is NetworkTransport.UNIX_SEQPACKET and (
            self.operation is NetworkOperation.DISCONNECT
            or (self.operation is NetworkOperation.RECEIVE and self.remote_endpoint is None)
        ):
            raise NetworkSocketOperationV03ValidationError("unsupported Unix sequenced-packet operation or missing receive peer")
        for endpoint in (self.local_endpoint, self.remote_endpoint):
            if endpoint is not None and not isinstance(endpoint, NetworkSocketEndpoint):
                raise NetworkSocketOperationV03ValidationError("endpoint is invalid")
            _endpoint_shape(endpoint, self.transport)
        if self.operation in {NetworkOperation.BIND, NetworkOperation.LISTEN}:
            if self.local_endpoint is None or self.remote_endpoint is not None:
                raise NetworkSocketOperationV03ValidationError(
                    "bind/listen requires only a local endpoint"
                )
        elif (
            self.operation is not NetworkOperation.RECEIVE and not disconnect and not peerless_failure and not listener_shutdown
            and self.remote_endpoint is None
        ):
            raise NetworkSocketOperationV03ValidationError(
                "operation requires a remote endpoint"
            )
        transfer = self.operation in {NetworkOperation.SEND, NetworkOperation.RECEIVE}
        if transfer and self.result_errno == 0:
            _integer(self.bytes_transferred, "bytes_transferred", 0, (1 << 64) - 1)
        elif self.bytes_transferred is not None:
            raise NetworkSocketOperationV03ValidationError(
                "bytes_transferred is valid only for a successful transfer"
            )
        if (
            not isinstance(self.comm, bytes)
            or not self.comm
            or len(self.comm) > NETWORK_SOCKET_COMM_BYTES_V03
            or b"\0" in self.comm
        ):
            raise NetworkSocketOperationV03ValidationError("comm is invalid")

    def to_network_socket_event(
        self,
        *,
        sensor_instance_id: str,
        sequence: int,
    ) -> NetworkSocketEvent:
        outcome = (
            NetworkOperationOutcome.SUCCEEDED
            if self.result_errno == 0
            else (
                NetworkOperationOutcome.DENIED
                if self.result_errno in {errno.EACCES, errno.EPERM}
                else NetworkOperationOutcome.FAILED
            )
        )
        listener = isinstance(self, NetworkSocketListenerShutdownRecordV01)
        return NetworkSocketEvent(
            common=NetworkEventCommon(
                sensor_instance_id=sensor_instance_id,
                sequence=sequence,
                boot_ns=self.exit_boot_ns,
                cpu=self.exit_cpu,
                cgroup_id=self.cgroup_id,
                network_namespace_inode=self.network_namespace_inode,
                pid=self.pid,
                tgid=self.tgid,
                uid=self.uid,
                gid=self.gid,
                comm=self.comm,
            ),
            socket_fd=self.socket_fd,
            socket_cookie=self.socket_cookie,
            operation=self.operation,
            outcome=outcome,
            errno=self.result_errno,
            local_endpoint=self.local_endpoint,
            remote_endpoint=self.remote_endpoint,
            bytes_transferred=self.bytes_transferred,
            source="kernel-socket",
            schema_version=(NETWORK_SENSOR_SCHEMA_V03 if self.operation is NetworkOperation.DISCONNECT
                else NETWORK_SENSOR_SCHEMA_V06 if listener
                else NETWORK_SENSOR_SCHEMA_V04 if self.remote_endpoint is None
                    and self.operation in (NetworkOperation.SEND, NetworkOperation.SHUTDOWN)
                else NETWORK_SENSOR_SCHEMA_V02),
            transport=self.transport if self.operation is NetworkOperation.DISCONNECT
                or (self.remote_endpoint is None and self.operation in (NetworkOperation.SEND, NetworkOperation.SHUTDOWN)) else None,
        )


@dataclass(frozen=True)
class NetworkSocketListenerShutdownRecordV01(NetworkSocketOperationRecordV03):
    def __post_init__(self) -> None:
        self._validate(listener_shutdown=True)


def encode_network_socket_listener_shutdown_record_v01(value: NetworkSocketListenerShutdownRecordV01) -> bytes:
    if type(value) is not NetworkSocketListenerShutdownRecordV01:
        raise TypeError('TCP listener shutdown record required')
    return _encode_socket_record(value, record_type=4, operations={NetworkOperation.SHUTDOWN: 7})


def decode_network_socket_listener_shutdown_record_v01(payload: bytes) -> NetworkSocketListenerShutdownRecordV01:
    return _decode_socket_record(payload, record_type=4, operations={7: NetworkOperation.SHUTDOWN},
                                 record_class=NetworkSocketListenerShutdownRecordV01)


def _encode_endpoint(
    endpoint: NetworkSocketEndpoint | None,
) -> tuple[int, int, int, bytes]:
    if endpoint is None:
        return 0, 0, 0, b""
    flag = _TRUNCATED if endpoint.truncated else 0
    if endpoint.family is NetworkAddressFamily.IPV4:
        return 2, 1 | flag, endpoint.port or 0, ipaddress.IPv4Address(endpoint.address.decode("ascii")).packed
    if endpoint.family is NetworkAddressFamily.IPV6:
        return 10, 1 | flag, endpoint.port or 0, ipaddress.IPv6Address(endpoint.address.decode("ascii")).packed
    if endpoint.family is NetworkAddressFamily.NETLINK:
        kinds = {
            NetworkTransport.NETLINK_RAW: 5,
            NetworkTransport.NETLINK_DATAGRAM: 6,
        }
        return 16, kinds[endpoint.transport] | flag, 0, endpoint.address
    kinds = {
        NetworkUnixAddressType.PATHNAME: 2,
        NetworkUnixAddressType.ABSTRACT: 3,
        NetworkUnixAddressType.UNNAMED: 4,
    }
    assert endpoint.unix_address_type is not None
    return 1, kinds[endpoint.unix_address_type] | flag, 0, endpoint.address


def _decode_endpoint(
    family: int,
    kind_and_flags: int,
    port: int,
    address: bytes,
    transport: NetworkTransport,
) -> NetworkSocketEndpoint | None:
    truncated = bool(kind_and_flags & _TRUNCATED)
    kind = kind_and_flags & ~_TRUNCATED
    if family == kind == port == len(address) == 0:
        return None
    if family == 2 and kind == 1 and len(address) == 4:
        return NetworkSocketEndpoint(NetworkAddressFamily.IPV4, transport, str(ipaddress.IPv4Address(address)).encode("ascii"), port, None, truncated)
    if family == 10 and kind == 1 and len(address) == 16:
        return NetworkSocketEndpoint(NetworkAddressFamily.IPV6, transport, str(ipaddress.IPv6Address(address)).encode("ascii"), port, None, truncated)
    netlink_kinds = {
        5: NetworkTransport.NETLINK_RAW,
        6: NetworkTransport.NETLINK_DATAGRAM,
    }
    if (
        family == 16
        and kind in netlink_kinds
        and transport is netlink_kinds[kind]
        and port == 0
        and len(address) == 10
    ):
        return NetworkSocketEndpoint(
            NetworkAddressFamily.NETLINK, transport, address, None, None, truncated
        )
    unix_kinds = {2: NetworkUnixAddressType.PATHNAME, 3: NetworkUnixAddressType.ABSTRACT, 4: NetworkUnixAddressType.UNNAMED}
    if family == 1 and kind in unix_kinds and port == 0:
        return NetworkSocketEndpoint(NetworkAddressFamily.UNIX, transport, address, None, unix_kinds[kind], truncated)
    raise NetworkSocketOperationV03ValidationError("endpoint encoding is invalid")


def encode_network_socket_operation_record_v03(
    value: NetworkSocketOperationRecordV03,
) -> bytes:
    if type(value) is not NetworkSocketOperationRecordV03:
        raise TypeError("value must be NetworkSocketOperationRecordV03")
    return _encode_socket_record(value, record_type=1, operations=_OPERATIONS)


def _encode_socket_record(value: NetworkSocketOperationRecordV03, *, record_type: int, operations: dict) -> bytes:
    if any(endpoint is not None and endpoint.unix_path_context is not None
           for endpoint in (value.local_endpoint, value.remote_endpoint)):
        raise NetworkSocketOperationV03ValidationError('pathname witness requires the v0.4 wire format')
    local_family, local_kind, local_port, local_address = _encode_endpoint(value.local_endpoint)
    remote_family, remote_kind, remote_port, remote_address = _encode_endpoint(value.remote_endpoint)
    return _RECORD.pack(
        NETWORK_SOCKET_OPERATION_ABI_V03,
        record_type,
        NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03,
        value.entry_boot_ns,
        value.exit_boot_ns,
        value.cgroup_id,
        value.network_namespace_inode,
        value.entry_cpu,
        value.exit_cpu,
        value.pid,
        value.tgid,
        value.uid,
        value.gid,
        value.socket_fd,
        value.result_errno,
        value.socket_cookie,
        value.bytes_transferred or 0,
        operations[value.operation],
        _TRANSPORTS[value.transport],
        local_family,
        local_kind,
        local_port,
        len(local_address),
        remote_family,
        remote_kind,
        remote_port,
        len(remote_address),
        int(value.bytes_transferred is not None),
        len(value.comm),
        local_address.ljust(NETWORK_SOCKET_ADDRESS_BYTES_V03, b"\0"),
        remote_address.ljust(NETWORK_SOCKET_ADDRESS_BYTES_V03, b"\0"),
        value.comm.ljust(NETWORK_SOCKET_COMM_BYTES_V03, b"\0"),
        b"\0" * 8,
    )


def decode_network_socket_operation_record_v03(
    payload: bytes,
) -> NetworkSocketOperationRecordV03:
    return _decode_socket_record(payload, record_type=1, operations=_OPERATIONS_BY_ID, record_class=NetworkSocketOperationRecordV03)


def _decode_socket_record(payload: bytes, *, record_type: int, operations: dict,
                          record_class: type[NetworkSocketOperationRecordV03]) -> NetworkSocketOperationRecordV03:
    if not isinstance(payload, bytes) or len(payload) != NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03:
        raise NetworkSocketOperationV03ValidationError("binary record size is invalid")
    fields = _RECORD.unpack(payload)
    if fields[:3] != (
        NETWORK_SOCKET_OPERATION_ABI_V03,
        record_type,
        NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03,
    ):
        raise NetworkSocketOperationV03ValidationError("binary record header is invalid")
    operation = operations.get(fields[17])
    transport = _TRANSPORTS_BY_ID.get(fields[18])
    local_length, remote_length, has_bytes, comm_length = fields[22], fields[26], fields[27], fields[28]
    local_raw, remote_raw, comm, reserved = fields[29:33]
    if (
        operation is None
        or transport is None
        or local_length > len(local_raw)
        or remote_length > len(remote_raw)
        or has_bytes not in {0, 1}
        or comm_length < 1
        or comm_length > len(comm)
        or any(local_raw[local_length:])
        or any(remote_raw[remote_length:])
        or any(comm[comm_length:])
        or any(reserved)
    ):
        raise NetworkSocketOperationV03ValidationError("binary record encoding is invalid")
    local = _decode_endpoint(fields[19], fields[20], fields[21], local_raw[:local_length], transport)
    remote = _decode_endpoint(fields[23], fields[24], fields[25], remote_raw[:remote_length], transport)
    return record_class(
        entry_boot_ns=fields[3],
        exit_boot_ns=fields[4],
        cgroup_id=fields[5],
        network_namespace_inode=fields[6],
        entry_cpu=fields[7],
        exit_cpu=fields[8],
        pid=fields[9],
        tgid=fields[10],
        uid=fields[11],
        gid=fields[12],
        socket_fd=fields[13],
        result_errno=fields[14],
        socket_cookie=fields[15],
        operation=operation,
        transport=transport,
        local_endpoint=local,
        remote_endpoint=remote,
        bytes_transferred=fields[16] if has_bytes else None,
        comm=comm[:comm_length],
    )
