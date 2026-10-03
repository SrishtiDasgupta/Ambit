from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from src.ambit.process_sensor_calibration_validator import (
    validate_process_sensor_calibration,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationProvenance,
    CalibrationStage,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationCell,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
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
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    write_process_sensor_stream,
)


RUN_ID = "calibration-run-001"
SENSOR_ID = "process-sensor:292742ba-1227-4ef5-972e-12856c2032cd:2401"
BOOT_ID = "292742ba-1227-4ef5-972e-12856c2032cd"
TARGET_PATH = "/system.slice/ambit-calibration.scope"
CGROUP_ID = 12_345
COORDINATOR_PID = 500
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
EVENT_TIMES = (
    1_000_000_000,
    1_000_999_999,
    1_001_000_000,
    1_009_999_999,
    1_010_000_000,
    1_099_999_999,
    1_100_000_000,
    1_100_000_001,
    1_101_000_000,
    1_200_000_000,
)
EVENT_KINDS = (
    ProcessEventKind.FORK,
    ProcessEventKind.EXEC,
    ProcessEventKind.EXIT,
    ProcessEventKind.FORK,
    ProcessEventKind.EXEC,
    ProcessEventKind.EXIT,
    ProcessEventKind.FORK,
    ProcessEventKind.EXEC,
    ProcessEventKind.EXIT,
    ProcessEventKind.EXIT,
)


def cell() -> ProcessSensorCalibrationCell:
    workload = ProcessStressWorkload(
        profile=StressWorkloadProfile.SEQUENTIAL,
        operation_count=3,
    )
    return ProcessSensorCalibrationCell(
        cell_id="correctness-sequential-1m-10ms",
        stage=CalibrationStage.CORRECTNESS,
        workload=workload,
        scope_match=ProcessSensorScopeMatch.EXACT,
        ring_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        workload_cpu=0,
        collector_cpu=1,
        timeout_seconds=30,
        expected_events=workload.expected_events,
    )


def provenance() -> CalibrationProvenance:
    return CalibrationProvenance(
        run_id=RUN_ID,
        captured_at_utc=datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc),
        cluster_name="white-lion",
        node_name="white-lion-node3",
        boot_id=BOOT_ID,
        kernel_release="5.15.0-194-generic",
        kernel_btf_sha256=SHA_A,
        collector_sha256=SHA_B,
        bpf_object_sha256=SHA_C,
        workload_sha256=SHA_D,
        target_cgroup_path=TARGET_PATH,
        target_cgroup_id=CGROUP_ID,
        workload_cgroup_path=TARGET_PATH,
        workload_cgroup_id=CGROUP_ID,
        requested_workload_cpu=0,
        requested_collector_cpu=1,
        actual_workload_affinity=(0,),
        actual_collector_affinity=(1,),
    )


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
        sensor_binary_sha256=SHA_B,
        kernel_release="5.15.0-194-generic",
        btf_sha256=SHA_A,
        scope_type=ProcessSensorScopeType.CGROUP_V2,
        scope_match=ProcessSensorScopeMatch.EXACT,
        ring_buffer_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        target_cgroup_id=CGROUP_ID,
        target_cgroup_path=TARGET_PATH,
        started_at_utc=datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc),
        started_boot_ns=999_000_000,
    )


def event(sequence: int, kind: ProcessEventKind) -> ProcessLifecycleEvent:
    pid = COORDINATOR_PID if sequence == 10 else 500 + sequence
    common = ProcessEventCommon(
        sensor_instance_id=SENSOR_ID,
        sequence=sequence,
        boot_ns=EVENT_TIMES[sequence - 1],
        cpu=0,
        cgroup_id=CGROUP_ID,
        pid=pid,
        tgid=pid,
        uid=1_001,
        gid=1_001,
        comm=b"true",
    )
    if kind is ProcessEventKind.FORK:
        payload = ForkEvent(pid, pid + 100, b"workload", b"workload")
    elif kind is ProcessEventKind.EXEC:
        payload = ExecEvent(pid, pid, b"/bin/true", False)
    else:
        payload = ExitEvent(pid, b"true", 120)
    return ProcessLifecycleEvent(common=common, event_kind=kind, event=payload)


