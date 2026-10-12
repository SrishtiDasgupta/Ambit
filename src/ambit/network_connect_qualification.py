"""Frozen raw ABI for the first general network collector slice.

This ABI represents only completed successful IPv4/TCP ``connect`` operations.
It is deliberately narrower than the full network schema: unsupported operation
families cannot be encoded as this record type.
"""

from __future__ import annotations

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
)


NETWORK_CONNECT_QUALIFICATION_ABI_V01 = 1
NETWORK_CONNECT_QUALIFICATION_RECORD_TYPE_V01 = 1
NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01 = 144
NETWORK_CONNECT_QUALIFICATION_AF_INET = 2
NETWORK_CONNECT_QUALIFICATION_IPPROTO_TCP = 6

_RECORD = struct.Struct("<HHIQQQQIIIIIIiIQHHHH16s16s16sI4x")
assert _RECORD.size == NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01


class NetworkConnectQualificationValidationError(ValueError):
    """Raised when a binary record violates the frozen connect ABI."""


def _integer(value: object, field: str, minimum: int, maximum: int) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or value > maximum
    ):
        raise NetworkConnectQualificationValidationError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class NetworkConnectQualificationRecord:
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
    local_port: int
    remote_port: int
    local_address: bytes
    remote_address: bytes
    comm: bytes

    def __post_init__(self) -> None:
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
        for field in ("local_port", "remote_port"):
            _integer(getattr(self, field), field, 1, 65_535)
        if self.pid == 0 or self.tgid == 0:
            raise NetworkConnectQualificationValidationError(
                "process identity must be positive"
            )
        if self.entry_boot_ns > self.exit_boot_ns:
            raise NetworkConnectQualificationValidationError(
                "entry must not follow exit"
            )
        if self.result_errno != 0:
            raise NetworkConnectQualificationValidationError(
                "first collector slice permits successful connect only"
            )
        for value, field in (
            (self.local_address, "local_address"),
            (self.remote_address, "remote_address"),
        ):
            if not isinstance(value, bytes) or len(value) != 4:
                raise NetworkConnectQualificationValidationError(f"{field} is invalid")
            try:
                parsed = ipaddress.IPv4Address(value)
            except ipaddress.AddressValueError as exc:
                raise NetworkConnectQualificationValidationError(
                    f"{field} is invalid"
                ) from exc
            if parsed.is_unspecified:
                raise NetworkConnectQualificationValidationError(
                    f"{field} cannot be unspecified"
                )
        if not isinstance(self.comm, bytes) or not self.comm or len(self.comm) > 16:
            raise NetworkConnectQualificationValidationError("comm is invalid")

    def to_network_socket_event(
        self,
        *,
        sensor_instance_id: str,
        sequence: int,
    ) -> NetworkSocketEvent:
        """Project one ABI record into the canonical raw sensor event."""

        endpoint = lambda address, port: NetworkSocketEndpoint(
            family=NetworkAddressFamily.IPV4,
            transport=NetworkTransport.TCP,
            address=str(ipaddress.IPv4Address(address)).encode("ascii"),
            port=port,
            unix_address_type=None,
            truncated=False,
        )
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
            operation=NetworkOperation.CONNECT,
            outcome=NetworkOperationOutcome.SUCCEEDED,
            errno=0,
            local_endpoint=endpoint(self.local_address, self.local_port),
            remote_endpoint=endpoint(self.remote_address, self.remote_port),
            bytes_transferred=None,
            source="kernel-socket",
        )


def encode_network_connect_qualification_record(
    value: NetworkConnectQualificationRecord,
) -> bytes:
    if not isinstance(value, NetworkConnectQualificationRecord):
        raise TypeError("value must be NetworkConnectQualificationRecord")
    return _RECORD.pack(
        NETWORK_CONNECT_QUALIFICATION_ABI_V01,
        NETWORK_CONNECT_QUALIFICATION_RECORD_TYPE_V01,
        NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01,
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
        NETWORK_CONNECT_QUALIFICATION_AF_INET,
        NETWORK_CONNECT_QUALIFICATION_IPPROTO_TCP,
        value.local_port,
        value.remote_port,
        value.local_address.ljust(16, b"\0"),
        value.remote_address.ljust(16, b"\0"),
        value.comm.ljust(16, b"\0"),
        0,
    )


def decode_network_connect_qualification_record(
    payload: bytes,
) -> NetworkConnectQualificationRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if len(payload) != NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01:
        raise NetworkConnectQualificationValidationError("binary record size is invalid")
    fields = _RECORD.unpack(payload)
    if fields[:3] != (
        NETWORK_CONNECT_QUALIFICATION_ABI_V01,
        NETWORK_CONNECT_QUALIFICATION_RECORD_TYPE_V01,
        NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01,
    ):
        raise NetworkConnectQualificationValidationError("binary record header is invalid")
    if fields[16:18] != (
        NETWORK_CONNECT_QUALIFICATION_AF_INET,
        NETWORK_CONNECT_QUALIFICATION_IPPROTO_TCP,
    ):
        raise NetworkConnectQualificationValidationError("binary protocol is invalid")
    local_address = fields[20]
    remote_address = fields[21]
    comm = fields[22]
    if any(local_address[4:]) or any(remote_address[4:]):
        raise NetworkConnectQualificationValidationError("binary address tail is nonzero")
    comm_length = comm.find(b"\0")
    if comm_length < 0:
        comm_length = len(comm)
    elif any(comm[comm_length:]):
        raise NetworkConnectQualificationValidationError("binary comm tail is nonzero")
    if fields[23] != 0:
        raise NetworkConnectQualificationValidationError("binary reserved field is nonzero")
    return NetworkConnectQualificationRecord(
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
        local_port=fields[18],
        remote_port=fields[19],
        local_address=local_address[:4],
        remote_address=remote_address[:4],
        comm=comm[:comm_length],
    )
