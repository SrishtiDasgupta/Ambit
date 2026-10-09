from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemOperation,
    FilesystemSensorScopeMatch,
    FilesystemSensorStatus,
)
from src.ambit.storage.jsonl_filesystem_sensor_records import (
    FilesystemSensorRecordDecodeError,
    FilesystemSensorStreamValidationError,
    decode_filesystem_sensor_record,
    encode_filesystem_sensor_record,
    read_filesystem_sensor_stream,
    validate_filesystem_sensor_stream,
    write_filesystem_sensor_stream,
)
from tests.ambit.test_filesystem_sensor_records import (
    common,
    context,
    health,
    open_event,
)


def records():
    first = open_event()
    second = replace(
        first,
        common=replace(common(), sequence=2, boot_ns=120),
        operation=FilesystemOperation.QUERY_METADATA,
        access_modes=(),
        source="vfs_statx",
    )
    return (
        context(),
        health(FilesystemSensorStatus.STARTED),
        first,
        second,
        replace(
            health(),
            syscall_entries_observed=2,
            objects_enriched=2,
            syscall_exits_observed=2,
            kernel_operations_observed=2,
            ring_events_submitted=2,
            userspace_events_received=2,
            events_written=2,
        ),
    )


@pytest.mark.parametrize("record", records())
def test_records_round_trip_as_canonical_jsonl(record) -> None:
    payload = encode_filesystem_sensor_record(record)
    assert payload.endswith(b"\n")
    assert decode_filesystem_sensor_record(payload) == record
    assert encode_filesystem_sensor_record(decode_filesystem_sensor_record(payload)) == payload


def test_binary_paths_are_base64_not_lossy_text() -> None:
    value = open_event()
    ref = value.references[0]
    changed = replace(
        value,
        references=(replace(ref, path=replace(ref.path, path=b"/scratch/\xff")),),
    )
    data = json.loads(encode_filesystem_sensor_record(changed))
    encoded = data["payload"]["references"][0]["path"]["path"]
    assert encoded == {"data": "L3NjcmF0Y2gv/w==", "encoding": "base64"}


def test_decoder_rejects_unknown_fields_and_noncanonical_bytes() -> None:
    payload = encode_filesystem_sensor_record(open_event())
    data = json.loads(payload)
    data["payload"]["unknown"] = 1
    with pytest.raises(FilesystemSensorRecordDecodeError, match="unexpected"):
        decode_filesystem_sensor_record(
            (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(FilesystemSensorRecordDecodeError, match="canonical"):
        decode_filesystem_sensor_record(payload.replace(b'":', b'": ', 1))


def test_stream_requires_context_contiguous_events_and_terminal_health() -> None:
    value = records()
    assert validate_filesystem_sensor_stream(value) == value
    with pytest.raises(FilesystemSensorStreamValidationError, match="context"):
        validate_filesystem_sensor_stream(value[1:])
    with pytest.raises(FilesystemSensorStreamValidationError, match="sequence"):
        validate_filesystem_sensor_stream(
            (
                value[0],
                value[1],
                replace(value[2], common=replace(common(), sequence=2)),
                value[-1],
            )
        )
    with pytest.raises(FilesystemSensorStreamValidationError, match="terminal"):
        validate_filesystem_sensor_stream(value[:-1])


def test_stream_rejects_cross_instance_and_counter_disagreement() -> None:
    value = records()
    with pytest.raises(FilesystemSensorStreamValidationError, match="instance"):
        validate_filesystem_sensor_stream(
            (
                value[0],
                value[1],
                replace(
                    value[2],
                    common=replace(common(), sensor_instance_id="filesystem-sensor:other"),
                ),
                value[-1],
            )
        )
    with pytest.raises(FilesystemSensorStreamValidationError, match="event count"):
        validate_filesystem_sensor_stream(
            (
                *value[:-1],
                replace(
                    value[-1],
                    syscall_entries_observed=1,
                    objects_enriched=1,
                    syscall_exits_observed=1,
                    kernel_operations_observed=1,
                    ring_events_submitted=1,
                    userspace_events_received=1,
                    events_written=1,
                ),
            )
        )


def test_nonterminal_health_snapshots_are_monotonic() -> None:
    value = records()
    snapshot = replace(
        health(FilesystemSensorStatus.COUNTER_SNAPSHOT),
        boot_ns=115,
        kernel_operations_observed=1,
        ring_events_submitted=1,
        userspace_events_received=1,
        events_written=1,
    )
    stream = (value[0], value[1], value[2], snapshot, value[3], value[4])
    assert validate_filesystem_sensor_stream(stream) == stream
    with pytest.raises(FilesystemSensorStreamValidationError, match="monotonic"):
        validate_filesystem_sensor_stream(
            (
                *stream[:-1],
                replace(
                    stream[-1],
                    syscall_entries_observed=0,
                    objects_enriched=0,
                    syscall_exits_observed=0,
                    kernel_operations_observed=0,
                    ring_events_submitted=0,
                    userspace_events_received=0,
                    events_written=0,
                ),
            )
        )


def test_cross_cpu_event_timestamps_may_reorder_but_durable_sequence_may_not() -> None:
    value = records()
    reordered = (
        value[0],
        value[1],
        replace(value[2], common=replace(value[2].common, boot_ns=120, cpu=0)),
        replace(value[3], common=replace(value[3].common, boot_ns=119, cpu=1)),
        value[4],
    )
    assert validate_filesystem_sensor_stream(reordered) == reordered


def test_healthy_zero_event_stream_is_explicit_and_valid() -> None:
    stopped = replace(
        health(),
        syscall_entries_observed=0,
        objects_enriched=0,
        syscall_exits_observed=0,
        kernel_operations_observed=0,
        ring_events_submitted=0,
        userspace_events_received=0,
        events_written=0,
    )
    value = (context(), health(FilesystemSensorStatus.STARTED), stopped)
    assert validate_filesystem_sensor_stream(value) == value


def test_detected_ring_loss_is_a_valid_failed_stream_not_a_clean_stream() -> None:
    failed = replace(
        health(),
        status=FilesystemSensorStatus.FAILED,
        kernel_operations_observed=1,
        ring_events_submitted=0,
        ring_reservation_failures=1,
        userspace_events_received=0,
        events_written=0,
        error_code="ring-reservation-loss",
    )
    value = (context(), health(FilesystemSensorStatus.STARTED), failed)
    assert validate_filesystem_sensor_stream(value) == value


def test_exact_scope_rejects_an_event_from_another_cgroup() -> None:
    scoped_context = replace(
        context(), scope_match=FilesystemSensorScopeMatch.EXACT
    )
    outside = replace(
        open_event(), common=replace(common(), cgroup_id=43)
    )
    terminal = health()
    with pytest.raises(FilesystemSensorStreamValidationError, match="wrong cgroup"):
        validate_filesystem_sensor_stream(
            (
                scoped_context,
                health(FilesystemSensorStatus.STARTED),
                outside,
                terminal,
            )
        )


def test_write_once_stream_is_private_and_round_trips(tmp_path: Path) -> None:
    destination = tmp_path / "filesystem.jsonl"
    write_filesystem_sensor_stream(destination, records())
    assert destination.stat().st_mode & 0o777 == 0o600
    assert read_filesystem_sensor_stream(destination) == records()
    with pytest.raises(FileExistsError):
        write_filesystem_sensor_stream(destination, records())

    link = tmp_path / "link.jsonl"
    link.symlink_to(destination)
    with pytest.raises(FilesystemSensorRecordDecodeError, match="regular"):
        read_filesystem_sensor_stream(link)