def started() -> ProcessSensorHealth:
    return ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=ProcessSensorStatus.STARTED,
        boot_ns=999_000_000,
        kernel_events_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
        error_code=None,
    )


def terminal(*, reservation_failures: int = 0) -> ProcessSensorHealth:
    return ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=ProcessSensorStatus.STOPPED,
        boot_ns=1_201_000_000,
        kernel_events_observed=10 + reservation_failures,
        ring_events_submitted=10,
        ring_reservation_failures=reservation_failures,
        userspace_events_received=10,
        abi_records_rejected=0,
        events_written=10,
        userspace_write_failures=0,
        error_code=None,
    )


def records(
    *,
    configured_context: ProcessSensorContext | None = None,
    events: tuple[ProcessLifecycleEvent, ...] | None = None,
    final_health: ProcessSensorHealth | None = None,
) -> tuple[object, ...]:
    selected_events = (
        events
        if events is not None
        else tuple(
            event(sequence, kind)
            for sequence, kind in enumerate(EVENT_KINDS, start=1)
        )
    )
    return (
        configured_context or context(),
        started(),
        *selected_events,
        final_health or terminal(),
    )


def workload_record(**changes: object) -> dict[str, object]:
    value: dict[str, object] = {
        "burst_size": None,
        "completed_operations": 3,
        "completed_workers": None,
        "coordinator_pid": COORDINATOR_PID,
        "execs_per_worker": None,
        "expected_exec_events": 3,
        "expected_exit_events": 4,
        "expected_fork_events": 3,
        "expected_total_events": 10,
        "finished_monotonic_ns": 1_200_000_000,
        "operation_count": 3,
        "profile": "sequential",
        "schema_version": "ambit.process-stress-workload/v0.1",
        "started_monotonic_ns": 1_000_000_000,
        "status": "completed",
        "worker_count": None,
    }
    value.update(changes)
    return value


