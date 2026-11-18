from __future__ import annotations

import errno
import os
from dataclasses import replace

import pytest

from src.ambit.filesystem_sensor_abi import (
    FilesystemOpenRawRecord,
    FilesystemSensorAbiError,
    decode_filesystem_open_record,
    encode_filesystem_open_record,
    project_filesystem_open_event,
)
from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemOperationOutcome,
    FilesystemPathResolution,
)


def raw_record(*, result: int = 3, enriched: bool = True) -> FilesystemOpenRawRecord:
    path = b"/tmp/ambit-production-input"
    return FilesystemOpenRawRecord(
        entry_boot_ns=10,
        object_boot_ns=11 if enriched else 0,
        exit_boot_ns=12,
        cgroup_id=99,
        result=result,
        mount_namespace_inode=4026531841 if enriched else 0,
        inode=123 if enriched else 0,
        entry_cpu=0,
        object_cpu=1 if enriched else 0,
        exit_cpu=1,
        pid=44,
        tgid=44,
        uid=1000,
        gid=1000,
        flags=os.O_RDONLY | os.O_CLOEXEC,
        mode=0,
        mount_id=7 if enriched else 0,
        device_major=0,
        device_minor=49 if enriched else 0,
        dirfd=-100,
        result_errno=0 if result >= 0 else -result,
        dpath_status=len(path) + 1 if enriched else 0,
        input_path_status=len(path) + 1,
        comm=b"worker",
        input_path=path,
        input_path_truncated=False,
        resolved_path=path if enriched else b"",
        resolved_path_truncated=False,
        object_enriched=enriched,
    )


def test_successful_open_round_trips_and_projects_to_semantic_event() -> None:
    raw = raw_record()
    encoded = encode_filesystem_open_record(raw)

    assert len(encoded) == 672
    assert decode_filesystem_open_record(encoded) == raw
    event = project_filesystem_open_event(raw, "filesystem:test", 1)
    assert event.outcome is FilesystemOperationOutcome.SUCCEEDED
    assert event.references[0].path.resolution is FilesystemPathResolution.KERNEL_ABSOLUTE
    assert event.references[0].object_identity is not None
    assert event.access_modes == (FilesystemAccessMode.READ,)


@pytest.mark.parametrize('result', [6, -errno.EACCES])
def test_saved_linux_unnamed_temporary_open_preserves_creation_and_actual_outcome(result):
    # Exact flag value retained on all fourteen hosts; never use Mac flag values.
    raw = replace(raw_record(result=result, enriched=result >= 0), flags=0x410082)
    decoded = decode_filesystem_open_record(encode_filesystem_open_record(raw))
    event = project_filesystem_open_event(decoded, 'filesystem:test', 1)
    assert decoded.flags == 0x410082
    assert set(event.access_modes) == {FilesystemAccessMode.READ, FilesystemAccessMode.WRITE,
                                      FilesystemAccessMode.CREATE}
    assert event.outcome is (FilesystemOperationOutcome.SUCCEEDED if result >= 0
                            else FilesystemOperationOutcome.DENIED)
    assert event.errno == (0 if result >= 0 else -result)


def test_linux_flag_projection_is_independent_of_the_reader_host():
    flags_to_modes = [
        (0x200000, {FilesystemAccessMode.PATH_REFERENCE}),
        (0x10000, {FilesystemAccessMode.READ, FilesystemAccessMode.DIRECTORY}),
        (0x20000, {FilesystemAccessMode.READ, FilesystemAccessMode.NOFOLLOW}),
        (0x441, {FilesystemAccessMode.WRITE, FilesystemAccessMode.CREATE, FilesystemAccessMode.APPEND}),
        (0x81, {FilesystemAccessMode.WRITE, FilesystemAccessMode.EXCLUSIVE}),
    ]
    for flags, expected in flags_to_modes:
        event = project_filesystem_open_event(replace(raw_record(), flags=flags), 'filesystem:test', 1)
        assert set(event.access_modes) == expected


