"""Read-only analysis of a sealed process-sensor screening campaign."""

from __future__ import annotations

import json
import os
import re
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
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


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


def _object(value: object, fields: set[str], context: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise ProcessSensorScreeningAnalysisError(
            f"{context} contains missing or unknown fields"
        )
    return value


def _integer(value: object, field: str, *, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ProcessSensorScreeningAnalysisError(
            f"{field} must be an integer >= {minimum}"
        )
    return value


def _optional_integer(value: object, field: str) -> int | None:
    return None if value is None else _integer(value, field)


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise ProcessSensorScreeningAnalysisError(f"{field} must be non-empty text")
    return value


def _counts(value: object, context: str) -> ProcessEventCounts:
    data = _object(value, {"fork", "exec", "exit"}, context)
    return ProcessEventCounts(
        fork=_integer(data["fork"], f"{context}.fork"),
        exec=_integer(data["exec"], f"{context}.exec"),
        exit=_integer(data["exit"], f"{context}.exit"),
    )


def _peaks(value: object, context: str) -> PeakEventCounts:
    data = _object(
        value,
        {
            "one_millisecond",
            "ten_milliseconds",
            "one_hundred_milliseconds",
        },
        context,
    )
    return PeakEventCounts(
        one_millisecond=_integer(
            data["one_millisecond"], f"{context}.one_millisecond"
        ),
        ten_milliseconds=_integer(
            data["ten_milliseconds"], f"{context}.ten_milliseconds"
        ),
        one_hundred_milliseconds=_integer(
            data["one_hundred_milliseconds"],
            f"{context}.one_hundred_milliseconds",
        ),
    )


_RUN_FIELDS = {
    "ordinal",
    "run_id",
    "experimental_repeat",
    "cell_id",
    "profile",
    "operation_count",
    "burst_size",
    "worker_count",
    "execs_per_worker",
    "ring_capacity_bytes",
    "drain_interval_microseconds",
    "trace_disposition",
    "workload_completed",
    "workload_duration_nanoseconds",
    "expected_events",
    "observed_events",
    "event_span_nanoseconds",
    "peak_event_counts",
    "failures",
    "health_status",
    "health_error_code",
    "kernel_events_observed",
    "ring_events_submitted",
    "ring_reservation_failures",
    "userspace_events_received",
    "abi_records_rejected",
    "events_written",
    "userspace_write_failures",
}


def _run_row(value: object) -> ProcessSensorScreeningRunRow:
    data = _object(value, _RUN_FIELDS, "run row")
    failures = data["failures"]
    if not isinstance(failures, list):
        raise ProcessSensorScreeningAnalysisError("failures must be an array")
    if not isinstance(data["workload_completed"], bool):
        raise ProcessSensorScreeningAnalysisError(
            "workload_completed must be boolean"
        )
    error_code = data["health_error_code"]
    if error_code is not None and not isinstance(error_code, str):
        raise ProcessSensorScreeningAnalysisError(
            "health_error_code must be text or null"
        )
    try:
        observed = (
            None
            if data["observed_events"] is None
            else _counts(data["observed_events"], "observed_events")
        )
        peaks = (
            None
            if data["peak_event_counts"] is None
            else _peaks(data["peak_event_counts"], "peak_event_counts")
        )
        return ProcessSensorScreeningRunRow(
            ordinal=_integer(data["ordinal"], "ordinal", minimum=1),
            run_id=_text(data["run_id"], "run_id"),
            experimental_repeat=_integer(
                data["experimental_repeat"], "experimental_repeat", minimum=1
            ),
            cell_id=_text(data["cell_id"], "cell_id"),
            profile=StressWorkloadProfile(data["profile"]),
            operation_count=_optional_integer(
                data["operation_count"], "operation_count"
            ),
            burst_size=_optional_integer(data["burst_size"], "burst_size"),
            worker_count=_optional_integer(data["worker_count"], "worker_count"),
            execs_per_worker=_optional_integer(
                data["execs_per_worker"], "execs_per_worker"
            ),
            ring_capacity_bytes=_integer(
                data["ring_capacity_bytes"], "ring_capacity_bytes", minimum=1
            ),
            drain_interval_microseconds=_integer(
                data["drain_interval_microseconds"],
                "drain_interval_microseconds",
                minimum=1,
            ),
            trace_disposition=CalibrationTraceDisposition(
                data["trace_disposition"]
            ),
            workload_completed=data["workload_completed"],
            workload_duration_nanoseconds=_integer(
                data["workload_duration_nanoseconds"],
                "workload_duration_nanoseconds",
            ),
            expected_events=_counts(data["expected_events"], "expected_events"),
            observed_events=observed,
            event_span_nanoseconds=_optional_integer(
                data["event_span_nanoseconds"], "event_span_nanoseconds"
            ),
            peak_event_counts=peaks,
            failures=tuple(CalibrationFailure(item) for item in failures),
            health_status=ProcessSensorStatus(data["health_status"]),
            health_error_code=error_code,
            kernel_events_observed=_integer(
                data["kernel_events_observed"], "kernel_events_observed"
            ),
            ring_events_submitted=_integer(
                data["ring_events_submitted"], "ring_events_submitted"
            ),
            ring_reservation_failures=_integer(
                data["ring_reservation_failures"], "ring_reservation_failures"
            ),
            userspace_events_received=_integer(
                data["userspace_events_received"], "userspace_events_received"
            ),
            abi_records_rejected=_integer(
                data["abi_records_rejected"], "abi_records_rejected"
            ),
            events_written=_integer(data["events_written"], "events_written"),
            userspace_write_failures=_integer(
                data["userspace_write_failures"], "userspace_write_failures"
            ),
        )
    except (TypeError, ValueError) as exc:
        if isinstance(exc, ProcessSensorScreeningAnalysisError):
            raise
        raise ProcessSensorScreeningAnalysisError("invalid run row") from exc


_GROUP_FIELDS = {
    "profile",
    "operation_count",
    "burst_size",
    "worker_count",
    "execs_per_worker",
    "ring_capacity_bytes",
    "drain_interval_microseconds",
    "run_ordinals",
    "experimental_repeats",
    "trace_dispositions",
    "ring_reservation_failures",
    "workload_durations_nanoseconds",
    "peak_event_counts",
}


def _integer_tuple(value: object, field: str, *, minimum: int = 0) -> tuple[int, ...]:
    if not isinstance(value, list):
        raise ProcessSensorScreeningAnalysisError(f"{field} must be an array")
    return tuple(_integer(item, field, minimum=minimum) for item in value)


def _group_row(value: object) -> ProcessSensorScreeningGroup:
    data = _object(value, _GROUP_FIELDS, "group row")
    dispositions = data["trace_dispositions"]
    peak_values = data["peak_event_counts"]
    if not isinstance(dispositions, list) or not isinstance(peak_values, list):
        raise ProcessSensorScreeningAnalysisError(
            "group dispositions and peaks must be arrays"
        )
    try:
        return ProcessSensorScreeningGroup(
            profile=StressWorkloadProfile(data["profile"]),
            operation_count=_optional_integer(
                data["operation_count"], "operation_count"
            ),
            burst_size=_optional_integer(data["burst_size"], "burst_size"),
            worker_count=_optional_integer(data["worker_count"], "worker_count"),
            execs_per_worker=_optional_integer(
                data["execs_per_worker"], "execs_per_worker"
            ),
            ring_capacity_bytes=_integer(
                data["ring_capacity_bytes"], "ring_capacity_bytes", minimum=1
            ),
            drain_interval_microseconds=_integer(
                data["drain_interval_microseconds"],
                "drain_interval_microseconds",
                minimum=1,
            ),
            run_ordinals=_integer_tuple(
                data["run_ordinals"], "run_ordinals", minimum=1
            ),
            experimental_repeats=_integer_tuple(
                data["experimental_repeats"],
                "experimental_repeats",
                minimum=1,
            ),
            trace_dispositions=tuple(
                CalibrationTraceDisposition(item) for item in dispositions
            ),
            ring_reservation_failures=_integer_tuple(
                data["ring_reservation_failures"], "ring_reservation_failures"
            ),
            workload_durations_nanoseconds=_integer_tuple(
                data["workload_durations_nanoseconds"],
                "workload_durations_nanoseconds",
            ),
            peak_event_counts=tuple(
                None if item is None else _peaks(item, "peak_event_counts")
                for item in peak_values
            ),
        )
    except (TypeError, ValueError) as exc:
        if isinstance(exc, ProcessSensorScreeningAnalysisError):
            raise
        raise ProcessSensorScreeningAnalysisError("invalid group row") from exc


def read_process_screening_analysis(
    path: Path,
) -> ProcessSensorScreeningAnalysisReport:
    """Read and cross-check one exact canonical screening analysis report."""

    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        data = _object(
            value,
            {
                "schema_version",
                "campaign_id",
                "campaign_plan_sha256",
                "screening_outcome_sha256",
                "runs",
                "groups",
            },
            "screening analysis",
        )
        if data["schema_version"] != PROCESS_SENSOR_SCREENING_ANALYSIS_SCHEMA_V01:
            raise ProcessSensorScreeningAnalysisError(
                "unsupported screening analysis schema"
            )
        for field in ("campaign_plan_sha256", "screening_outcome_sha256"):
            if not isinstance(data[field], str) or not _SHA256_RE.fullmatch(data[field]):
                raise ProcessSensorScreeningAnalysisError(
                    f"{field} must be a lowercase SHA-256 digest"
                )
        if not isinstance(data["runs"], list) or not isinstance(data["groups"], list):
            raise ProcessSensorScreeningAnalysisError(
                "runs and groups must be arrays"
            )
        runs = tuple(_run_row(item) for item in data["runs"])
        groups = tuple(_group_row(item) for item in data["groups"])
    except ProcessSensorScreeningAnalysisError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ProcessSensorScreeningAnalysisError(
            f"invalid screening analysis JSON in {path}"
        ) from exc
    if tuple(item.ordinal for item in runs) != tuple(range(1, len(runs) + 1)):
        raise ProcessSensorScreeningAnalysisError(
            "run ordinals must be contiguous from one"
        )
    if _group(runs) != groups:
        raise ProcessSensorScreeningAnalysisError(
            "grouped measurements do not match the individual runs"
        )
    return ProcessSensorScreeningAnalysisReport(
        campaign_id=_text(data["campaign_id"], "campaign_id"),
        campaign_plan_sha256=data["campaign_plan_sha256"],
        screening_outcome_sha256=data["screening_outcome_sha256"],
        runs=runs,
        groups=groups,
    )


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