def evidence(
    tmp_path: Path,
    *,
    sensor_records: tuple[object, ...] | None = None,
    workload: dict[str, object] | None = None,
) -> tuple[Path, Path]:
    process_path = tmp_path / "process.jsonl"
    workload_path = tmp_path / "workload.json"
    write_process_sensor_stream(
        process_path, records() if sensor_records is None else sensor_records
    )
    workload_path.write_text(
        json.dumps(workload or workload_record(), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return process_path, workload_path


def validate(tmp_path: Path, **kwargs: object):
    process_path, workload_path = evidence(tmp_path, **kwargs)
    return validate_process_sensor_calibration(
        run_id=RUN_ID,
        cell=cell(),
        provenance=provenance(),
        process_stream_path=process_path,
        workload_record_path=workload_path,
    )


def test_clean_evidence_derives_counts_span_and_half_open_sliding_peaks(
    tmp_path: Path,
) -> None:
    result = validate(tmp_path)

    assert result.trace_disposition is CalibrationTraceDisposition.CLEAN
    assert result.calibration_cell_sha256 == calibration_cell_sha256(cell())
    assert result.workload_completed is True
    assert result.observed_events == ProcessEventCounts(fork=3, exec=3, exit=4)
    assert result.event_span_nanoseconds == 200_000_000
    assert result.peak_event_counts == PeakEventCounts(
        one_millisecond=3,
        ten_milliseconds=4,
        one_hundred_milliseconds=7,
    )
    assert result.failures == ()


def test_sequence_gap_is_detected_even_when_stream_sequences_increase(
    tmp_path: Path,
) -> None:
    changed = list(records()[2:-1])
    changed[5] = replace(
        changed[5], common=replace(changed[5].common, sequence=7)
    )
    for index in range(6, len(changed)):
        changed[index] = replace(
            changed[index],
            common=replace(changed[index].common, sequence=index + 2),
        )

    result = validate(tmp_path, sensor_records=records(events=tuple(changed)))

    assert result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert CalibrationFailure.SEQUENCE_GAP in result.failures


def test_wrong_event_count_and_missing_coordinator_exit_are_both_reported(
    tmp_path: Path,
) -> None:
    changed = list(records()[2:-1])
    changed[1] = replace(
        changed[1],
        event_kind=ProcessEventKind.FORK,
        event=ForkEvent(502, 602, b"workload", b"workload"),
    )
    changed[-1] = replace(changed[-1], event=replace(changed[-1].event, pid=999))

    result = validate(tmp_path, sensor_records=records(events=tuple(changed)))

    assert result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert CalibrationFailure.EVENT_COUNT_MISMATCH in result.failures
    assert CalibrationFailure.COORDINATOR_EXIT_MISSING in result.failures


def test_valid_empty_trace_has_zero_metrics_instead_of_becoming_unqualified(
    tmp_path: Path,
) -> None:
    empty_terminal = ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=ProcessSensorStatus.STOPPED,
        boot_ns=1_201_000_000,
        kernel_events_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
        error_code=None,
    )

    result = validate(
        tmp_path,
        sensor_records=records(events=(), final_health=empty_terminal),
    )

    assert result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert result.observed_events == ProcessEventCounts(fork=0, exec=0, exit=0)
    assert result.event_span_nanoseconds == 0
    assert result.peak_event_counts == PeakEventCounts(0, 0, 0)
    assert CalibrationFailure.EVENT_COUNT_MISMATCH in result.failures


def test_event_outside_workload_cgroup_is_a_scope_identity_mismatch(
    tmp_path: Path,
) -> None:
    changed = list(records()[2:-1])
    changed[0] = replace(
        changed[0], common=replace(changed[0].common, cgroup_id=99_999)
    )

    result = validate(tmp_path, sensor_records=records(events=tuple(changed)))

    assert CalibrationFailure.SCOPE_IDENTITY_MISMATCH in result.failures


def test_ring_loss_is_reported_from_terminal_health(tmp_path: Path) -> None:
    result = validate(
        tmp_path,
        sensor_records=records(final_health=terminal(reservation_failures=1)),
    )

    assert result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert CalibrationFailure.RING_RESERVATION_LOSS in result.failures


def test_terminal_decoder_and_write_failures_remain_distinct(tmp_path: Path) -> None:
    failed = ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=ProcessSensorStatus.FAILED,
        boot_ns=1_201_000_000,
        kernel_events_observed=12,
        ring_events_submitted=12,
        ring_reservation_failures=0,
        userspace_events_received=12,
        abi_records_rejected=1,
        events_written=10,
        userspace_write_failures=1,
        error_code="evidence-pipeline-failed",
    )

    result = validate(tmp_path, sensor_records=records(final_health=failed))

    assert CalibrationFailure.TERMINAL_HEALTH_FAILED in result.failures
    assert CalibrationFailure.DECODER_REJECTION in result.failures
    assert CalibrationFailure.WRITE_FAILURE in result.failures


def test_executor_cleanup_failure_is_combined_with_semantic_result(
    tmp_path: Path,
) -> None:
    process_path, workload_path = evidence(tmp_path)

    result = validate_process_sensor_calibration(
        run_id=RUN_ID,
        cell=cell(),
        provenance=provenance(),
        process_stream_path=process_path,
        workload_record_path=workload_path,
        execution_failures=(CalibrationFailure.CGROUP_CLEANUP_FAILED,),
    )

    assert result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert result.failures == (CalibrationFailure.CGROUP_CLEANUP_FAILED,)


