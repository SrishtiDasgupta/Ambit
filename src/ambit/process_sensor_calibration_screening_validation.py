"""Cross-artifact checks for a process-sensor screening campaign."""

from __future__ import annotations

from .schemas.process_sensor_calibration_campaign import (
    ProcessSensorCalibrationCampaignPlan,
)
from .schemas.process_sensor_calibration import CalibrationStage
from .schemas.process_sensor_calibration_screening import (
    ProcessSensorCalibrationScreeningOutcome,
    ProcessSensorCalibrationScreeningValidationError,
)
from .storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
)


def validate_calibration_screening_artifacts(
    plan: ProcessSensorCalibrationCampaignPlan,
    outcome: ProcessSensorCalibrationScreeningOutcome,
) -> None:
    """Cross-check a screening outcome against its frozen campaign plan."""

    if not isinstance(plan, ProcessSensorCalibrationCampaignPlan):
        raise ProcessSensorCalibrationScreeningValidationError(
            "plan must be a ProcessSensorCalibrationCampaignPlan"
        )
    if not isinstance(outcome, ProcessSensorCalibrationScreeningOutcome):
        raise ProcessSensorCalibrationScreeningValidationError(
            "outcome must be a ProcessSensorCalibrationScreeningOutcome"
        )
    if any(
        entry.cell.stage is not CalibrationStage.SCREENING
        for entry in plan.entries
    ):
        raise ProcessSensorCalibrationScreeningValidationError(
            "every screening plan cell must use the screening stage"
        )
    if outcome.campaign_id != plan.campaign_id:
        raise ProcessSensorCalibrationScreeningValidationError(
            "screening outcome ID does not match plan"
        )
    if outcome.campaign_plan_sha256 != calibration_campaign_plan_sha256(plan):
        raise ProcessSensorCalibrationScreeningValidationError(
            "screening outcome digest does not match plan"
        )
    if outcome.completed_at_utc < plan.created_at_utc:
        raise ProcessSensorCalibrationScreeningValidationError(
            "screening completion cannot predate plan creation"
        )
    if outcome.planned_runs != len(plan.entries):
        raise ProcessSensorCalibrationScreeningValidationError(
            "planned_runs does not match screening plan"
        )
    for declared, indexed in zip(plan.entries, outcome.runs):
        if declared.ordinal != indexed.ordinal or declared.run_id != indexed.run_id:
            raise ProcessSensorCalibrationScreeningValidationError(
                "screening run index does not match planned prefix"
            )
