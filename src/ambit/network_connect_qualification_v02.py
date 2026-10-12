"""Versioned raw ABI for completed IPv4, IPv6, and Unix stream connects.

This is intentionally separate from the successful-IPv4-only v0.1 ABI.  It retains
the syscall result so refused, unreachable, and denied attempts cannot be rewritten
as successes, and it preserves the endpoint form needed for the frozen connect
qualification profiles.
"""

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
)


NETWORK_CONNECT_QUALIFICATION_ABI_V02 = 2
NETWORK_CONNECT_QUALIFICATION_RECORD_TYPE_V02 = 1
NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02 = 224
NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02 = 108
NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02 = 16

_FAMILY = {"ipv4": 2, "ipv6": 10, "unix-pathname": 1, "unix-abstract": 1}
_TRANSPORT = {"tcp": 6, "unix-stream": 1}
_KIND = {"ipv4": 0, "ipv6": 0, "unix-pathname": 1, "unix-abstract": 2}
_RECORD = struct.Struct("<HHIQQQQIIIIIIiIQHHHHHH108s16s8s")
assert _RECORD.size == NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02


class NetworkConnectQualificationV02ValidationError(ValueError):
    """Raised when a v0.2 raw connect record is malformed."""


def _integer(value: object, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise NetworkConnectQualificationV02ValidationError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class NetworkConnectQualificationRecordV02:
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
    address_family: str
    transport: str
    remote_address: bytes
    remote_port: int | None
    comm: bytes

    def __post_init__(self) -> None:
        for field in ("entry_boot_ns", "exit_boot_ns", "cgroup_id", "network_namespace_inode", "socket_cookie"):
            _integer(getattr(self, field), field, 1, (1 << 64) - 1)
        for field in ("entry_cpu", "exit_cpu", "pid", "tgid", "uid", "gid"):
            _integer(getattr(self, field), field, 0, (1 << 32) - 1)
        _integer(self.socket_fd, "socket_fd", 0, (1 << 31) - 1)
        _integer(self.result_errno, "result_errno", 0, 4095)
        if self.pid == 0 or self.tgid == 0 or self.entry_boot_ns > self.exit_boot_ns:
            raise NetworkConnectQualificationV02ValidationError("process or interval is invalid")
        if self.address_family not in _FAMILY or self.transport not in _TRANSPORT:
            raise NetworkConnectQualificationV02ValidationError("endpoint form is invalid")
        if self.address_family.startswith("unix-") != (self.transport == "unix-stream"):
            raise NetworkConnectQualificationV02ValidationError("endpoint transport is invalid")
        if not isinstance(self.remote_address, bytes) or len(self.remote_address) > NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02:
            raise NetworkConnectQualificationV02ValidationError("remote_address is invalid")
        if self.address_family == "ipv4":
            if len(self.remote_address) != 4 or ipaddress.IPv4Address(self.remote_address).is_unspecified:
                raise NetworkConnectQualificationV02ValidationError("remote_address is invalid")
        elif self.address_family == "ipv6":
            if len(self.remote_address) != 16 or ipaddress.IPv6Address(self.remote_address).is_unspecified:
                raise NetworkConnectQualificationV02ValidationError("remote_address is invalid")
        elif self.address_family == "unix-pathname":
            if not self.remote_address.startswith(b"/"):
                raise NetworkConnectQualificationV02ValidationError("remote_address is invalid")
        elif not self.remote_address.startswith(b"\0"):
            raise NetworkConnectQualificationV02ValidationError("remote_address is invalid")
        if self.address_family.startswith("unix-"):
            if self.remote_port is not None:
                raise NetworkConnectQualificationV02ValidationError("remote_port is invalid")
        else:
            _integer(self.remote_port, "remote_port", 1, 65_535)
        if not isinstance(self.comm, bytes) or not self.comm or len(self.comm) > NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02:
            raise NetworkConnectQualificationV02ValidationError("comm is invalid")

    def to_network_socket_event(self, *, sensor_instance_id: str, sequence: int) -> NetworkSocketEvent:
        """Project the preserved completed connect into the canonical event schema."""

        if self.address_family == "ipv4":
            endpoint = NetworkSocketEndpoint(NetworkAddressFamily.IPV4, NetworkTransport.TCP, str(ipaddress.IPv4Address(self.remote_address)).encode(), self.remote_port, None, False)
        elif self.address_family == "ipv6":
            endpoint = NetworkSocketEndpoint(NetworkAddressFamily.IPV6, NetworkTransport.TCP, str(ipaddress.IPv6Address(self.remote_address)).encode(), self.remote_port, None, False)
        else:
            endpoint = NetworkSocketEndpoint(NetworkAddressFamily.UNIX, NetworkTransport.UNIX_STREAM, self.remote_address, None, NetworkUnixAddressType.PATHNAME if self.address_family == "unix-pathname" else NetworkUnixAddressType.ABSTRACT, False)
        outcome = NetworkOperationOutcome.SUCCEEDED if self.result_errno == 0 else (NetworkOperationOutcome.DENIED if self.result_errno in {errno.EACCES, errno.EPERM} else NetworkOperationOutcome.FAILED)
        return NetworkSocketEvent(
            common=NetworkEventCommon(sensor_instance_id=sensor_instance_id, sequence=sequence, boot_ns=self.exit_boot_ns, cpu=self.exit_cpu, cgroup_id=self.cgroup_id, network_namespace_inode=self.network_namespace_inode, pid=self.pid, tgid=self.tgid, uid=self.uid, gid=self.gid, comm=self.comm),
            socket_fd=self.socket_fd, socket_cookie=self.socket_cookie, operation=NetworkOperation.CONNECT,
            outcome=outcome, errno=self.result_errno, local_endpoint=None, remote_endpoint=endpoint,
            bytes_transferred=None, source="kernel-socket",
        )


def encode_network_connect_qualification_record_v02(value: NetworkConnectQualificationRecordV02) -> bytes:
    if not isinstance(value, NetworkConnectQualificationRecordV02):
        raise TypeError("value must be NetworkConnectQualificationRecordV02")
    return _RECORD.pack(NETWORK_CONNECT_QUALIFICATION_ABI_V02, NETWORK_CONNECT_QUALIFICATION_RECORD_TYPE_V02, NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02, value.entry_boot_ns, value.exit_boot_ns, value.cgroup_id, value.network_namespace_inode, value.entry_cpu, value.exit_cpu, value.pid, value.tgid, value.uid, value.gid, value.socket_fd, value.result_errno, value.socket_cookie, _FAMILY[value.address_family], _TRANSPORT[value.transport], _KIND[value.address_family], value.remote_port or 0, len(value.remote_address), len(value.comm), value.remote_address.ljust(NETWORK_CONNECT_QUALIFICATION_ADDRESS_BYTES_V02, b"\0"), value.comm.ljust(NETWORK_CONNECT_QUALIFICATION_COMM_BYTES_V02, b"\0"), b"\0" * 8)


def decode_network_connect_qualification_record_v02(payload: bytes) -> NetworkConnectQualificationRecordV02:
    if not isinstance(payload, bytes) or len(payload) != NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02:
        raise NetworkConnectQualificationV02ValidationError("binary record size is invalid")
    fields = _RECORD.unpack(payload)
    if fields[:3] != (NETWORK_CONNECT_QUALIFICATION_ABI_V02, NETWORK_CONNECT_QUALIFICATION_RECORD_TYPE_V02, NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V02):
        raise NetworkConnectQualificationV02ValidationError("binary record header is invalid")
    family, transport, kind, port, address_length, comm_length = fields[16:22]
    forms = {(2, 6, 0): "ipv4", (10, 6, 0): "ipv6", (1, 1, 1): "unix-pathname", (1, 1, 2): "unix-abstract"}
    form = forms.get((family, transport, kind))
    address, comm, reserved = fields[22:]
    if form is None or address_length > len(address) or comm_length < 1 or comm_length > len(comm) or any(address[address_length:]) or any(comm[comm_length:]) or any(reserved):
        raise NetworkConnectQualificationV02ValidationError("binary record encoding is invalid")
    return NetworkConnectQualificationRecordV02(entry_boot_ns=fields[3], exit_boot_ns=fields[4], cgroup_id=fields[5], network_namespace_inode=fields[6], entry_cpu=fields[7], exit_cpu=fields[8], pid=fields[9], tgid=fields[10], uid=fields[11], gid=fields[12], socket_fd=fields[13], result_errno=fields[14], socket_cookie=fields[15], address_family=form, transport="tcp" if form.startswith("ipv") else "unix-stream", remote_address=address[:address_length], remote_port=None if form.startswith("unix-") else port, comm=comm[:comm_length])