def test_descendant_mode_validates_events_against_the_workload_child(
    tmp_path: Path,
) -> None:
    selected_cell = replace(
        cell(), scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
    )
    workload_path = TARGET_PATH + "/worker"
    workload_id = CGROUP_ID + 1
    selected_provenance = replace(
        provenance(),
        workload_cgroup_path=workload_path,
        workload_cgroup_id=workload_id,
    )
    selected_context = replace(
        context(), scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
    )
    selected_events = tuple(
        replace(item, common=replace(item.common, cgroup_id=workload_id))
        for item in records()[2:-1]
    )
    process_path, workload_record_path = evidence(
        tmp_path,
        sensor_records=records(
            configured_context=selected_context,
            events=selected_events,
        ),
    )

    result = validate_process_sensor_calibration(
        run_id=RUN_ID,
        cell=selected_cell,
        provenance=selected_provenance,
        process_stream_path=process_path,
        workload_record_path=workload_record_path,
    )

    assert result.trace_disposition is CalibrationTraceDisposition.CLEAN


def test_invalid_descendant_provenance_is_a_configuration_mismatch(
    tmp_path: Path,
) -> None:
    selected_cell = replace(
        cell(), scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
    )
    selected_context = replace(
        context(), scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
    )
    process_path, workload_path = evidence(
        tmp_path, sensor_records=records(configured_context=selected_context)
    )

    result = validate_process_sensor_calibration(
        run_id=RUN_ID,
        cell=selected_cell,
        provenance=provenance(),
        process_stream_path=process_path,
        workload_record_path=workload_path,
    )

    assert CalibrationFailure.CONFIGURATION_MISMATCH in result.failures


def test_context_must_match_cell_and_execution_provenance(tmp_path: Path) -> None:
    changed = replace(context(), drain_interval_microseconds=1_000)

    result = validate(tmp_path, sensor_records=records(configured_context=changed))

    assert CalibrationFailure.CONFIGURATION_MISMATCH in result.failures


def test_workload_record_must_match_the_frozen_cell(tmp_path: Path) -> None:
    result = validate(tmp_path, workload=workload_record(operation_count=4))

    assert CalibrationFailure.CONFIGURATION_MISMATCH in result.failures


def test_valid_failed_workload_is_detected_incomplete(tmp_path: Path) -> None:
    result = validate(
        tmp_path,
        workload=workload_record(status="failed", completed_operations=2),
    )

    assert result.workload_completed is False
    assert result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert CalibrationFailure.WORKLOAD_INCOMPLETE in result.failures


def test_malformed_process_stream_is_unqualified_with_explicit_reason(
    tmp_path: Path,
) -> None:
    process_path, workload_path = evidence(tmp_path)
    process_path.write_text("not-json\n", encoding="utf-8")

    result = validate_process_sensor_calibration(
        run_id=RUN_ID,
        cell=cell(),
        provenance=provenance(),
        process_stream_path=process_path,
        workload_record_path=workload_path,
    )

    assert result.trace_disposition is CalibrationTraceDisposition.UNQUALIFIED
    assert result.observed_events is None
    assert result.failures == (CalibrationFailure.EVIDENCE_DECODE_FAILED,)


def test_unknown_workload_field_is_unqualified_not_decoder_rejection(
    tmp_path: Path,
) -> None:
    process_path, workload_path = evidence(tmp_path)
    payload = workload_record(unexpected=True)
    workload_path.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    result = validate_process_sensor_calibration(
        run_id=RUN_ID,
        cell=cell(),
        provenance=provenance(),
        process_stream_path=process_path,
        workload_record_path=workload_path,
    )

    assert result.trace_disposition is CalibrationTraceDisposition.UNQUALIFIED
    assert result.failures == (CalibrationFailure.EVIDENCE_DECODE_FAILED,)


def test_boolean_workload_count_is_invalid_evidence(tmp_path: Path) -> None:
    process_path, workload_path = evidence(tmp_path)
    workload_path.write_text(
        json.dumps(workload_record(expected_fork_events=True)) + "\n",
        encoding="utf-8",
    )

    result = validate_process_sensor_calibration(
        run_id=RUN_ID,
        cell=cell(),
        provenance=provenance(),
        process_stream_path=process_path,
        workload_record_path=workload_path,
    )

    assert result.trace_disposition is CalibrationTraceDisposition.UNQUALIFIED
    assert result.failures == (CalibrationFailure.EVIDENCE_DECODE_FAILED,)
