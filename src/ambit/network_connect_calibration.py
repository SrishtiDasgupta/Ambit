"""Frozen binary contract for the IPv4/TCP connect calibration formula."""

from __future__ import annotations

import ipaddress
import struct
from dataclasses import dataclass


NETWORK_CONNECT_CALIBRATION_ABI_V01 = 1
NETWORK_CONNECT_CALIBRATION_RECORD_TYPE_V01 = 1
NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01 = 120
NETWORK_CONNECT_CALIBRATION_AF_INET = 2

_RECORD = struct.Struct("<HHIQQQqIIIIIIiiIHH16s16sII")
assert _RECORD.size == NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01


class NetworkConnectCalibrationValidationError(ValueError):
    """Raised when a connect-calibration record violates the frozen ABI."""


def _integer(value: object, field: str, minimum: int, maximum: int) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or value > maximum
    ):
        raise NetworkConnectCalibrationValidationError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class NetworkConnectCalibrationRecord:
    entry_boot_ns: int
    exit_boot_ns: int
    cgroup_id: int
    result: int
    entry_cpu: int
    exit_cpu: int
    pid: int
    tgid: int
    uid: int
    gid: int
    socket_fd: int
    address_length: int
    result_errno: int
    address_family: int
    port: int
    address: bytes
    comm: bytes

    def __post_init__(self) -> None:
        for field in ("entry_boot_ns", "exit_boot_ns", "cgroup_id"):
            _integer(getattr(self, field), field, 1, (1 << 64) - 1)
        _integer(self.result, "result", -(1 << 63), (1 << 63) - 1)
        for field in ("entry_cpu", "exit_cpu", "pid", "tgid", "uid", "gid"):
            _integer(getattr(self, field), field, 0, (1 << 32) - 1)
        _integer(self.socket_fd, "socket_fd", 0, (1 << 31) - 1)
        _integer(self.address_length, "address_length", 16, (1 << 31) - 1)
        _integer(self.result_errno, "result_errno", 0, 4095)
        _integer(self.port, "port", 1, 65_535)
        if self.pid == 0 or self.tgid == 0:
            raise NetworkConnectCalibrationValidationError(
                "process identity must be positive"
            )
        if self.entry_boot_ns > self.exit_boot_ns:
            raise NetworkConnectCalibrationValidationError(
                "entry must not follow exit"
            )
        if self.result != 0 or self.result_errno != 0:
            raise NetworkConnectCalibrationValidationError(
                "successful connect calibration requires zero result and errno"
            )
        if self.address_family != NETWORK_CONNECT_CALIBRATION_AF_INET:
            raise NetworkConnectCalibrationValidationError(
                "connect calibration requires IPv4"
            )
        if not isinstance(self.address, bytes):
            raise NetworkConnectCalibrationValidationError("address must be bytes")
        try:
            parsed = ipaddress.ip_address(self.address.decode("ascii"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise NetworkConnectCalibrationValidationError(
                "address must be canonical IPv4 ASCII"
            ) from exc
        if parsed.version != 4 or parsed.compressed.encode("ascii") != self.address:
            raise NetworkConnectCalibrationValidationError(
                "address must be canonical IPv4 ASCII"
            )
        if not isinstance(self.comm, bytes) or not self.comm or len(self.comm) > 16:
            raise NetworkConnectCalibrationValidationError(
                "comm must contain 1 through 16 bytes"
            )


def encode_network_connect_calibration_record(
    value: NetworkConnectCalibrationRecord,
) -> bytes:
    if not isinstance(value, NetworkConnectCalibrationRecord):
        raise TypeError("value must be NetworkConnectCalibrationRecord")
    packed_address = ipaddress.IPv4Address(value.address.decode("ascii")).packed
    return _RECORD.pack(
        NETWORK_CONNECT_CALIBRATION_ABI_V01,
        NETWORK_CONNECT_CALIBRATION_RECORD_TYPE_V01,
        NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01,
        value.entry_boot_ns,
        value.exit_boot_ns,
        value.cgroup_id,
        value.result,
        value.entry_cpu,
        value.exit_cpu,
        value.pid,
        value.tgid,
        value.uid,
        value.gid,
        value.socket_fd,
        value.address_length,
        value.result_errno,
        value.address_family,
        value.port,
        packed_address.ljust(16, b"\0"),
        value.comm.ljust(16, b"\0"),
        0,
        0,
    )


def decode_network_connect_calibration_record(
    payload: bytes,
) -> NetworkConnectCalibrationRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if len(payload) != NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01:
        raise NetworkConnectCalibrationValidationError("binary record size is invalid")
    fields = _RECORD.unpack(payload)
    if fields[:3] != (
        NETWORK_CONNECT_CALIBRATION_ABI_V01,
        NETWORK_CONNECT_CALIBRATION_RECORD_TYPE_V01,
        NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01,
    ):
        raise NetworkConnectCalibrationValidationError("binary record header is invalid")
    address_buffer = fields[18]
    comm_buffer = fields[19]
    if any(address_buffer[4:]):
        raise NetworkConnectCalibrationValidationError("binary address tail is nonzero")
    if fields[20:] != (0, 0):
        raise NetworkConnectCalibrationValidationError(
            "binary record reserved fields are nonzero"
        )
    comm_length = comm_buffer.find(b"\0")
    if comm_length < 0:
        comm_length = len(comm_buffer)
    elif any(comm_buffer[comm_length:]):
        raise NetworkConnectCalibrationValidationError("binary comm tail is nonzero")
    return NetworkConnectCalibrationRecord(
        entry_boot_ns=fields[3],
        exit_boot_ns=fields[4],
        cgroup_id=fields[5],
        result=fields[6],
        entry_cpu=fields[7],
        exit_cpu=fields[8],
        pid=fields[9],
        tgid=fields[10],
        uid=fields[11],
        gid=fields[12],
        socket_fd=fields[13],
        address_length=fields[14],
        result_errno=fields[15],
        address_family=fields[16],
        port=fields[17],
        address=str(ipaddress.IPv4Address(address_buffer[:4])).encode("ascii"),
        comm=comm_buffer[:comm_length],
    )
