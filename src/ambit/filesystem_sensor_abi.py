"""Strict production filesystem-open ring-buffer ABI and semantic projection."""

from __future__ import annotations

import errno
import struct
from dataclasses import dataclass

from .schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemEventCommon,
    FilesystemObjectIdentity,
    FilesystemObjectReference,
    FilesystemOperation,
    FilesystemOperationEvent,
    FilesystemOperationOutcome,
    FilesystemPathObservation,
    FilesystemPathResolution,
    FilesystemReferenceRole,
)


FILESYSTEM_SENSOR_ABI_V01 = 1
FILESYSTEM_SENSOR_OPEN_RECORD_V01 = 1
FILESYSTEM_SENSOR_RECORD_BYTES_V01 = 672
FILESYSTEM_SENSOR_PATH_CAPACITY_V01 = 256
FILESYSTEM_SENSOR_COMM_CAPACITY_V01 = 16

_RECORD = struct.Struct(
    "<HHI" "QQQQqQQ" "IIIIIIIIIIII" "iiii" "HH" "BBBB"
    "16s256s256s" "II"
)
assert _RECORD.size == FILESYSTEM_SENSOR_RECORD_BYTES_V01


class FilesystemSensorAbiError(ValueError):
    """Raised when a production filesystem ring record is not canonical."""


