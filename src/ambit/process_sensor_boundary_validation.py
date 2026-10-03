"""Cross-artifact validation for a process-sensor boundary campaign."""

from __future__ import annotations

from .schemas.process_sensor_boundary import ProcessSensorBoundarySelection
from .schemas.process_sensor_boundary_outcome import (
    ProcessSensorBoundaryOutcomeValidationError,
    ProcessSensorCalibrationBoundaryOutcome,
)
from .schemas.process_sensor_calibration import CalibrationStage
from .schemas.process_sensor_calibration_campaign import (
    ProcessSensorCalibrationCampaignPlan,
)
from .storage.json_process_sensor_boundary import boundary_selection_sha256
from .storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
)


def validate_calibration_boundary_artifacts(
    plan: ProcessSensorCalibrationCampaignPlan,
    selection: ProcessSensorBoundarySelection,
    outcome: ProcessSensorCalibrationBoundaryOutcome,
) -> None:
    """Cross-check a selection, boundary plan, and final outcome."""

    if not isinstance(plan, ProcessSensorCalibrationCampaignPlan):
        raise ProcessSensorBoundaryOutcomeValidationError(
            "plan must be a ProcessSensorCalibrationCampaignPlan"
        )
    if not isinstance(selection, ProcessSensorBoundarySelection):
        raise ProcessSensorBoundaryOutcomeValidationError(
            "selection must be a ProcessSensorBoundarySelection"
        )
    if not isinstance(outcome, ProcessSensorCalibrationBoundaryOutcome):
        raise ProcessSensorBoundaryOutcomeValidationError(
            "outcome must be a ProcessSensorCalibrationBoundaryOutcome"
        )
    if any(entry.cell.stage is not CalibrationStage.BOUNDARY for entry in plan.entries):
        raise ProcessSensorBoundaryOutcomeValidationError(
            "every boundary plan cell must use the boundary stage"
        )
    if selection.campaign_id != plan.campaign_id:
        raise ProcessSensorBoundaryOutcomeValidationError(
            "selection campaign ID does not match plan"
        )
    plan_digest = calibration_campaign_plan_sha256(plan)
    if selection.campaign_plan_sha256 != plan_digest:
        raise ProcessSensorBoundaryOutcomeValidationError(
            "selection does not bind the campaign plan"
        )
    if outcome.campaign_id != plan.campaign_id:
        raise ProcessSensorBoundaryOutcomeValidationError(
            "boundary outcome ID does not match plan"
        )
    if outcome.campaign_plan_sha256 != plan_digest:
        raise ProcessSensorBoundaryOutcomeValidationError(
            "boundary outcome does not bind the campaign plan"
        )
    if outcome.boundary_selection_sha256 != boundary_selection_sha256(selection):
        raise ProcessSensorBoundaryOutcomeValidationError(
            "boundary outcome does not bind the selection"
        )
    if outcome.completed_at_utc < plan.created_at_utc:
        raise ProcessSensorBoundaryOutcomeValidationError(
            "boundary completion cannot predate plan creation"
        )
    if outcome.planned_runs != len(plan.entries):
        raise ProcessSensorBoundaryOutcomeValidationError(
            "planned_runs does not match boundary plan"
        )
    for declared, indexed in zip(plan.entries, outcome.runs):
        if declared.ordinal != indexed.ordinal or declared.run_id != indexed.run_id:
            raise ProcessSensorBoundaryOutcomeValidationError(
                "boundary run index does not match planned prefix"
            )
