"""Read-only analysis of a sealed process-sensor screening campaign."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping

from .campaign_analysis import CampaignAnalysisError, resolve_campaign_run_artifacts
from .process_sensor_calibration_screening_validation import (
    validate_calibration_screening_artifacts,
)
from .schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    StressWorkloadProfile,
)
from .schemas.process_sensor_records import ProcessSensorHealth, ProcessSensorStatus
from .storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
    read_calibration_result,
)
from .storage.json_process_sensor_calibration_campaign import (
    read_calibration_campaign_plan,
)
from .storage.json_process_sensor_calibration_screening import (
    read_calibration_screening_outcome,
)
from .storage.jsonl_process_sensor_records import decode_process_sensor_record_line


PROCESS_SENSOR_SCREENING_ANALYSIS_SCHEMA_V01 = (
    "ambit.process-sensor-screening-analysis/v0.1"
)


class ProcessSensorScreeningAnalysisError(ValueError):
    """Raised when sealed screening evidence cannot be analyzed safely."""


@dataclass(frozen=True)
class ProcessSensorScreeningRunRow:
    """One run, without averaging or deleting repetitions."""

    ordinal: int
    run_id: str
    experimental_repeat: int
    cell_id: str
    profile: StressWorkloadProfile
    operation_count: int | None
    burst_size: int | None
    worker_count: int | None
    execs_per_worker: int | None
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    trace_disposition: CalibrationTraceDisposition
    workload_completed: bool
    workload_duration_nanoseconds: int
    expected_events: ProcessEventCounts
    observed_events: ProcessEventCounts | None
    event_span_nanoseconds: int | None
    peak_event_counts: PeakEventCounts | None
    failures: tuple[CalibrationFailure, ...]
    health_status: ProcessSensorStatus
    health_error_code: str | None
    kernel_events_observed: int
    ring_events_submitted: int
    ring_reservation_failures: int
    userspace_events_received: int
    abi_records_rejected: int
    events_written: int
    userspace_write_failures: int


@dataclass(frozen=True)
class ProcessSensorScreeningGroup:
    """Runs sharing one workload and transport configuration."""

    profile: StressWorkloadProfile
    operation_count: int | None
    burst_size: int | None
    worker_count: int | None
    execs_per_worker: int | None
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    run_ordinals: tuple[int, ...]
    experimental_repeats: tuple[int, ...]
    trace_dispositions: tuple[CalibrationTraceDisposition, ...]
    ring_reservation_failures: tuple[int, ...]
    workload_durations_nanoseconds: tuple[int, ...]
    peak_event_counts: tuple[PeakEventCounts | None, ...]


@dataclass(frozen=True)
class ProcessSensorScreeningAnalysisReport:
    """Source-bound per-run and grouped screening measurements."""

    campaign_id: str
    campaign_plan_sha256: str
    screening_outcome_sha256: str
    runs: tuple[ProcessSensorScreeningRunRow, ...]
    groups: tuple[ProcessSensorScreeningGroup, ...]
    schema_version: str = PROCESS_SENSOR_SCREENING_ANALYSIS_SCHEMA_V01


def _load_workload(path: Path, expected_total: int) -> int:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessSensorScreeningAnalysisError(
            f"invalid workload result: {path}"
        ) from exc
    if not isinstance(value, Mapping):
        raise ProcessSensorScreeningAnalysisError("workload result must be an object")
    started = value.get("started_monotonic_ns")
    finished = value.get("finished_monotonic_ns")
    if (
        not isinstance(started, int)
        or isinstance(started, bool)
        or started < 0
        or not isinstance(finished, int)
        or isinstance(finished, bool)
        or finished < started
        or value.get("status") != "completed"
        or value.get("expected_total_events") != expected_total
    ):
        raise ProcessSensorScreeningAnalysisError(
            "workload result does not match its completed planned workload"
        )
    return finished - started


def _load_terminal_health(path: Path) -> ProcessSensorHealth:
    try:
        lines = tuple(line for line in path.read_bytes().splitlines() if line.strip())
        if not lines:
            raise ProcessSensorScreeningAnalysisError("empty process sensor evidence")
        record = decode_process_sensor_record_line(lines[-1])
    except ProcessSensorScreeningAnalysisError:
        raise
    except (OSError, ValueError) as exc:
        raise ProcessSensorScreeningAnalysisError(
            f"invalid process sensor evidence: {path}"
        ) from exc
    if not isinstance(record, ProcessSensorHealth):
        raise ProcessSensorScreeningAnalysisError(
            "last process sensor record must be terminal health"
        )
    if record.status is ProcessSensorStatus.STARTED:
        raise ProcessSensorScreeningAnalysisError(
            "last process sensor health record is not terminal"
        )
    return record


def _group_key(row: ProcessSensorScreeningRunRow) -> tuple[object, ...]:
    return (
        row.profile.value,
        row.operation_count,
        row.burst_size,
        row.worker_count,
        row.execs_per_worker,
        row.ring_capacity_bytes,
        row.drain_interval_microseconds,
    )


def _group(rows: tuple[ProcessSensorScreeningRunRow, ...]) -> tuple[ProcessSensorScreeningGroup, ...]:
    grouped: dict[tuple[object, ...], list[ProcessSensorScreeningRunRow]] = {}
    for row in rows:
        grouped.setdefault(_group_key(row), []).append(row)
    result: list[ProcessSensorScreeningGroup] = []
    for members in grouped.values():
        first = members[0]
        result.append(
            ProcessSensorScreeningGroup(
                profile=first.profile,
                operation_count=first.operation_count,
                burst_size=first.burst_size,
                worker_count=first.worker_count,
                execs_per_worker=first.execs_per_worker,
                ring_capacity_bytes=first.ring_capacity_bytes,
                drain_interval_microseconds=first.drain_interval_microseconds,
                run_ordinals=tuple(item.ordinal for item in members),
                experimental_repeats=tuple(
                    item.experimental_repeat for item in members
                ),
                trace_dispositions=tuple(
                    item.trace_disposition for item in members
                ),
                ring_reservation_failures=tuple(
                    item.ring_reservation_failures for item in members
                ),
                workload_durations_nanoseconds=tuple(
                    item.workload_duration_nanoseconds for item in members
                ),
                peak_event_counts=tuple(item.peak_event_counts for item in members),
            )
        )
    return tuple(result)


def analyze_process_screening_campaign(
    campaign_directory: Path,
) -> ProcessSensorScreeningAnalysisReport:
    """Analyze a sealed screening campaign without modifying its evidence."""

    campaign = Path(campaign_directory)
    plan_path = campaign / "campaign-plan.json"
    outcome_path = campaign / "screening-outcome.json"
    try:
        plan = read_calibration_campaign_plan(plan_path)
        outcome = read_calibration_screening_outcome(outcome_path)
        validate_calibration_screening_artifacts(plan, outcome)
        resolved = resolve_campaign_run_artifacts(
            campaign_directory=campaign,
            campaign_id=plan.campaign_id,
            campaign_plan_path=plan_path,
            campaign_outcome_path=outcome_path,
            expected_campaign_plan_sha256=outcome.campaign_plan_sha256,
            runs=outcome.runs,
        )
    except (OSError, ValueError, CampaignAnalysisError) as exc:
        raise ProcessSensorScreeningAnalysisError(
            "screening campaign sources failed validation"
        ) from exc

    entries = {entry.ordinal: entry for entry in plan.entries}
    rows: list[ProcessSensorScreeningRunRow] = []
    for artifacts, indexed in zip(resolved.runs, outcome.runs):
        entry = entries[artifacts.ordinal]
        try:
            result = read_calibration_result(artifacts.calibration_validation_path)
            health = _load_terminal_health(
                artifacts.run_directory / "raw/process.jsonl"
            )
            duration = _load_workload(
                artifacts.run_directory / "raw/workload.json",
                entry.cell.expected_events.total,
            )
        except (OSError, ValueError) as exc:
            if isinstance(exc, ProcessSensorScreeningAnalysisError):
                raise
            raise ProcessSensorScreeningAnalysisError(
                f"invalid run evidence: {artifacts.run_id}"
            ) from exc
        if (
            result.run_id != entry.run_id
            or result.calibration_cell_sha256 != calibration_cell_sha256(entry.cell)
            or result.trace_disposition is not indexed.trace_disposition
        ):
            raise ProcessSensorScreeningAnalysisError(
                f"run evidence does not match plan and index: {entry.run_id}"
            )
        workload = entry.cell.workload
        rows.append(
            ProcessSensorScreeningRunRow(
                ordinal=entry.ordinal,
                run_id=entry.run_id,
                experimental_repeat=entry.experimental_repeat,
                cell_id=entry.cell.cell_id,
                profile=workload.profile,
                operation_count=workload.operation_count,
                burst_size=workload.burst_size,
                worker_count=workload.worker_count,
                execs_per_worker=workload.execs_per_worker,
                ring_capacity_bytes=entry.cell.ring_capacity_bytes,
                drain_interval_microseconds=entry.cell.drain_interval_microseconds,
                trace_disposition=result.trace_disposition,
                workload_completed=result.workload_completed,
                workload_duration_nanoseconds=duration,
                expected_events=entry.cell.expected_events,
                observed_events=result.observed_events,
                event_span_nanoseconds=result.event_span_nanoseconds,
                peak_event_counts=result.peak_event_counts,
                failures=result.failures,
                health_status=health.status,
                health_error_code=health.error_code,
                kernel_events_observed=health.kernel_events_observed,
                ring_events_submitted=health.ring_events_submitted,
                ring_reservation_failures=health.ring_reservation_failures,
                userspace_events_received=health.userspace_events_received,
                abi_records_rejected=health.abi_records_rejected,
                events_written=health.events_written,
                userspace_write_failures=health.userspace_write_failures,
            )
        )
    materialized = tuple(rows)
    return ProcessSensorScreeningAnalysisReport(
        campaign_id=plan.campaign_id,
        campaign_plan_sha256=resolved.campaign_plan_sha256,
        screening_outcome_sha256=resolved.campaign_outcome_sha256,
        runs=materialized,
        groups=_group(materialized),
    )


def _json_value(value: Any) -> Any:
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, tuple):
        return [_json_value(item) for item in value]
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    return value


def write_process_screening_analysis(
    path: Path, report: ProcessSensorScreeningAnalysisReport
) -> None:
    """Create one canonical report without overwriting an existing file."""

    if not isinstance(report, ProcessSensorScreeningAnalysisReport):
        raise TypeError("report must be a ProcessSensorScreeningAnalysisReport")
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = (
        json.dumps(
            _json_value(asdict(report)),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
