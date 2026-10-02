from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

import src.ambit.storage as storage
from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ExitEvent,
    ForkEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    PROCESS_SENSOR_JSONL_SCHEMA_V01,
    ProcessSensorRecordDecodeError,
    ProcessSensorStreamAlreadyExistsError,
    ProcessSensorStreamValidationError,
    decode_process_sensor_record_line,
    encode_process_sensor_record,
    read_process_sensor_stream,
    validate_process_sensor_stream,
    write_process_sensor_stream,
)


SENSOR_ID = "process-sensor:292742ba-1227-4ef5-972e-12856c2032cd:1"
BOOT_ID = "292742ba-1227-4ef5-972e-12856c2032cd"
NOW = datetime(2026, 10, 2, 10, 0, tzinfo=timezone.utc)


def context() -> ProcessSensorContext:
    return ProcessSensorContext(
        sensor_instance_id=SENSOR_ID,
        cluster_name="white-lion",
        node_name="white-lion-node3",
        collector_pid=2_401,
        collector_euid=0,
        boot_id=BOOT_ID,
        sensor_name="ambit-process-lifecycle-sensor",
        sensor_version="0.1",
        sensor_binary_sha256="a" * 64,
        kernel_release="5.15.0-194-generic",
        btf_sha256="b" * 64,
        scope_type=ProcessSensorScopeType.CGROUP_V2,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        target_cgroup_id=4_182,
        target_cgroup_path="/system.slice/slurmstepd.scope/job_14109/step_0",
        started_at_utc=NOW,
        started_boot_ns=100,
    )


def common(sequence: int, *, boot_ns: int | None = None) -> ProcessEventCommon:
    return ProcessEventCommon(
        sensor_instance_id=SENSOR_ID,
        sequence=sequence,
        boot_ns=100 + sequence if boot_ns is None else boot_ns,
        cpu=sequence % 2,
        cgroup_id=4_182,
        pid=1_260,
        tgid=1_260,
        uid=1_001,
        gid=1_001,
        comm=b"worker\xff",
    )


def fork(sequence: int = 1) -> ProcessLifecycleEvent:
    return ProcessLifecycleEvent(
        common=common(sequence),
        event_kind=ProcessEventKind.FORK,
        event=ForkEvent(1_200, 1_260, b"apptainer", b"worker\xff"),
    )


def execute(sequence: int = 2) -> ProcessLifecycleEvent:
    return ProcessLifecycleEvent(
        common=common(sequence),
        event_kind=ProcessEventKind.EXEC,
        event=ExecEvent(1_260, 1_261, b"/opt/worker-\xff", True),
    )


def exit_event(sequence: int = 3) -> ProcessLifecycleEvent:
    return ProcessLifecycleEvent(
        common=common(sequence),
        event_kind=ProcessEventKind.EXIT,
        event=ExitEvent(1_260, b"worker\xff", 120),
    )


def health(
    status: ProcessSensorStatus,
    *,
    boot_ns: int,
    observed: int,
    submitted: int,
    reserve_failures: int,
    received: int,
    rejected: int,
    written: int,
    write_failures: int,
    error_code: str | None = None,
) -> ProcessSensorHealth:
    return ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=status,
        boot_ns=boot_ns,
        kernel_events_observed=observed,
        ring_events_submitted=submitted,
        ring_reservation_failures=reserve_failures,
        userspace_events_received=received,
        abi_records_rejected=rejected,
        events_written=written,
        userspace_write_failures=write_failures,
        error_code=error_code,
    )


def started() -> ProcessSensorHealth:
    return health(
        ProcessSensorStatus.STARTED,
        boot_ns=100,
        observed=0,
        submitted=0,
        reserve_failures=0,
        received=0,
        rejected=0,
        written=0,
        write_failures=0,
    )


def snapshot() -> ProcessSensorHealth:
    return health(
        ProcessSensorStatus.COUNTER_SNAPSHOT,
        boot_ns=104,
        observed=3,
        submitted=2,
        reserve_failures=1,
        received=2,
        rejected=0,
        written=2,
        write_failures=0,
    )


def stopped() -> ProcessSensorHealth:
    return health(
        ProcessSensorStatus.STOPPED,
        boot_ns=105,
        observed=4,
        submitted=3,
        reserve_failures=1,
        received=3,
        rejected=0,
        written=3,
        write_failures=0,
    )


def failed_with_rejection() -> ProcessSensorHealth:
    return health(
        ProcessSensorStatus.FAILED,
        boot_ns=105,
        observed=5,
        submitted=4,
        reserve_failures=1,
        received=4,
        rejected=1,
        written=3,
        write_failures=0,
        error_code="abi-record-rejected",
    )


def complete_records() -> tuple[object, ...]:
    return (
        context(),
        started(),
        fork(),
        execute(),
        snapshot(),
        exit_event(),
        stopped(),
    )


