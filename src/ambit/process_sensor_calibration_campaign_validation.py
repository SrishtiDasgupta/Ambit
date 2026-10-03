"""Cross-artifact validation for process-sensor calibration campaigns."""

from __future__ import annotations

from .schemas.process_sensor_calibration_campaign import (
    ProcessSensorCalibrationCampaignOutcome,
    ProcessSensorCalibrationCampaignPlan,
    ProcessSensorCalibrationCampaignValidationError,
)
from .storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
)


def validate_calibration_campaign_artifacts(
    plan: ProcessSensorCalibrationCampaignPlan,
    outcome: ProcessSensorCalibrationCampaignOutcome,
) -> None:
    """Cross-check a final campaign outcome against its frozen plan."""

    if not isinstance(plan, ProcessSensorCalibrationCampaignPlan):
        raise ProcessSensorCalibrationCampaignValidationError(
            "plan must be a ProcessSensorCalibrationCampaignPlan"
        )
    if not isinstance(outcome, ProcessSensorCalibrationCampaignOutcome):
        raise ProcessSensorCalibrationCampaignValidationError(
            "outcome must be a ProcessSensorCalibrationCampaignOutcome"
        )
    if outcome.campaign_id != plan.campaign_id:
        raise ProcessSensorCalibrationCampaignValidationError(
            "campaign outcome ID does not match plan"
        )
    if outcome.campaign_plan_sha256 != calibration_campaign_plan_sha256(plan):
        raise ProcessSensorCalibrationCampaignValidationError(
            "campaign outcome digest does not match plan"
        )
    if outcome.completed_at_utc < plan.created_at_utc:
        raise ProcessSensorCalibrationCampaignValidationError(
            "campaign completion cannot predate plan creation"
        )
    if outcome.planned_runs != len(plan.entries):
        raise ProcessSensorCalibrationCampaignValidationError(
            "planned_runs does not match campaign plan"
        )
    for declared, indexed in zip(plan.entries, outcome.runs):
        if declared.ordinal != indexed.ordinal or declared.run_id != indexed.run_id:
            raise ProcessSensorCalibrationCampaignValidationError(
                "campaign run index does not match planned prefix"
            )
