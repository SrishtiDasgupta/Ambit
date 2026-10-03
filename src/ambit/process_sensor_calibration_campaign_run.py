"""Portable fail-fast execution of an immutable calibration campaign."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Callable

from .process_sensor_calibration_run import (
    CalibrationExecutor,
    execute_calibration_run,
)
from .schemas.process_sensor_calibration import CalibrationTraceDisposition
from .schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignEntry,
    CalibrationCampaignRunIndexEntry,
    CalibrationCampaignTermination,
    ProcessSensorCalibrationCampaignOutcome,
    ProcessSensorCalibrationCampaignPlan,
)
from .process_sensor_calibration_campaign_validation import (
    validate_calibration_campaign_artifacts,
)
from .schemas.run_artifacts import RunPlan
from .storage.json_process_sensor_calibration import read_calibration_result
from .storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    write_calibration_campaign_outcome,
    write_calibration_campaign_plan,
)
from .storage.json_run_artifacts import read_run_outcome, sha256_file


class CalibrationCampaignExecutionError(ValueError):
    """Raised when a campaign cannot be safely assembled or executed."""


Clock = Callable[[], datetime]
RunPlanBuilder = Callable[[CalibrationCampaignEntry, datetime], RunPlan]


def _validate_run_plan(entry: CalibrationCampaignEntry, plan: RunPlan) -> None:
    if not isinstance(plan, RunPlan):
        raise CalibrationCampaignExecutionError(
            "run_plan_builder must return a RunPlan"
        )
    if plan.run_id != entry.run_id:
        raise CalibrationCampaignExecutionError(
            "run plan ID does not match the campaign entry"
        )
    if plan.experimental_repeat != entry.experimental_repeat:
        raise CalibrationCampaignExecutionError(
            "run plan repeat does not match the campaign entry"
        )


def execute_calibration_campaign(
    *,
    root: Path,
    plan: ProcessSensorCalibrationCampaignPlan,
    run_plan_builder: RunPlanBuilder,
    executor: CalibrationExecutor,
    clock: Clock,
) -> Path:
    """Execute planned runs in order and publish a final campaign index."""

    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(root_path)
    if not isinstance(plan, ProcessSensorCalibrationCampaignPlan):
        raise CalibrationCampaignExecutionError(
            "plan must be a ProcessSensorCalibrationCampaignPlan"
        )

    partial = root_path / f"{plan.campaign_id}.partial"
    final = root_path / plan.campaign_id
    if partial.exists() or final.exists():
        raise CalibrationCampaignExecutionError(
            f"campaign directory already exists for {plan.campaign_id}"
        )

    partial.mkdir(mode=0o700)
    runs_directory = partial / "runs"
    runs_directory.mkdir(mode=0o700)
    write_calibration_campaign_plan(partial / "campaign-plan.json", plan)

    indexed: list[CalibrationCampaignRunIndexEntry] = []
    clean_runs = 0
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
            continue
        stopping_run_id = entry.run_id
        break

    termination = (
        CalibrationCampaignTermination.COMPLETED
        if len(indexed) == len(plan.entries)
        and clean_runs == len(plan.entries)
        else CalibrationCampaignTermination.STOPPED_NON_CLEAN
    )
    outcome = ProcessSensorCalibrationCampaignOutcome(
        campaign_id=plan.campaign_id,
        campaign_plan_sha256=calibration_campaign_plan_sha256(plan),
        completed_at_utc=clock(),
        termination=termination,
        planned_runs=len(plan.entries),
        attempted_runs=len(indexed),
        clean_runs=clean_runs,
        stopping_run_id=stopping_run_id,
        runs=tuple(indexed),
    )
    validate_calibration_campaign_artifacts(plan, outcome)
    write_calibration_campaign_outcome(
        partial / "campaign-outcome.json", outcome
    )

    if final.exists():
        raise CalibrationCampaignExecutionError(
            f"final campaign directory already exists for {plan.campaign_id}"
        )
    os.rename(partial, final)
    return final