@pytest.mark.parametrize(
    "record",
    [
        context(),
        started(),
        fork(),
        execute(),
        exit_event(),
        stopped(),
        failed_with_rejection(),
    ],
)
def test_each_record_round_trips_without_type_or_byte_loss(record: object) -> None:
    encoded = encode_process_sensor_record(record)
    decoded = decode_process_sensor_record_line(encoded)

    assert decoded == record
    if isinstance(decoded, ProcessLifecycleEvent):
        assert isinstance(decoded.common.comm, bytes)


def test_encoding_has_exact_root_shape_and_explicit_jsonl_version() -> None:
    decoded = json.loads(encode_process_sensor_record(execute()))

    assert set(decoded) == {"schema_version", "record_kind", "payload"}
    assert decoded["schema_version"] == PROCESS_SENSOR_JSONL_SCHEMA_V01
    assert decoded["record_kind"] == "event"
    assert set(decoded["payload"]) == {"common", "event_kind", "event"}
    assert decoded["payload"]["common"]["comm"] == {
        "encoding": "base64",
        "data": "d29ya2Vy/w==",
    }
    assert decoded["payload"]["event"]["filename"] == {
        "encoding": "base64",
        "data": "L29wdC93b3JrZXIt/w==",
    }


def test_health_encoding_includes_explicit_abi_rejection_count() -> None:
    decoded = json.loads(encode_process_sensor_record(failed_with_rejection()))

    assert decoded["payload"]["abi_records_rejected"] == 1


def test_context_encoding_preserves_raw_collection_scope() -> None:
    payload = json.loads(encode_process_sensor_record(context()))["payload"]

    assert payload["scope_type"] == "cgroup_v2"
    assert payload["scope_match"] == "target_and_descendants"
    assert payload["ring_buffer_capacity_bytes"] == 1 << 20
    assert payload["drain_interval_microseconds"] == 10_000
    assert payload["target_cgroup_id"] == 4_182
    assert payload["target_cgroup_path"] == (
        "/system.slice/slurmstepd.scope/job_14109/step_0"
    )
    assert payload["collector_pid"] == 2_401
    assert payload["collector_euid"] == 0


def test_encoding_is_canonical_newline_terminated_and_deterministic() -> None:
    first = encode_process_sensor_record(execute())
    second = encode_process_sensor_record(execute())

    assert first == second
    assert first.endswith(b"\n")
    assert b" " not in first


def test_complete_stream_round_trips_in_evidence_order(tmp_path: Path) -> None:
    path = tmp_path / "process-events.jsonl"
    expected = complete_records()

    write_process_sensor_stream(path, expected)

    assert read_process_sensor_stream(path) == expected


def test_failed_stream_preserves_explained_decoder_loss(tmp_path: Path) -> None:
    path = tmp_path / "failed-process-events.jsonl"
    records = (*complete_records()[:-1], failed_with_rejection())

    write_process_sensor_stream(path, records)

    assert read_process_sensor_stream(path) == records


def test_writer_is_deterministic_without_sorting_evidence(tmp_path: Path) -> None:
    first = tmp_path / "first.jsonl"
    second = tmp_path / "second.jsonl"

    write_process_sensor_stream(first, complete_records())
    write_process_sensor_stream(second, complete_records())

    assert first.read_bytes() == second.read_bytes()
    lines = first.read_bytes().splitlines()
    assert json.loads(lines[0])["record_kind"] == "context"
    assert json.loads(lines[1])["payload"]["status"] == "started"
    assert json.loads(lines[-1])["payload"]["status"] == "stopped"


def test_incomplete_stream_requires_explicit_permission(tmp_path: Path) -> None:
    incomplete = complete_records()[:-1]
    path = tmp_path / "incomplete.jsonl"

    with pytest.raises(ProcessSensorStreamValidationError, match="terminal"):
        write_process_sensor_stream(path, incomplete)

    write_process_sensor_stream(path, incomplete, require_terminal=False)
    assert read_process_sensor_stream(path, require_terminal=False) == incomplete
    with pytest.raises(ProcessSensorStreamValidationError, match="terminal"):
        read_process_sensor_stream(path, require_terminal=True)


def test_context_must_be_first_and_started_health_second() -> None:
    records = complete_records()
    with pytest.raises(ProcessSensorStreamValidationError, match="context.*first"):
        validate_process_sensor_stream(records[1:])
    with pytest.raises(ProcessSensorStreamValidationError, match="started.*second"):
        validate_process_sensor_stream((records[0], records[2], *records[3:]))


def test_all_records_must_share_sensor_instance() -> None:
    records = list(complete_records())
    records[2] = replace(
        fork(),
        common=replace(fork().common, sensor_instance_id="other-sensor"),
    )

    with pytest.raises(ProcessSensorStreamValidationError, match="sensor_instance"):
        validate_process_sensor_stream(tuple(records))


