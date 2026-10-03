"""Read-only qualification analysis for a sealed process-sensor boundary campaign."""

from __future__ import annotations

import json
import os
import re
import statistics
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Mapping

from .campaign_analysis import CampaignAnalysisError, resolve_campaign_run_artifacts
from .process_sensor_boundary_validation import validate_calibration_boundary_artifacts
from .process_sensor_screening_analysis import (
    ProcessSensorScreeningAnalysisError,
    ProcessSensorScreeningRunRow,
    _json_value,
    _load_terminal_health,
    _load_workload,
    _run_row,
)
from .schemas.process_sensor_boundary_outcome import CalibrationBoundaryTermination
from .schemas.process_sensor_calibration import (
    CalibrationTraceDisposition,
    StressWorkloadProfile,
)
from .storage.json_process_sensor_boundary import read_boundary_selection
from .storage.json_process_sensor_boundary_outcome import read_boundary_outcome
from .storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
    read_calibration_result,
)
from .storage.json_process_sensor_calibration_campaign import (
    read_calibration_campaign_plan,
)


PROCESS_SENSOR_BOUNDARY_ANALYSIS_SCHEMA_V01 = (
    "ambit.process-sensor-boundary-analysis/v0.1"
)
PROCESS_SENSOR_BOUNDARY_OPERATING_POINT_POLICY_V01 = (
    "ambit.process-sensor-boundary-operating-point/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ProcessSensorBoundaryAnalysisError(ValueError):
    """Raised when boundary evidence or derived qualification is invalid."""


@dataclass(frozen=True)
class ProcessSensorBoundaryRunRow(ProcessSensorScreeningRunRow):
    """One boundary run with every repetition and transport counter retained."""


@dataclass(frozen=True)
class ProcessSensorBoundaryWorkloadGroup:
    """Three repetitions of one workload at one sensor setting."""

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
    clean_count: int
    detected_incomplete_count: int
    unqualified_count: int
    workload_duration_range_nanoseconds: tuple[int, int]
    workload_duration_median_nanoseconds: int


@dataclass(frozen=True)
class ProcessSensorBoundarySettingQualification:
    """Qualification of one setting over all five workloads and repetitions."""

    ring_capacity_bytes: int
    drain_interval_microseconds: int
    clean_runs: int
    detected_incomplete_runs: int
    unqualified_runs: int
    qualified: bool


@dataclass(frozen=True)
class ProcessSensorBoundarySetting:
    """Selected operating setting, without implying performance optimality."""

    ring_capacity_bytes: int
    drain_interval_microseconds: int


@dataclass(frozen=True)
class ProcessSensorBoundaryAnalysisReport:
    """Digest-bound qualification report derived from immutable Phase B evidence."""

    campaign_id: str
    campaign_plan_sha256: str
    boundary_selection_sha256: str
    boundary_outcome_sha256: str
    operating_point_policy: str
    runs: tuple[ProcessSensorBoundaryRunRow, ...]
    workload_groups: tuple[ProcessSensorBoundaryWorkloadGroup, ...]
    setting_qualifications: tuple[ProcessSensorBoundarySettingQualification, ...]
    selected_setting: ProcessSensorBoundarySetting | None
    schema_version: str = PROCESS_SENSOR_BOUNDARY_ANALYSIS_SCHEMA_V01


def _boundary_row(value: ProcessSensorScreeningRunRow) -> ProcessSensorBoundaryRunRow:
    return ProcessSensorBoundaryRunRow(
        **{field.name: getattr(value, field.name) for field in fields(value)}
    )


def _workload_key(row: ProcessSensorBoundaryRunRow) -> tuple[object, ...]:
    return (
        row.profile.value,
        row.operation_count,
        row.burst_size,
        row.worker_count,
        row.execs_per_worker,
        row.ring_capacity_bytes,
        row.drain_interval_microseconds,
    )


def _derive(
    rows: tuple[ProcessSensorBoundaryRunRow, ...],
) -> tuple[
    tuple[ProcessSensorBoundaryWorkloadGroup, ...],
    tuple[ProcessSensorBoundarySettingQualification, ...],
    ProcessSensorBoundarySetting | None,
]:
    grouped: dict[tuple[object, ...], list[ProcessSensorBoundaryRunRow]] = {}
    for row in rows:
        grouped.setdefault(_workload_key(row), []).append(row)
    groups = []
    for members in grouped.values():
        first = members[0]
        dispositions = tuple(item.trace_disposition for item in members)
        durations = tuple(item.workload_duration_nanoseconds for item in members)
        groups.append(
            ProcessSensorBoundaryWorkloadGroup(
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
                trace_dispositions=dispositions,
                ring_reservation_failures=tuple(
                    item.ring_reservation_failures for item in members
                ),
                workload_durations_nanoseconds=durations,
                clean_count=dispositions.count(CalibrationTraceDisposition.CLEAN),
                detected_incomplete_count=dispositions.count(
                    CalibrationTraceDisposition.DETECTED_INCOMPLETE
                ),
                unqualified_count=dispositions.count(
                    CalibrationTraceDisposition.UNQUALIFIED
                ),
                workload_duration_range_nanoseconds=(min(durations), max(durations)),
                workload_duration_median_nanoseconds=int(statistics.median(durations)),
            )
        )

    by_setting: dict[tuple[int, int], list[ProcessSensorBoundaryRunRow]] = {}
    for row in rows:
        by_setting.setdefault(
            (row.ring_capacity_bytes, row.drain_interval_microseconds), []
        ).append(row)
    qualifications = []
    for (ring, drain), members in sorted(by_setting.items()):
        dispositions = tuple(item.trace_disposition for item in members)
        clean = dispositions.count(CalibrationTraceDisposition.CLEAN)
        incomplete = dispositions.count(
            CalibrationTraceDisposition.DETECTED_INCOMPLETE
        )
        unqualified = dispositions.count(CalibrationTraceDisposition.UNQUALIFIED)
        qualifications.append(
            ProcessSensorBoundarySettingQualification(
                ring_capacity_bytes=ring,
                drain_interval_microseconds=drain,
                clean_runs=clean,
                detected_incomplete_runs=incomplete,
                unqualified_runs=unqualified,
                qualified=len(members) == 15 and clean == 15,
            )
        )
    eligible = [item for item in qualifications if item.qualified]
    chosen = min(
        eligible,
        key=lambda item: (-item.drain_interval_microseconds, item.ring_capacity_bytes),
        default=None,
    )
    selected = (
        None
        if chosen is None
        else ProcessSensorBoundarySetting(
            chosen.ring_capacity_bytes, chosen.drain_interval_microseconds
        )
    )
    return tuple(groups), tuple(qualifications), selected


def analyze_process_boundary_campaign(
    campaign_directory: Path,
) -> ProcessSensorBoundaryAnalysisReport:
    """Validate and analyze a complete sealed Phase B campaign read-only."""

    campaign = Path(campaign_directory)
    plan_path = campaign / "campaign-plan.json"
    selection_path = campaign / "boundary-selection.json"
    outcome_path = campaign / "boundary-outcome.json"
    try:
        plan = read_calibration_campaign_plan(plan_path)
        selection = read_boundary_selection(selection_path)
        outcome = read_boundary_outcome(outcome_path)
        validate_calibration_boundary_artifacts(plan, selection, outcome)
        if (
            outcome.termination is not CalibrationBoundaryTermination.COMPLETED
            or outcome.attempted_runs != 180
            or outcome.unqualified_runs != 0
        ):
            raise ProcessSensorBoundaryAnalysisError(
                "qualification requires a complete 180-run boundary campaign"
            )
        resolved = resolve_campaign_run_artifacts(
            campaign_directory=campaign,
            campaign_id=plan.campaign_id,
            campaign_plan_path=plan_path,
            campaign_outcome_path=outcome_path,
            expected_campaign_plan_sha256=outcome.campaign_plan_sha256,
            runs=outcome.runs,
        )
    except ProcessSensorBoundaryAnalysisError:
        raise
    except (OSError, ValueError, CampaignAnalysisError) as exc:
        raise ProcessSensorBoundaryAnalysisError(
            "boundary campaign sources failed validation"
        ) from exc

    entries = {entry.ordinal: entry for entry in plan.entries}
    rows = []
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
        except (OSError, ValueError, ProcessSensorScreeningAnalysisError) as exc:
            raise ProcessSensorBoundaryAnalysisError(
                f"invalid run evidence: {artifacts.run_id}"
            ) from exc
        if (
            result.run_id != entry.run_id
            or result.calibration_cell_sha256 != calibration_cell_sha256(entry.cell)
            or result.trace_disposition is not indexed.trace_disposition
        ):
            raise ProcessSensorBoundaryAnalysisError(
                f"run evidence does not match plan and index: {entry.run_id}"
            )
        workload = entry.cell.workload
        rows.append(
            ProcessSensorBoundaryRunRow(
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
    groups, qualifications, selected = _derive(materialized)
    if len(groups) != 60 or len(qualifications) != 12:
        raise ProcessSensorBoundaryAnalysisError(
            "boundary campaign does not contain the frozen 60-cell matrix"
        )
    return ProcessSensorBoundaryAnalysisReport(
        campaign_id=plan.campaign_id,
        campaign_plan_sha256=resolved.campaign_plan_sha256,
        boundary_selection_sha256=_sha256(selection_path),
        boundary_outcome_sha256=resolved.campaign_outcome_sha256,
        operating_point_policy=PROCESS_SENSOR_BOUNDARY_OPERATING_POINT_POLICY_V01,
        runs=materialized,
        workload_groups=groups,
        setting_qualifications=qualifications,
        selected_setting=selected,
    )


def _sha256(path: Path) -> str:
    from .storage.json_run_artifacts import sha256_file

    return sha256_file(path)


def _object(value: object, expected: set[str], context: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != expected:
        raise ProcessSensorBoundaryAnalysisError(
            f"{context} contains missing or unknown fields"
        )
    return value


def _integer(value: object, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProcessSensorBoundaryAnalysisError(f"{field} must be non-negative")
    return value


def _group_from_data(value: object) -> ProcessSensorBoundaryWorkloadGroup:
    names = {field.name for field in fields(ProcessSensorBoundaryWorkloadGroup)}
    data = _object(value, names, "workload group")
    try:
        return ProcessSensorBoundaryWorkloadGroup(
            profile=StressWorkloadProfile(data["profile"]),
            operation_count=data["operation_count"],
            burst_size=data["burst_size"],
            worker_count=data["worker_count"],
            execs_per_worker=data["execs_per_worker"],
            ring_capacity_bytes=_integer(data["ring_capacity_bytes"], "ring"),
            drain_interval_microseconds=_integer(data["drain_interval_microseconds"], "drain"),
            run_ordinals=tuple(data["run_ordinals"]),
            experimental_repeats=tuple(data["experimental_repeats"]),
            trace_dispositions=tuple(CalibrationTraceDisposition(item) for item in data["trace_dispositions"]),
            ring_reservation_failures=tuple(data["ring_reservation_failures"]),
            workload_durations_nanoseconds=tuple(data["workload_durations_nanoseconds"]),
            clean_count=_integer(data["clean_count"], "clean_count"),
            detected_incomplete_count=_integer(data["detected_incomplete_count"], "detected_incomplete_count"),
            unqualified_count=_integer(data["unqualified_count"], "unqualified_count"),
            workload_duration_range_nanoseconds=tuple(data["workload_duration_range_nanoseconds"]),
            workload_duration_median_nanoseconds=_integer(data["workload_duration_median_nanoseconds"], "median"),
        )
    except (TypeError, ValueError, KeyError) as exc:
        raise ProcessSensorBoundaryAnalysisError("invalid workload group") from exc


def _qualification_from_data(value: object) -> ProcessSensorBoundarySettingQualification:
    names = {field.name for field in fields(ProcessSensorBoundarySettingQualification)}
    data = _object(value, names, "setting qualification")
    if not isinstance(data["qualified"], bool):
        raise ProcessSensorBoundaryAnalysisError("qualified must be boolean")
    return ProcessSensorBoundarySettingQualification(
        ring_capacity_bytes=_integer(data["ring_capacity_bytes"], "ring"),
        drain_interval_microseconds=_integer(data["drain_interval_microseconds"], "drain"),
        clean_runs=_integer(data["clean_runs"], "clean_runs"),
        detected_incomplete_runs=_integer(data["detected_incomplete_runs"], "detected_incomplete_runs"),
        unqualified_runs=_integer(data["unqualified_runs"], "unqualified_runs"),
        qualified=data["qualified"],
    )


def read_process_boundary_analysis(path: Path) -> ProcessSensorBoundaryAnalysisReport:
    """Read a strict report and recompute every grouped qualification."""

    expected = {field.name for field in fields(ProcessSensorBoundaryAnalysisReport)}
    try:
        data = _object(json.loads(Path(path).read_text(encoding="utf-8")), expected, "boundary analysis")
        if data["schema_version"] != PROCESS_SENSOR_BOUNDARY_ANALYSIS_SCHEMA_V01:
            raise ProcessSensorBoundaryAnalysisError("unsupported boundary analysis schema")
        if data["operating_point_policy"] != PROCESS_SENSOR_BOUNDARY_OPERATING_POINT_POLICY_V01:
            raise ProcessSensorBoundaryAnalysisError("unsupported operating-point policy")
        for name in ("campaign_plan_sha256", "boundary_selection_sha256", "boundary_outcome_sha256"):
            if not isinstance(data[name], str) or not _SHA256_RE.fullmatch(data[name]):
                raise ProcessSensorBoundaryAnalysisError(f"{name} must be a SHA-256 digest")
        runs = tuple(_boundary_row(_run_row(item)) for item in data["runs"])
        groups = tuple(_group_from_data(item) for item in data["workload_groups"])
        qualifications = tuple(_qualification_from_data(item) for item in data["setting_qualifications"])
        raw_selected = data["selected_setting"]
        selected = None
        if raw_selected is not None:
            selected_data = _object(raw_selected, {"ring_capacity_bytes", "drain_interval_microseconds"}, "selected setting")
            selected = ProcessSensorBoundarySetting(
                _integer(selected_data["ring_capacity_bytes"], "ring"),
                _integer(selected_data["drain_interval_microseconds"], "drain"),
            )
    except ProcessSensorBoundaryAnalysisError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ProcessSensorBoundaryAnalysisError(f"invalid boundary analysis JSON in {path}") from exc
    derived_groups, derived_qualifications, derived_selected = _derive(runs)
    if (groups, qualifications, selected) != (
        derived_groups, derived_qualifications, derived_selected
    ):
        raise ProcessSensorBoundaryAnalysisError(
            "derived boundary qualification does not match individual runs"
        )
    return ProcessSensorBoundaryAnalysisReport(
        campaign_id=data["campaign_id"],
        campaign_plan_sha256=data["campaign_plan_sha256"],
        boundary_selection_sha256=data["boundary_selection_sha256"],
        boundary_outcome_sha256=data["boundary_outcome_sha256"],
        operating_point_policy=data["operating_point_policy"],
        runs=runs,
        workload_groups=groups,
        setting_qualifications=qualifications,
        selected_setting=selected,
    )


def write_process_boundary_analysis(
    path: Path, report: ProcessSensorBoundaryAnalysisReport
) -> None:
    """Create one canonical report without overwriting another artifact."""

    if not isinstance(report, ProcessSensorBoundaryAnalysisReport):
        raise TypeError("report must be a ProcessSensorBoundaryAnalysisReport")
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = (json.dumps(_json_value(asdict(report)), allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(dir=destination.parent, prefix=f".{destination.name}.", suffix=".tmp")
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
