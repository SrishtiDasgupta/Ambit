from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.filesystem_open_calibration import (
    FILESYSTEM_OPEN_CALIBRATION_ABI_V01,
    FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01,
    FilesystemOpenCalibrationRecord,
    FilesystemOpenCalibrationValidationError,
    decode_filesystem_open_calibration_record,
    encode_filesystem_open_calibration_record,
)


def record() -> FilesystemOpenCalibrationRecord:
    return FilesystemOpenCalibrationRecord(
        entry_boot_ns=100,
        object_boot_ns=110,
        exit_boot_ns=120,
        cgroup_id=55,
        result=7,
        mount_namespace_inode=900,
        inode=901,
        entry_cpu=0,
        object_cpu=1,
        exit_cpu=0,
        pid=123,
        tgid=123,
        uid=1000,
        gid=1000,
        flags=0x80000,
        mode=0,
        mount_id=42,
        device_major=8,
        device_minor=1,
        dirfd=-100,
        result_errno=0,
        dpath_status=17,
        input_path_status=17,
        input_path=b"/tmp/ambit-input",
        input_path_truncated=False,
        resolved_path=b"/tmp/ambit-input",
        resolved_path_truncated=False,
        object_enriched=True,
    )


def test_binary_record_is_exactly_sized_canonical_and_round_trips() -> None:
    value = record()
    payload = encode_filesystem_open_calibration_record(value)

    assert FILESYSTEM_OPEN_CALIBRATION_ABI_V01 == 1
    assert len(payload) == FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01 == 656
    assert decode_filesystem_open_calibration_record(payload) == value
    with pytest.raises(FilesystemOpenCalibrationValidationError, match="size"):
        decode_filesystem_open_calibration_record(payload[:-1])


def test_success_requires_ordered_join_and_complete_object_identity() -> None:
    value = record()
    for changes in (
        {"object_boot_ns": 99},
        {"exit_boot_ns": 109},
        {"result_errno": 13},
        {"object_enriched": False},
        {"resolved_path": b""},
        {"inode": 0},
        {"mount_id": 0},
        {"mount_namespace_inode": 0},
    ):
        with pytest.raises(FilesystemOpenCalibrationValidationError):
            replace(value, **changes)


def test_failed_open_may_lack_object_enrichment_but_retains_attempt() -> None:
    value = replace(
        record(),
        object_boot_ns=0,
        object_cpu=0,
        result=-2,
        result_errno=2,
        mount_namespace_inode=0,
        inode=0,
        mount_id=0,
        device_major=0,
        device_minor=0,
        dpath_status=0,
        resolved_path=b"",
        object_enriched=False,
    )

    assert decode_filesystem_open_calibration_record(
        encode_filesystem_open_calibration_record(value)
    ) == value


def test_paths_are_raw_bytes_bounded_and_truncation_is_explicit() -> None:
    value = record()
    binary_path = b"/tmp/non-utf8-\xff"
    assert replace(
        value,
        input_path=binary_path,
        input_path_status=len(binary_path) + 1,
    ).input_path == binary_path
    with pytest.raises(FilesystemOpenCalibrationValidationError, match="capacity"):
        replace(value, input_path=b"x" * 256)
    with pytest.raises(FilesystemOpenCalibrationValidationError, match="truncated"):
        replace(value, input_path_truncated=True, input_path=b"short")