def test_event_sequence_must_be_strictly_increasing_but_may_have_gaps() -> None:
    records = (context(), started(), fork(1), execute(3), stopped())
    terminal = replace(
        stopped(),
        kernel_events_observed=3,
        ring_events_submitted=2,
        userspace_events_received=2,
        events_written=2,
    )
    validate_process_sensor_stream((*records[:-1], terminal))

    with pytest.raises(ProcessSensorStreamValidationError, match="sequence"):
        validate_process_sensor_stream(
            (context(), started(), fork(2), execute(2), terminal)
        )


def test_health_counters_cannot_decrease_in_stream_order() -> None:
    later_lower = replace(snapshot(), kernel_events_observed=2)
    records = (context(), started(), snapshot(), later_lower, stopped())

    with pytest.raises(ProcessSensorStreamValidationError, match="decrease"):
        validate_process_sensor_stream(records)


def test_terminal_record_must_be_last_and_unique() -> None:
    with pytest.raises(ProcessSensorStreamValidationError, match="terminal.*last"):
        validate_process_sensor_stream(
            (context(), started(), fork(), stopped(), execute())
        )
    with pytest.raises(ProcessSensorStreamValidationError, match="terminal"):
        validate_process_sensor_stream(
            (context(), started(), stopped(), stopped())
        )


def test_terminal_written_count_must_equal_event_lines() -> None:
    terminal = replace(failed_with_rejection(), events_written=2)

    with pytest.raises(ProcessSensorStreamValidationError, match="events_written"):
        validate_process_sensor_stream((*complete_records()[:-1], terminal))


def test_record_boot_time_cannot_predate_sensor_start() -> None:
    too_early = replace(fork(), common=common(1, boot_ns=99))

    with pytest.raises(ProcessSensorStreamValidationError, match="started_boot_ns"):
        validate_process_sensor_stream(
            (context(), started(), too_early), require_terminal=False
        )


def test_writer_never_overwrites_and_requires_existing_parent(
    tmp_path: Path,
) -> None:
    existing = tmp_path / "existing.jsonl"
    existing.write_text("original", encoding="utf-8")
    with pytest.raises(ProcessSensorStreamAlreadyExistsError):
        write_process_sensor_stream(existing, complete_records())
    assert existing.read_text(encoding="utf-8") == "original"

    missing = tmp_path / "missing" / "stream.jsonl"
    with pytest.raises(FileNotFoundError):
        write_process_sensor_stream(missing, complete_records())


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda root: root.pop("record_kind"), "missing"),
        (lambda root: root.update(extra=True), "unexpected"),
        (lambda root: root.update(schema_version="unknown"), "schema_version"),
        (lambda root: root.update(record_kind="unknown"), "record_kind"),
        (
            lambda root: root["payload"]["common"]["comm"].update(
                data="not-base64!"
            ),
            "base64",
        ),
    ],
)
def test_decoder_rejects_unknown_missing_or_invalid_content(
    mutate: object,
    message: str,
) -> None:
    root = json.loads(encode_process_sensor_record(execute()))
    mutate(root)  # type: ignore[operator]

    with pytest.raises(ProcessSensorRecordDecodeError, match=message):
        decode_process_sensor_record_line(json.dumps(root))


def test_reader_rejects_malformed_blank_and_invalid_utf8_lines(
    tmp_path: Path,
) -> None:
    malformed = tmp_path / "malformed.jsonl"
    malformed.write_bytes(b"{not-json}\n")
    with pytest.raises(ProcessSensorRecordDecodeError, match="line 1"):
        read_process_sensor_stream(malformed, require_terminal=False)

    blank = tmp_path / "blank.jsonl"
    blank.write_bytes(encode_process_sensor_record(context()) + b"\n")
    with pytest.raises(ProcessSensorRecordDecodeError, match="blank.*line 2"):
        read_process_sensor_stream(blank, require_terminal=False)

    invalid_utf8 = tmp_path / "invalid-utf8.jsonl"
    invalid_utf8.write_bytes(b"\xff\n")
    with pytest.raises(ProcessSensorRecordDecodeError, match="UTF-8.*line 1"):
        read_process_sensor_stream(invalid_utf8, require_terminal=False)


def test_storage_functions_are_public() -> None:
    expected = {
        "ProcessSensorRecordDecodeError",
        "ProcessSensorStreamAlreadyExistsError",
        "ProcessSensorStreamValidationError",
        "decode_process_sensor_record_line",
        "encode_process_sensor_record",
        "read_process_sensor_stream",
        "validate_process_sensor_stream",
        "write_process_sensor_stream",
    }
    assert expected <= set(storage.__all__)
    for name in expected:
        assert getattr(storage, name) is not None
