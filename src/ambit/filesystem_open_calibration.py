"""Strict binary contract for the first real filesystem-open calibration."""

from __future__ import annotations

import struct
from dataclasses import dataclass


FILESYSTEM_OPEN_CALIBRATION_ABI_V01 = 1
FILESYSTEM_OPEN_CALIBRATION_RECORD_TYPE_V01 = 1
FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01 = 256
FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01 = 656

_RECORD = struct.Struct(
    "<HHI"
    "QQQQqQQ"
    "IIIIIIIIIIII"
    "iiii"
    "HH"
    "BBBB"
    "256s256s"
    "II"
)
assert _RECORD.size == FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01


class FilesystemOpenCalibrationValidationError(ValueError):
    """Raised when an open-calibration record violates the frozen ABI."""


def _integer(value: object, field: str, minimum: int, maximum: int) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or value > maximum
    ):
        raise FilesystemOpenCalibrationValidationError(f"{field} is invalid")
    return value


def _path(value: object, truncated: object, field: str) -> bytes:
    if not isinstance(value, bytes):
        raise FilesystemOpenCalibrationValidationError(f"{field} must be bytes")
    if len(value) >= FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01:
        raise FilesystemOpenCalibrationValidationError(
            f"{field} exceeds the raw path capacity"
        )
    if not isinstance(truncated, bool):
        raise FilesystemOpenCalibrationValidationError(
            f"{field}_truncated must be boolean"
        )
    if truncated and len(value) != FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01 - 1:
        raise FilesystemOpenCalibrationValidationError(
            f"{field} truncated length is inconsistent"
        )
    return value


@dataclass(frozen=True)
class FilesystemOpenCalibrationRecord:
    entry_boot_ns: int
    object_boot_ns: int
    exit_boot_ns: int
    cgroup_id: int
    result: int
    mount_namespace_inode: int
    inode: int
    entry_cpu: int
    object_cpu: int
    exit_cpu: int
    pid: int
    tgid: int
    uid: int
    gid: int
    flags: int
    mode: int
    mount_id: int
    device_major: int
    device_minor: int
    dirfd: int
    result_errno: int
    dpath_status: int
    input_path_status: int
    input_path: bytes
    input_path_truncated: bool
    resolved_path: bytes
    resolved_path_truncated: bool
    object_enriched: bool

    def __post_init__(self) -> None:
        for field in ("entry_boot_ns", "exit_boot_ns", "cgroup_id"):
            _integer(getattr(self, field), field, 1, (1 << 64) - 1)
        _integer(self.object_boot_ns, "object_boot_ns", 0, (1 << 64) - 1)
        _integer(self.result, "result", -(1 << 63), (1 << 63) - 1)
        for field in ("mount_namespace_inode", "inode"):
            _integer(getattr(self, field), field, 0, (1 << 64) - 1)
        for field in (
            "entry_cpu",
            "object_cpu",
            "exit_cpu",
            "pid",
            "tgid",
            "uid",
            "gid",
            "flags",
            "mode",
            "mount_id",
            "device_major",
            "device_minor",
        ):
            _integer(getattr(self, field), field, 0, (1 << 32) - 1)
        _integer(self.dirfd, "dirfd", -(1 << 31), (1 << 31) - 1)
        _integer(self.result_errno, "result_errno", 0, 4095)
        _integer(self.dpath_status, "dpath_status", -(1 << 31), (1 << 31) - 1)
        _integer(
            self.input_path_status,
            "input_path_status",
            -(1 << 31),
            (1 << 31) - 1,
        )
        input_path = _path(
            self.input_path, self.input_path_truncated, "input_path"
        )
        resolved_path = _path(
            self.resolved_path,
            self.resolved_path_truncated,
            "resolved_path",
        )
        if not isinstance(self.object_enriched, bool):
            raise FilesystemOpenCalibrationValidationError(
                "object_enriched must be boolean"
            )
        if self.pid == 0 or self.tgid == 0:
            raise FilesystemOpenCalibrationValidationError(
                "process identity must be positive"
            )
        if self.entry_boot_ns > self.exit_boot_ns:
            raise FilesystemOpenCalibrationValidationError(
                "entry must not follow exit"
            )
        expected_errno = 0 if self.result >= 0 else -self.result
        if self.result_errno != expected_errno:
            raise FilesystemOpenCalibrationValidationError(
                "result and errno disagree"
            )
        expected_input_status = len(input_path) + 1
        if self.input_path_truncated:
            expected_input_status = FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01
        if not input_path or self.input_path_status != expected_input_status:
            raise FilesystemOpenCalibrationValidationError(
                "input path status is inconsistent"
            )
        object_values = (
            self.object_boot_ns,
            self.mount_namespace_inode,
            self.inode,
            self.object_cpu,
            self.mount_id,
            self.device_major,
            self.device_minor,
            self.dpath_status,
            len(resolved_path),
        )
        if self.object_enriched:
            if (
                self.object_boot_ns < self.entry_boot_ns
                or self.object_boot_ns > self.exit_boot_ns
                or self.mount_namespace_inode == 0
                or self.inode == 0
                or self.mount_id == 0
                or self.dpath_status != len(resolved_path) + 1
                or not resolved_path
            ):
                raise FilesystemOpenCalibrationValidationError(
                    "object enrichment is incomplete or unordered"
                )
        elif any(object_values) or self.resolved_path_truncated:
            raise FilesystemOpenCalibrationValidationError(
                "absent object enrichment must contain only zero values"
            )
        if self.result >= 0 and not self.object_enriched:
            raise FilesystemOpenCalibrationValidationError(
                "successful calibration open requires object enrichment"
            )