def test_missing_open_is_preserved_as_failed_attempt_without_object_identity() -> None:
    raw = raw_record(result=-errno.ENOENT, enriched=False)
    event = project_filesystem_open_event(raw, "filesystem:test", 2)

    assert event.outcome is FilesystemOperationOutcome.FAILED
    assert event.errno == errno.ENOENT
    assert event.references[0].object_identity is None
    assert event.references[0].path.resolution is FilesystemPathResolution.USER_ABSOLUTE


def test_unreadable_path_is_preserved_as_failed_attempt_with_unavailable_path() -> None:
    value = raw_record(result=-errno.EFAULT, enriched=False)
    value = value.__class__(
        **{**value.__dict__, "input_path": b"", "input_path_status": -errno.EFAULT}
    )

    decoded = decode_filesystem_open_record(encode_filesystem_open_record(value))
    event = project_filesystem_open_event(decoded, "filesystem:test", 3)

    assert event.outcome is FilesystemOperationOutcome.FAILED
    assert event.references[0].path.resolution is FilesystemPathResolution.UNAVAILABLE
    assert event.references[0].path.path is None


def test_success_without_observed_resource_is_retained_without_invented_identity():
    raw = replace(raw_record(result=6, enriched=False), input_path=b'', input_path_status=-errno.EFAULT)
    event = project_filesystem_open_event(decode_filesystem_open_record(encode_filesystem_open_record(raw)),
                                          'filesystem:test', 1)
    assert event.outcome is FilesystemOperationOutcome.SUCCEEDED
    assert event.errno == 0
    assert event.references[0].path.resolution is FilesystemPathResolution.UNAVAILABLE
    assert event.references[0].object_identity is None


def test_noncanonical_binary_tail_is_rejected() -> None:
    encoded = bytearray(encode_filesystem_open_record(raw_record()))
    encoded[152 + len(raw_record().input_path) + 1] = 1
    with pytest.raises(FilesystemSensorAbiError, match="path tail"):
        decode_filesystem_open_record(bytes(encoded))


def test_long_input_retains_object_identity_when_resolved_path_is_unavailable() -> None:
    value = raw_record()
    value = value.__class__(
        **{
            **value.__dict__,
            "dpath_status": -errno.ENAMETOOLONG,
            "input_path": b"/" + b"x" * 254,
            "input_path_status": 256,
            "input_path_truncated": True,
            "resolved_path": b"",
        }
    )

    decoded = decode_filesystem_open_record(encode_filesystem_open_record(value))
    event = project_filesystem_open_event(decoded, "filesystem:test", 4)

    assert event.references[0].path.resolution is FilesystemPathResolution.USER_ABSOLUTE
    assert event.references[0].path.truncated is True
    assert event.references[0].object_identity is not None


@pytest.mark.parametrize(
    ("input_path", "resolved_path", "expected_resolution", "expected_path"),
    (
        (
            b"ns/mnt",
            b"mnt:[4026532316]",
            FilesystemPathResolution.USER_RELATIVE,
            b"ns/mnt",
        ),
        (
            b"/proc/self/ns/user",
            b"user:[4026532313]",
            FilesystemPathResolution.USER_ABSOLUTE,
            b"/proc/self/ns/user",
        ),
    ),
)
def test_nonabsolute_kernel_rendering_falls_back_to_exact_userspace_path(
    input_path: bytes,
    resolved_path: bytes,
    expected_resolution: FilesystemPathResolution,
    expected_path: bytes,
) -> None:
    value = raw_record()
    value = value.__class__(
        **{
            **value.__dict__,
            "input_path": input_path,
            "input_path_status": len(input_path) + 1,
            "resolved_path": resolved_path,
            "dpath_status": len(resolved_path) + 1,
        }
    )

    event = project_filesystem_open_event(
        decode_filesystem_open_record(encode_filesystem_open_record(value)),
        "filesystem:test",
        5,
    )

    assert event.references[0].path.resolution is expected_resolution
    assert event.references[0].path.path == expected_path
    assert event.references[0].object_identity is not None