def _bounded(value: int, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise FilesystemSensorAbiError(f"{field} is invalid")
    return value


def _raw_bytes(value: bytes, field: str, capacity: int, *, empty: bool = False) -> bytes:
    if not isinstance(value, bytes) or len(value) > capacity or b"\0" in value:
        raise FilesystemSensorAbiError(f"{field} is invalid")
    if not empty and not value:
        raise FilesystemSensorAbiError(f"{field} is empty")
    return value


@dataclass(frozen=True)
class FilesystemOpenRawRecord:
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
    comm: bytes
    input_path: bytes
    input_path_truncated: bool
    resolved_path: bytes
    resolved_path_truncated: bool
    object_enriched: bool

    def __post_init__(self) -> None:
        for field in ("entry_boot_ns", "exit_boot_ns", "cgroup_id"):
            _bounded(getattr(self, field), field, 1, (1 << 64) - 1)
        for field in ("object_boot_ns", "mount_namespace_inode", "inode"):
            _bounded(getattr(self, field), field, 0, (1 << 64) - 1)
        _bounded(self.result, "result", -(1 << 63), (1 << 63) - 1)
        for field in (
            "entry_cpu", "object_cpu", "exit_cpu", "pid", "tgid", "uid", "gid",
            "flags", "mode", "mount_id", "device_major", "device_minor",
        ):
            _bounded(getattr(self, field), field, 0, (1 << 32) - 1)
        _bounded(self.dirfd, "dirfd", -(1 << 31), (1 << 31) - 1)
        _bounded(self.result_errno, "result_errno", 0, 4095)
        _bounded(self.dpath_status, "dpath_status", -(1 << 31), (1 << 31) - 1)
        _bounded(self.input_path_status, "input_path_status", -(1 << 31), (1 << 31) - 1)
        _raw_bytes(self.comm, "comm", FILESYSTEM_SENSOR_COMM_CAPACITY_V01)
        _raw_bytes(
            self.input_path,
            "input_path",
            FILESYSTEM_SENSOR_PATH_CAPACITY_V01 - 1,
            empty=self.input_path_status <= 0,
        )
        _raw_bytes(
            self.resolved_path,
            "resolved_path",
            FILESYSTEM_SENSOR_PATH_CAPACITY_V01 - 1,
            empty=self.dpath_status <= 0,
        )
        for field in ("input_path_truncated", "resolved_path_truncated", "object_enriched"):
            if not isinstance(getattr(self, field), bool):
                raise FilesystemSensorAbiError(f"{field} is invalid")
        if self.pid == 0 or self.tgid == 0 or self.entry_boot_ns > self.exit_boot_ns:
            raise FilesystemSensorAbiError("process identity or event ordering is invalid")
        if self.result_errno != (0 if self.result >= 0 else -self.result):
            raise FilesystemSensorAbiError("result and errno disagree")
        if self.input_path_status > 0:
            expected_input = (
                FILESYSTEM_SENSOR_PATH_CAPACITY_V01
                if self.input_path_truncated else len(self.input_path) + 1
            )
            if self.input_path_status != expected_input:
                raise FilesystemSensorAbiError("input path status is inconsistent")
        elif self.input_path or self.input_path_truncated:
            raise FilesystemSensorAbiError("failed input path read contains data")
        object_values = (
            self.object_boot_ns, self.mount_namespace_inode, self.inode, self.object_cpu,
            self.mount_id, self.device_major, self.device_minor, self.dpath_status,
            len(self.resolved_path),
        )
        if self.object_enriched:
            if (
                not self.entry_boot_ns <= self.object_boot_ns <= self.exit_boot_ns
                or self.mount_namespace_inode == 0 or self.inode == 0 or self.mount_id == 0
            ):
                raise FilesystemSensorAbiError("object enrichment is inconsistent")
            if self.dpath_status > 0:
                if (
                    not self.resolved_path
                    or self.dpath_status != len(self.resolved_path) + 1
                    or self.resolved_path_truncated
                ):
                    raise FilesystemSensorAbiError(
                        "resolved object path is inconsistent"
                    )
            elif (
                self.dpath_status < -4095
                or self.dpath_status == 0
                or self.resolved_path
                or self.resolved_path_truncated
            ):
                raise FilesystemSensorAbiError(
                    "unavailable resolved object path is inconsistent"
                )
        elif any(object_values) or self.resolved_path_truncated:
            raise FilesystemSensorAbiError("absent object enrichment contains data")


def encode_filesystem_open_record(value: FilesystemOpenRawRecord) -> bytes:
    if not isinstance(value, FilesystemOpenRawRecord):
        raise TypeError("value must be FilesystemOpenRawRecord")
    return _RECORD.pack(
        FILESYSTEM_SENSOR_ABI_V01, FILESYSTEM_SENSOR_OPEN_RECORD_V01,
        FILESYSTEM_SENSOR_RECORD_BYTES_V01,
        value.entry_boot_ns, value.object_boot_ns, value.exit_boot_ns, value.cgroup_id,
        value.result, value.mount_namespace_inode, value.inode,
        value.entry_cpu, value.object_cpu, value.exit_cpu, value.pid, value.tgid,
        value.uid, value.gid, value.flags, value.mode, value.mount_id,
        value.device_major, value.device_minor,
        value.dirfd, value.result_errno, value.dpath_status, value.input_path_status,
        len(value.input_path), len(value.resolved_path),
        int(value.input_path_truncated), int(value.resolved_path_truncated),
        int(value.object_enriched), len(value.comm),
        value.comm.ljust(FILESYSTEM_SENSOR_COMM_CAPACITY_V01, b"\0"),
        value.input_path.ljust(FILESYSTEM_SENSOR_PATH_CAPACITY_V01, b"\0"),
        value.resolved_path.ljust(FILESYSTEM_SENSOR_PATH_CAPACITY_V01, b"\0"),
        0, 0,
    )


def decode_filesystem_open_record(payload: bytes) -> FilesystemOpenRawRecord:
    if not isinstance(payload, bytes) or len(payload) != FILESYSTEM_SENSOR_RECORD_BYTES_V01:
        raise FilesystemSensorAbiError("record size is invalid")
    fields = _RECORD.unpack(payload)
    if fields[:3] != (
        FILESYSTEM_SENSOR_ABI_V01,
        FILESYSTEM_SENSOR_OPEN_RECORD_V01,
        FILESYSTEM_SENSOR_RECORD_BYTES_V01,
    ):
        raise FilesystemSensorAbiError("record header is invalid")
    if fields[35:] != (0, 0):
        raise FilesystemSensorAbiError("reserved fields are nonzero")
    input_length, resolved_length = fields[26:28]
    input_truncated, resolved_truncated, enriched, comm_length = fields[28:32]
    comm_buffer, input_buffer, resolved_buffer = fields[32:35]
    if (
        comm_length == 0 or comm_length > FILESYSTEM_SENSOR_COMM_CAPACITY_V01
        or input_length >= FILESYSTEM_SENSOR_PATH_CAPACITY_V01
        or resolved_length >= FILESYSTEM_SENSOR_PATH_CAPACITY_V01
        or any(comm_buffer[comm_length:])
        or any(input_buffer[input_length:])
        or any(resolved_buffer[resolved_length:])
    ):
        raise FilesystemSensorAbiError("binary path tail or length is invalid")
    if input_truncated > 1 or resolved_truncated > 1 or enriched > 1:
        raise FilesystemSensorAbiError("binary boolean is invalid")
    return FilesystemOpenRawRecord(
        entry_boot_ns=fields[3], object_boot_ns=fields[4], exit_boot_ns=fields[5],
        cgroup_id=fields[6], result=fields[7], mount_namespace_inode=fields[8],
        inode=fields[9], entry_cpu=fields[10], object_cpu=fields[11],
        exit_cpu=fields[12], pid=fields[13], tgid=fields[14], uid=fields[15],
        gid=fields[16], flags=fields[17], mode=fields[18], mount_id=fields[19],
        device_major=fields[20], device_minor=fields[21], dirfd=fields[22],
        result_errno=fields[23], dpath_status=fields[24], input_path_status=fields[25],
        comm=comm_buffer[:comm_length], input_path=input_buffer[:input_length],
        input_path_truncated=bool(input_truncated),
        resolved_path=resolved_buffer[:resolved_length],
        resolved_path_truncated=bool(resolved_truncated), object_enriched=bool(enriched),
    )


def _access_modes(flags: int) -> tuple[FilesystemAccessMode, ...]:
    # The v0.1 producer records Linux asm-generic open bits (qualified x86-64
    # deployment), not the analysis host's libc constants. macOS differs.
    path_flag, tmpfile_flag = 0x200000, 0x410000
    temporary = flags & tmpfile_flag == tmpfile_flag
    modes: list[FilesystemAccessMode] = []
    if flags & path_flag:
        modes.append(FilesystemAccessMode.PATH_REFERENCE)
    else:
        access = flags & 0x3
        if access in (0, 2):
            modes.append(FilesystemAccessMode.READ)
        if access in (1, 2):
            modes.append(FilesystemAccessMode.WRITE)
    for flag, mode in (
        (0x400, FilesystemAccessMode.APPEND),
        (0x200, FilesystemAccessMode.TRUNCATE),
        (0x40, FilesystemAccessMode.CREATE),
        (0x80, FilesystemAccessMode.EXCLUSIVE),
        (0x10000, FilesystemAccessMode.DIRECTORY),
        (0x20000, FilesystemAccessMode.NOFOLLOW),
    ):
        # O_TMPFILE contains O_DIRECTORY but opens a new unnamed regular file.
        # Its O_EXCL bit prohibits linking, not ordinary exclusive path creation.
        if temporary and mode in (FilesystemAccessMode.EXCLUSIVE, FilesystemAccessMode.DIRECTORY):
            continue
        if flags & flag:
            modes.append(mode)
    if temporary and FilesystemAccessMode.CREATE not in modes:
        modes.append(FilesystemAccessMode.CREATE)
    return tuple(modes)


def project_filesystem_open_event(
    value: FilesystemOpenRawRecord,
    sensor_instance_id: str,
    sequence: int,
) -> FilesystemOperationEvent:
    if value.resolved_path.startswith(b"/"):
        path = FilesystemPathObservation(
            FilesystemPathResolution.KERNEL_ABSOLUTE,
            value.resolved_path,
            None,
            value.resolved_path_truncated,
        )
    elif value.input_path:
        # bpf_d_path() may render namespace handles and other pseudo objects as
        # e.g. ``mnt:[4026532316]``.  Those bytes are kernel evidence retained
        # in the raw record, but they are not an absolute filesystem pathname
        # and must not be relabelled as one in the semantic projection.
        absolute = value.input_path.startswith(b"/")
        path = FilesystemPathObservation(
            FilesystemPathResolution.USER_ABSOLUTE if absolute
            else FilesystemPathResolution.USER_RELATIVE,
            value.input_path,
            None if absolute else value.dirfd,
            value.input_path_truncated,
        )
    else:
        path = FilesystemPathObservation(
            FilesystemPathResolution.UNAVAILABLE,
            None,
            None,
            False,
        )
    if value.object_enriched:
        identity = FilesystemObjectIdentity(
            value.mount_namespace_inode, value.mount_id,
            value.device_major, value.device_minor, value.inode,
        )
    else:
        identity = None
    if value.result >= 0:
        outcome = FilesystemOperationOutcome.SUCCEEDED
    elif value.result_errno in (errno.EPERM, errno.EACCES):
        outcome = FilesystemOperationOutcome.DENIED
    else:
        outcome = FilesystemOperationOutcome.FAILED
    return FilesystemOperationEvent(
        common=FilesystemEventCommon(
            sensor_instance_id=sensor_instance_id,
            sequence=sequence,
            boot_ns=value.entry_boot_ns,
            cpu=value.entry_cpu,
            cgroup_id=value.cgroup_id,
            pid=value.pid,
            tgid=value.tgid,
            uid=value.uid,
            gid=value.gid,
            comm=value.comm,
        ),
        operation=FilesystemOperation.OPEN,
        outcome=outcome,
        errno=value.result_errno,
        references=(FilesystemObjectReference(FilesystemReferenceRole.TARGET, path, identity),),
        access_modes=_access_modes(value.flags),
        bytes_transferred=None,
        source="ebpf:sys_enter_openat+security_file_open+sys_exit_openat",
    )