def encode_filesystem_open_calibration_record(
    value: FilesystemOpenCalibrationRecord,
) -> bytes:
    if not isinstance(value, FilesystemOpenCalibrationRecord):
        raise TypeError("value must be FilesystemOpenCalibrationRecord")
    input_buffer = value.input_path.ljust(
        FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01, b"\0"
    )
    resolved_buffer = value.resolved_path.ljust(
        FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01, b"\0"
    )
    return _RECORD.pack(
        FILESYSTEM_OPEN_CALIBRATION_ABI_V01,
        FILESYSTEM_OPEN_CALIBRATION_RECORD_TYPE_V01,
        FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01,
        value.entry_boot_ns,
        value.object_boot_ns,
        value.exit_boot_ns,
        value.cgroup_id,
        value.result,
        value.mount_namespace_inode,
        value.inode,
        value.entry_cpu,
        value.object_cpu,
        value.exit_cpu,
        value.pid,
        value.tgid,
        value.uid,
        value.gid,
        value.flags,
        value.mode,
        value.mount_id,
        value.device_major,
        value.device_minor,
        value.dirfd,
        value.result_errno,
        value.dpath_status,
        value.input_path_status,
        len(value.input_path),
        len(value.resolved_path),
        int(value.input_path_truncated),
        int(value.resolved_path_truncated),
        int(value.object_enriched),
        0,
        input_buffer,
        resolved_buffer,
        0,
        0,
    )


def decode_filesystem_open_calibration_record(
    payload: bytes,
) -> FilesystemOpenCalibrationRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if len(payload) != FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01:
        raise FilesystemOpenCalibrationValidationError(
            "binary record size is invalid"
        )
    fields = _RECORD.unpack(payload)
    if fields[:3] != (
        FILESYSTEM_OPEN_CALIBRATION_ABI_V01,
        FILESYSTEM_OPEN_CALIBRATION_RECORD_TYPE_V01,
        FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01,
    ):
        raise FilesystemOpenCalibrationValidationError(
            "binary record header is invalid"
        )
    if fields[31] != 0 or fields[34:] != (0, 0):
        raise FilesystemOpenCalibrationValidationError(
            "binary record reserved fields are nonzero"
        )
    input_length, resolved_length = fields[26:28]
    input_buffer, resolved_buffer = fields[32:34]
    if (
        input_length >= FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01
        or resolved_length >= FILESYSTEM_OPEN_CALIBRATION_PATH_CAPACITY_V01
        or any(input_buffer[input_length:])
        or any(resolved_buffer[resolved_length:])
    ):
        raise FilesystemOpenCalibrationValidationError(
            "binary path length or zero tail is invalid"
        )
    value = FilesystemOpenCalibrationRecord(
        entry_boot_ns=fields[3],
        object_boot_ns=fields[4],
        exit_boot_ns=fields[5],
        cgroup_id=fields[6],
        result=fields[7],
        mount_namespace_inode=fields[8],
        inode=fields[9],
        entry_cpu=fields[10],
        object_cpu=fields[11],
        exit_cpu=fields[12],
        pid=fields[13],
        tgid=fields[14],
        uid=fields[15],
        gid=fields[16],
        flags=fields[17],
        mode=fields[18],
        mount_id=fields[19],
        device_major=fields[20],
        device_minor=fields[21],
        dirfd=fields[22],
        result_errno=fields[23],
        dpath_status=fields[24],
        input_path_status=fields[25],
        input_path=input_buffer[:input_length],
        input_path_truncated=bool(fields[28]),
        resolved_path=resolved_buffer[:resolved_length],
        resolved_path_truncated=bool(fields[29]),
        object_enriched=bool(fields[30]),
    )
    if encode_filesystem_open_calibration_record(value) != payload:
        raise FilesystemOpenCalibrationValidationError(
            "binary record is not canonical"
        )
    return value
