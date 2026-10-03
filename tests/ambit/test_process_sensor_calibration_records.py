from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.process_sensor_calibration import (
    PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01,
    PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01,
    PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01,
    CalibrationProvenance,
    CalibrationFailure,
    CalibrationStage,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationCell,
    ProcessSensorCalibrationResult,
    ProcessSensorCalibrationValidationError,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch


SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64


def sequential(operations: int = 3) -> ProcessStressWorkload:
    return ProcessStressWorkload(
        profile=StressWorkloadProfile.SEQUENTIAL,
        operation_count=operations,
    )


def burst(operations: int = 5, burst_size: int = 3) -> ProcessStressWorkload:
    return ProcessStressWorkload(
        profile=StressWorkloadProfile.BURST,
        operation_count=operations,
        burst_size=burst_size,
    )


def exec_heavy(
    workers: int = 2, execs_per_worker: int = 3
) -> ProcessStressWorkload:
    return ProcessStressWorkload(
        profile=StressWorkloadProfile.EXEC_HEAVY,
        worker_count=workers,
        execs_per_worker=execs_per_worker,
    )


def cell(
    workload: ProcessStressWorkload | None = None,
) -> ProcessSensorCalibrationCell:
    selected = workload or sequential()
    return ProcessSensorCalibrationCell(
        cell_id="correctness-sequential-1m-10ms",
        stage=CalibrationStage.CORRECTNESS,
        workload=selected,
        scope_match=ProcessSensorScopeMatch.EXACT,
        ring_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        workload_cpu=0,
        collector_cpu=1,
        timeout_seconds=30,
        expected_events=selected.expected_events,
    )


def clean_result() -> ProcessSensorCalibrationResult:
    return ProcessSensorCalibrationResult(
        run_id="calibration-run-001",
        calibration_cell_sha256=SHA_A,
        workload_completed=True,
        trace_disposition=CalibrationTraceDisposition.CLEAN,
        observed_events=ProcessEventCounts(fork=3, exec=3, exit=4),
        event_span_nanoseconds=5_000_000,
        peak_event_counts=PeakEventCounts(
            one_millisecond=4,
            ten_milliseconds=10,
            one_hundred_milliseconds=10,
        ),
        failures=(),
    )


def provenance() -> CalibrationProvenance:
    return CalibrationProvenance(
        run_id="calibration-run-001",
        captured_at_utc=datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc),
        cluster_name="white-lion",
        node_name="white-lion-node3",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        kernel_release="5.15.0-194-generic",
        kernel_btf_sha256=SHA_A,
        collector_sha256=SHA_B,
        bpf_object_sha256=SHA_C,
        workload_sha256=SHA_D,
        target_cgroup_path="/system.slice/ambit-calibration.scope",
        target_cgroup_id=12345,
        workload_cgroup_path="/system.slice/ambit-calibration.scope",
        workload_cgroup_id=12345,
        requested_workload_cpu=0,
        requested_collector_cpu=1,
        actual_workload_affinity=(0,),
        actual_collector_affinity=(1,),
    )


@pytest.mark.parametrize(
    ("workload", "expected"),
    [
        (sequential(), ProcessEventCounts(fork=3, exec=3, exit=4)),
        (burst(), ProcessEventCounts(fork=5, exec=5, exit=6)),
        (exec_heavy(), ProcessEventCounts(fork=2, exec=6, exit=3)),
    ],
)
def test_frozen_workload_formulas_match_the_predeclared_calibration_cases(
    workload: ProcessStressWorkload,
    expected: ProcessEventCounts,
) -> None:
    assert workload.expected_events == expected
    assert expected.total == expected.fork + expected.exec + expected.exit


@pytest.mark.parametrize(
    "arguments",
    [
        {
            "profile": StressWorkloadProfile.SEQUENTIAL,
            "operation_count": 1,
            "burst_size": 1,
        },
        {"profile": StressWorkloadProfile.BURST, "operation_count": 2},
        {
            "profile": StressWorkloadProfile.BURST,
            "operation_count": 2,
            "burst_size": 3,
        },
        {"profile": StressWorkloadProfile.EXEC_HEAVY, "worker_count": 1},
        {
            "profile": StressWorkloadProfile.EXEC_HEAVY,
            "operation_count": 1,
            "worker_count": 1,
            "execs_per_worker": 1,
        },
    ],
)
def test_workload_construction_rejects_ambiguous_shapes(
    arguments: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError):
        ProcessStressWorkload(**arguments)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "arguments",
    [
        {"profile": StressWorkloadProfile.SEQUENTIAL, "operation_count": 0},
        {
            "profile": StressWorkloadProfile.BURST,
            "operation_count": 5000,
            "burst_size": 4097,
        },
        {
            "profile": StressWorkloadProfile.EXEC_HEAVY,
            "worker_count": 4097,
            "execs_per_worker": 1,
        },
        {
            "profile": StressWorkloadProfile.EXEC_HEAVY,
            "worker_count": 4096,
            "execs_per_worker": 3000,
        },
    ],
)
def test_workload_rejects_values_outside_generator_safety_contract(
    arguments: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError):
        ProcessStressWorkload(**arguments)  # type: ignore[arg-type]


def test_cell_is_valid_and_immutable() -> None:
    value = cell()

    assert value.schema_version == PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01
    assert value.expected_events.total == 10
    with pytest.raises(FrozenInstanceError):
        value.ring_capacity_bytes = 4096  # type: ignore[misc]


