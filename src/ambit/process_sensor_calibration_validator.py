"""Pure semantic validation for one process-sensor calibration run."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationProvenance,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationCell,
    ProcessSensorCalibrationResult,
    StressWorkloadProfile,
)
from .schemas.process_sensor_records import (
    ExitEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from .storage.json_process_sensor_calibration import calibration_cell_sha256
from .storage.jsonl_process_sensor_records import read_process_sensor_stream


_WORKLOAD_SCHEMA = "ambit.process-stress-workload/v0.1"
_WORKLOAD_FIELDS = {
    "burst_size",
    "completed_operations",
    "completed_workers",
    "coordinator_pid",
    "execs_per_worker",
    "expected_exec_events",
    "expected_exit_events",
    "expected_fork_events",
    "expected_total_events",
    "finished_monotonic_ns",
    "operation_count",
    "profile",
    "schema_version",
    "started_monotonic_ns",
    "status",
    "worker_count",
}


class CalibrationEvidenceDecodeError(ValueError):
    """Raised internally when raw evidence is not exactly decodable."""


def _integer(value: Any, field: str, *, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise CalibrationEvidenceDecodeError(
            f"{field} must be an integer >= {minimum}"
        )
    return value


def _optional_integer(value: Any, field: str) -> int | None:
    if value is None:
        return None
    return _integer(value, field, minimum=1)


def _read_workload(path: Path) -> Mapping[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CalibrationEvidenceDecodeError("invalid workload JSON") from exc
    if not isinstance(value, dict) or set(value) != _WORKLOAD_FIELDS:
        raise CalibrationEvidenceDecodeError(
            "workload record must contain exactly the v0.1 fields"
        )
    if value["schema_version"] != _WORKLOAD_SCHEMA:
        raise CalibrationEvidenceDecodeError("unsupported workload schema")
    if value["profile"] not in {item.value for item in StressWorkloadProfile}:
        raise CalibrationEvidenceDecodeError("unsupported workload profile")
    if value["status"] not in {"completed", "failed"}:
        raise CalibrationEvidenceDecodeError("invalid workload status")

    for field in (
        "coordinator_pid",
        "expected_exec_events",
        "expected_exit_events",
        "expected_fork_events",
        "expected_total_events",
        "started_monotonic_ns",
        "finished_monotonic_ns",
    ):
        _integer(value[field], field, minimum=1 if field == "coordinator_pid" else 0)
    for field in (
        "operation_count",
        "burst_size",
        "worker_count",
        "execs_per_worker",
        "completed_operations",
        "completed_workers",
    ):
        if field.startswith("completed_") and value[field] == 0:
            continue
        _optional_integer(value[field], field)
    if value["finished_monotonic_ns"] < value["started_monotonic_ns"]:
        raise CalibrationEvidenceDecodeError(
            "workload finish cannot predate its start"
        )
    return value


def _workload_configuration_matches(
    record: Mapping[str, Any], cell: ProcessSensorCalibrationCell
) -> bool:
    workload = cell.workload
    expected = cell.expected_events
    return (
        record["profile"] == workload.profile.value
        and record["operation_count"] == workload.operation_count
        and record["burst_size"] == workload.burst_size
        and record["worker_count"] == workload.worker_count
        and record["execs_per_worker"] == workload.execs_per_worker
        and record["expected_fork_events"] == expected.fork
        and record["expected_exec_events"] == expected.exec
        and record["expected_exit_events"] == expected.exit
        and record["expected_total_events"] == expected.total
    )


def _workload_completed(record: Mapping[str, Any]) -> bool:
    if record["status"] != "completed":
        return False
    if record["profile"] in {
        StressWorkloadProfile.SEQUENTIAL.value,
        StressWorkloadProfile.BURST.value,
    }:
        return record["completed_operations"] == record["operation_count"]
    return record["completed_workers"] == record["worker_count"]


def _context_matches(
    context: ProcessSensorContext,
    cell: ProcessSensorCalibrationCell,
    provenance: CalibrationProvenance,
) -> bool:
    return (
        context.cluster_name == provenance.cluster_name
        and context.node_name == provenance.node_name
        and context.boot_id == provenance.boot_id
        and context.kernel_release == provenance.kernel_release
        and context.btf_sha256 == provenance.kernel_btf_sha256
        and context.sensor_binary_sha256 == provenance.collector_sha256
        and context.scope_type is ProcessSensorScopeType.CGROUP_V2
        and context.scope_match is cell.scope_match
        and context.ring_buffer_capacity_bytes == cell.ring_capacity_bytes
        and context.drain_interval_microseconds
        == cell.drain_interval_microseconds
        and context.target_cgroup_path == provenance.target_cgroup_path
        and context.target_cgroup_id == provenance.target_cgroup_id
    )


def _placement_matches(
    cell: ProcessSensorCalibrationCell,
    provenance: CalibrationProvenance,
) -> bool:
    if cell.scope_match.value == "exact":
        return (
            provenance.target_cgroup_path == provenance.workload_cgroup_path
            and provenance.target_cgroup_id == provenance.workload_cgroup_id
        )
    target = PurePosixPath(provenance.target_cgroup_path)
    workload = PurePosixPath(provenance.workload_cgroup_path)
    return (
        target != workload
        and target in workload.parents
        and provenance.target_cgroup_id != provenance.workload_cgroup_id
    )


def _peak_in_half_open_window(times: list[int], width: int) -> int:
    ordered = sorted(times)
    left = 0
    peak = 0
    for right, timestamp in enumerate(ordered):
        while timestamp - ordered[left] >= width:
            left += 1
        peak = max(peak, right - left + 1)
    return peak


def _metrics(
    events: list[ProcessLifecycleEvent],
) -> tuple[ProcessEventCounts, int, PeakEventCounts]:
    counts = Counter(item.event_kind for item in events)
    times = [item.common.boot_ns for item in events]
    observed = ProcessEventCounts(
        fork=counts[ProcessEventKind.FORK],
        exec=counts[ProcessEventKind.EXEC],
        exit=counts[ProcessEventKind.EXIT],
    )
    if not times:
        return observed, 0, PeakEventCounts(0, 0, 0)
    return (
        observed,
        max(times) - min(times),
        PeakEventCounts(
            one_millisecond=_peak_in_half_open_window(times, 1_000_000),
            ten_milliseconds=_peak_in_half_open_window(times, 10_000_000),
            one_hundred_milliseconds=_peak_in_half_open_window(times, 100_000_000),
        ),
    )


def _unqualified(
    *,
    run_id: str,
    cell: ProcessSensorCalibrationCell,
    workload_completed: bool,
    failures: set[CalibrationFailure],
) -> ProcessSensorCalibrationResult:
    failures.add(CalibrationFailure.EVIDENCE_DECODE_FAILED)
    return ProcessSensorCalibrationResult(
        run_id=run_id,
        calibration_cell_sha256=calibration_cell_sha256(cell),
        workload_completed=workload_completed,
        trace_disposition=CalibrationTraceDisposition.UNQUALIFIED,
        observed_events=None,
        event_span_nanoseconds=None,
        peak_event_counts=None,
        failures=tuple(failures),
    )


def validate_process_sensor_calibration(
    *,
    run_id: str,
    cell: ProcessSensorCalibrationCell,
    provenance: CalibrationProvenance,
    process_stream_path: Path,
    workload_record_path: Path,
    execution_failures: tuple[CalibrationFailure, ...] = (),
) -> ProcessSensorCalibrationResult:
    """Derive one calibration result without changing raw evidence or system state."""

    failures = set(execution_failures)
    workload_completed = False
    try:
        workload = _read_workload(workload_record_path)
        workload_completed = _workload_completed(workload)
    except (CalibrationEvidenceDecodeError, OSError, ValueError):
        return _unqualified(
            run_id=run_id,
            cell=cell,
            workload_completed=False,
            failures=failures,
        )

    try:
        records = read_process_sensor_stream(process_stream_path)
    except (OSError, UnicodeDecodeError, ValueError):
        return _unqualified(
            run_id=run_id,
            cell=cell,
            workload_completed=workload_completed,
            failures=failures,
        )

    context = records[0]
    terminal = records[-1]
    assert isinstance(context, ProcessSensorContext)
    assert isinstance(terminal, ProcessSensorHealth)
    events = [
        item for item in records if isinstance(item, ProcessLifecycleEvent)
    ]
    if not _workload_configuration_matches(workload, cell):
        failures.add(CalibrationFailure.CONFIGURATION_MISMATCH)
    if not workload_completed:
        failures.add(CalibrationFailure.WORKLOAD_INCOMPLETE)
    if not _context_matches(context, cell, provenance):
        failures.add(CalibrationFailure.CONFIGURATION_MISMATCH)
    if provenance.run_id != run_id or not _placement_matches(cell, provenance):
        failures.add(CalibrationFailure.CONFIGURATION_MISMATCH)

    observed, span, peaks = _metrics(events)
    if observed != cell.expected_events:
        failures.add(CalibrationFailure.EVENT_COUNT_MISMATCH)
    if [item.common.sequence for item in events] != list(
        range(1, len(events) + 1)
    ):
        failures.add(CalibrationFailure.SEQUENCE_GAP)
    if any(
        item.common.cgroup_id != provenance.workload_cgroup_id for item in events
    ):
        failures.add(CalibrationFailure.SCOPE_IDENTITY_MISMATCH)

    coordinator_pid = workload["coordinator_pid"]
    coordinator_exits = sum(
        1
        for item in events
        if item.event_kind is ProcessEventKind.EXIT
        and isinstance(item.event, ExitEvent)
        and item.event.pid == coordinator_pid
    )
    if coordinator_exits != 1:
        failures.add(CalibrationFailure.COORDINATOR_EXIT_MISSING)

    if terminal.status is not ProcessSensorStatus.STOPPED:
        failures.add(CalibrationFailure.TERMINAL_HEALTH_FAILED)
    if terminal.ring_reservation_failures:
        failures.add(CalibrationFailure.RING_RESERVATION_LOSS)
    if terminal.abi_records_rejected:
        failures.add(CalibrationFailure.DECODER_REJECTION)
    if terminal.userspace_write_failures:
        failures.add(CalibrationFailure.WRITE_FAILURE)

    disposition = (
        CalibrationTraceDisposition.DETECTED_INCOMPLETE
        if failures
        else CalibrationTraceDisposition.CLEAN
    )
    return ProcessSensorCalibrationResult(
        run_id=run_id,
        calibration_cell_sha256=calibration_cell_sha256(cell),
        workload_completed=workload_completed,
        trace_disposition=disposition,
        observed_events=observed,
        event_span_nanoseconds=span,
        peak_event_counts=peaks,
        failures=tuple(failures),
    )
