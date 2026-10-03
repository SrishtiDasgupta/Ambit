"""Immutable plan contracts for process-sensor calibration campaigns."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .process_sensor_calibration import ProcessSensorCalibrationCell


PROCESS_SENSOR_CALIBRATION_CAMPAIGN_PLAN_SCHEMA_V01 = (
    "ambit.process-sensor-calibration-campaign-plan/v0.1"
)


class ProcessSensorCalibrationCampaignValidationError(ValueError):
    """Raised when a campaign plan violates its immutable schema."""


def _positive_integer(value: int, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ProcessSensorCalibrationCampaignValidationError(
            f"{field} must be a positive integer"
        )


def _simple_name(value: str, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value in (".", "..")
        or "/" in value
        or "\x00" in value
    ):
        raise ProcessSensorCalibrationCampaignValidationError(
            f"{field} must be a simple non-empty name"
        )


@dataclass(frozen=True)
class CalibrationCampaignEntry:
    """One predeclared run in a calibration campaign."""

    ordinal: int
    run_id: str
    experimental_repeat: int
    cell: ProcessSensorCalibrationCell

    def __post_init__(self) -> None:
        _positive_integer(self.ordinal, "ordinal")
        _simple_name(self.run_id, "run_id")
        _positive_integer(self.experimental_repeat, "experimental_repeat")
        if not isinstance(self.cell, ProcessSensorCalibrationCell):
            raise ProcessSensorCalibrationCampaignValidationError(
                "cell must be a ProcessSensorCalibrationCell"
            )


@dataclass(frozen=True)
class ProcessSensorCalibrationCampaignPlan:
    """Complete ordered run declaration frozen before campaign execution."""

    campaign_id: str
    created_at_utc: datetime
    entries: tuple[CalibrationCampaignEntry, ...]
    schema_version: str = PROCESS_SENSOR_CALIBRATION_CAMPAIGN_PLAN_SCHEMA_V01

    def __post_init__(self) -> None:
        _simple_name(self.campaign_id, "campaign_id")
        if self.schema_version != PROCESS_SENSOR_CALIBRATION_CAMPAIGN_PLAN_SCHEMA_V01:
            raise ProcessSensorCalibrationCampaignValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if (
            not isinstance(self.created_at_utc, datetime)
            or self.created_at_utc.tzinfo is None
            or self.created_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.created_at_utc)
        ):
            raise ProcessSensorCalibrationCampaignValidationError(
                "created_at_utc must be timezone-aware UTC"
            )
        if (
            not isinstance(self.entries, tuple)
            or not self.entries
            or any(
                not isinstance(item, CalibrationCampaignEntry)
                for item in self.entries
            )
        ):
            raise ProcessSensorCalibrationCampaignValidationError(
                "entries must be a non-empty tuple of CalibrationCampaignEntry"
            )
        if tuple(item.ordinal for item in self.entries) != tuple(
            range(1, len(self.entries) + 1)
        ):
            raise ProcessSensorCalibrationCampaignValidationError(
                "entry ordinals must be contiguous from one"
            )
        run_ids = tuple(item.run_id for item in self.entries)
        if len(set(run_ids)) != len(run_ids):
            raise ProcessSensorCalibrationCampaignValidationError(
                "entry run_id values must be unique"
            )
