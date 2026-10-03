"""Portable execution of source-bound process-sensor boundary campaigns."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Callable

from .process_sensor_calibration_campaign_run import RunPlanBuilder
from .process_sensor_calibration_run import CalibrationExecutor, execute_calibration_run
from .process_sensor_boundary_validation import validate_calibration_boundary_artifacts
from .schemas.process_sensor_boundary import ProcessSensorBoundarySelection
from .schemas.process_sensor_boundary_outcome import (
    CalibrationBoundaryTermination,
    ProcessSensorBoundaryOutcomeValidationError,
    ProcessSensorCalibrationBoundaryOutcome,
)
from .schemas.process_sensor_calibration import CalibrationStage, CalibrationTraceDisposition
from .schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignEntry,
    CalibrationCampaignRunIndexEntry,
    ProcessSensorCalibrationCampaignPlan,
)
from .schemas.run_artifacts import RunPlan
from .storage.json_process_sensor_boundary import (
    boundary_selection_sha256,
    write_boundary_selection,
)
from .storage.json_process_sensor_boundary_outcome import write_boundary_outcome
from .storage.json_process_sensor_calibration import read_calibration_result
from .storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    write_calibration_campaign_plan,
)
from .storage.json_run_artifacts import read_run_outcome, sha256_file


class CalibrationBoundaryExecutionError(ValueError):
    """Raised when a boundary campaign cannot be safely executed."""


Clock = Callable[[], datetime]


def _validate_inputs(
    selection: ProcessSensorBoundarySelection,
    plan: ProcessSensorCalibrationCampaignPlan,
) -> None:
    if not isinstance(selection, ProcessSensorBoundarySelection):
        raise CalibrationBoundaryExecutionError(
            "selection must be a ProcessSensorBoundarySelection"
        )
    if not isinstance(plan, ProcessSensorCalibrationCampaignPlan):
        raise CalibrationBoundaryExecutionError(
            "plan must be a ProcessSensorCalibrationCampaignPlan"
        )
    if any(entry.cell.stage is not CalibrationStage.BOUNDARY for entry in plan.entries):
        raise CalibrationBoundaryExecutionError(
            "every boundary campaign cell must use the boundary stage"
        )
    if (
        selection.campaign_id != plan.campaign_id
        or selection.campaign_plan_sha256 != calibration_campaign_plan_sha256(plan)
    ):
        raise CalibrationBoundaryExecutionError(
            "selection does not match the boundary plan"
        )


def _validate_run_plan(entry: CalibrationCampaignEntry, plan: RunPlan) -> None:
    if not isinstance(plan, RunPlan):
        raise CalibrationBoundaryExecutionError(
            "run_plan_builder must return a RunPlan"
        )
    if plan.run_id != entry.run_id or plan.experimental_repeat != entry.experimental_repeat:
        raise CalibrationBoundaryExecutionError(
            "run plan identity does not match the boundary entry"
        )


def execute_calibration_boundary_campaign(
    *,
    root: Path,
    selection: ProcessSensorBoundarySelection,
    plan: ProcessSensorCalibrationCampaignPlan,
    run_plan_builder: RunPlanBuilder,
    executor: CalibrationExecutor,
    clock: Clock,
) -> Path:
    """Execute qualified boundary measurements and publish their bound index."""

    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(root_path)
    _validate_inputs(selection, plan)
    partial = root_path / f"{plan.campaign_id}.partial"
    final = root_path / plan.campaign_id
    if partial.exists() or final.exists():
        raise CalibrationBoundaryExecutionError(
            f"boundary campaign directory already exists for {plan.campaign_id}"
        )
    partial.mkdir(mode=0o700)
    runs_directory = partial / "runs"
    runs_directory.mkdir(mode=0o700)
    write_boundary_selection(partial / "boundary-selection.json", selection)
    write_calibration_campaign_plan(partial / "campaign-plan.json", plan)

    indexed: list[CalibrationCampaignRunIndexEntry] = []
    clean_runs = 0
    incomplete_runs = 0
    unqualified_runs = 0
    stopping_run_id: str | None = None
    for entry in plan.entries:
        run_plan = run_plan_builder(entry, clock())
        _validate_run_plan(entry, run_plan)
        run_directory = execute_calibration_run(
            root=runs_directory,
            plan=run_plan,
            cell=entry.cell,
            executor=executor,
            clock=clock,
        )
        result_path = run_directory / "derived/calibration-validation.json"
        run_outcome_path = run_directory / "run-outcome.json"
        result = read_calibration_result(result_path)
        read_run_outcome(run_outcome_path)
        indexed.append(
            CalibrationCampaignRunIndexEntry(
                ordinal=entry.ordinal,
                run_id=entry.run_id,
                relative_path=f"runs/{entry.run_id}",
                trace_disposition=result.trace_disposition,
                run_outcome_sha256=sha256_file(run_outcome_path),
                calibration_validation_sha256=sha256_file(result_path),
            )
        )
        if result.trace_disposition is CalibrationTraceDisposition.CLEAN:
            clean_runs += 1
        elif result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE:
            incomplete_runs += 1
        else:
            unqualified_runs += 1
            stopping_run_id = entry.run_id
            break

    termination = (
        CalibrationBoundaryTermination.COMPLETED
        if len(indexed) == len(plan.entries) and unqualified_runs == 0
        else CalibrationBoundaryTermination.STOPPED_UNQUALIFIED
    )
    outcome = ProcessSensorCalibrationBoundaryOutcome(
        campaign_id=plan.campaign_id,
        boundary_selection_sha256=boundary_selection_sha256(selection),
        campaign_plan_sha256=calibration_campaign_plan_sha256(plan),
        completed_at_utc=clock(),
        termination=termination,
        planned_runs=len(plan.entries),
        attempted_runs=len(indexed),
        clean_runs=clean_runs,
        detected_incomplete_runs=incomplete_runs,
        unqualified_runs=unqualified_runs,
        stopping_run_id=stopping_run_id,
        runs=tuple(indexed),
    )
    try:
        validate_calibration_boundary_artifacts(plan, selection, outcome)
    except ProcessSensorBoundaryOutcomeValidationError as exc:
        raise CalibrationBoundaryExecutionError(
            "boundary outcome failed cross-artifact validation"
        ) from exc
    write_boundary_outcome(partial / "boundary-outcome.json", outcome)
    if final.exists():
        raise CalibrationBoundaryExecutionError(
            f"final boundary directory already exists for {plan.campaign_id}"
        )
    os.rename(partial, final)
    return final