def test_cell_rejects_expected_counts_not_derived_from_workload() -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError, match="expected_events"):
        replace(cell(), expected_events=ProcessEventCounts(fork=3, exec=3, exit=3))


@pytest.mark.parametrize("capacity", [0, 4095, 12288, 1 << 32])
def test_cell_rejects_ring_capacity_the_collector_cannot_accept(
    capacity: int,
) -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError, match="ring_capacity"):
        replace(cell(), ring_capacity_bytes=capacity)


@pytest.mark.parametrize("interval", [0, 1_000_001, True])
def test_cell_rejects_invalid_drain_interval(interval: int) -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError, match="drain_interval"):
        replace(cell(), drain_interval_microseconds=interval)


@pytest.mark.parametrize(
    ("workload_cpu", "collector_cpu"),
    [(-1, 1), (0, -1), (1, 1), (True, 1)],
)
def test_cell_requires_distinct_nonnegative_cpu_placements(
    workload_cpu: int,
    collector_cpu: int,
) -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError, match="CPU"):
        replace(cell(), workload_cpu=workload_cpu, collector_cpu=collector_cpu)


def test_cell_rejects_unknown_schema_version() -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError, match="schema_version"):
        replace(cell(), schema_version="ambit.process-sensor-calibration-cell/v9")


def test_clean_result_records_exact_counts_and_integer_density_windows() -> None:
    value = clean_result()

    assert value.schema_version == PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01
    assert value.observed_events == ProcessEventCounts(fork=3, exec=3, exit=4)
    assert value.peak_event_counts == PeakEventCounts(4, 10, 10)
    assert value.failures == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"workload_completed": False},
        {"observed_events": None},
        {"event_span_nanoseconds": None},
        {"peak_event_counts": None},
        {"failures": (CalibrationFailure.EVENT_COUNT_MISMATCH,)},
    ],
)
def test_clean_result_rejects_incomplete_or_failed_evidence(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError):
        replace(clean_result(), **changes)


def test_detected_incomplete_result_requires_observations_and_failure_reason() -> None:
    value = replace(
        clean_result(),
        trace_disposition=CalibrationTraceDisposition.DETECTED_INCOMPLETE,
        failures=(CalibrationFailure.RING_RESERVATION_LOSS,),
    )

    assert value.failures == (CalibrationFailure.RING_RESERVATION_LOSS,)
    with pytest.raises(ProcessSensorCalibrationValidationError):
        replace(value, failures=())
    with pytest.raises(ProcessSensorCalibrationValidationError):
        replace(value, observed_events=None)


def test_unqualified_result_requires_a_failure_but_may_lack_trace_metrics() -> None:
    value = ProcessSensorCalibrationResult(
        run_id="calibration-run-002",
        calibration_cell_sha256=SHA_A,
        workload_completed=False,
        trace_disposition=CalibrationTraceDisposition.UNQUALIFIED,
        observed_events=None,
        event_span_nanoseconds=None,
        peak_event_counts=None,
        failures=(CalibrationFailure.COLLECTOR_START_FAILED,),
    )

    assert value.trace_disposition is CalibrationTraceDisposition.UNQUALIFIED
    with pytest.raises(ProcessSensorCalibrationValidationError):
        replace(value, failures=())


def test_validator_failures_distinguish_invalid_evidence_from_sensor_decoding() -> None:
    assert CalibrationFailure.EVIDENCE_DECODE_FAILED.value == "evidence-decode-failed"
    assert CalibrationFailure.CONFIGURATION_MISMATCH.value == "configuration-mismatch"
    assert CalibrationFailure.DECODER_REJECTION.value == "decoder-rejection"


def test_peak_windows_are_monotonic_and_cannot_exceed_observed_total() -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError, match="peak"):
        PeakEventCounts(5, 4, 6)
    with pytest.raises(ProcessSensorCalibrationValidationError, match="observed"):
        replace(
            clean_result(),
            peak_event_counts=PeakEventCounts(4, 10, 11),
        )


def test_result_rejects_noncanonical_cell_digest_and_duplicate_failures() -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError, match="SHA-256"):
        replace(clean_result(), calibration_cell_sha256="not-a-digest")

    with pytest.raises(ProcessSensorCalibrationValidationError, match="duplicate"):
        replace(
            clean_result(),
            trace_disposition=CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            failures=(
                CalibrationFailure.SEQUENCE_GAP,
                CalibrationFailure.SEQUENCE_GAP,
            ),
        )


def test_provenance_records_actual_execution_identity_without_resource_usage() -> None:
    value = provenance()

    assert value.schema_version == PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01
    assert value.actual_workload_affinity == (0,)
    assert value.actual_collector_affinity == (1,)
    assert "cpu_time" not in value.__dataclass_fields__
    assert "memory" not in value.__dataclass_fields__


@pytest.mark.parametrize(
    "changes",
    [
        {"captured_at_utc": datetime(2026, 10, 2, 12, 0)},
        {"boot_id": "not-a-uuid"},
        {"kernel_btf_sha256": "not-a-digest"},
        {"target_cgroup_path": "relative/path"},
        {"target_cgroup_path": "/"},
        {"target_cgroup_id": 0},
        {"workload_cgroup_path": "relative/path"},
        {"workload_cgroup_id": 0},
        {"actual_workload_affinity": (1,)},
        {"actual_collector_affinity": (0, 1)},
    ],
)
def test_provenance_rejects_untrusted_or_mismatched_identity(
    changes: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationValidationError):
        replace(provenance(), **changes)
