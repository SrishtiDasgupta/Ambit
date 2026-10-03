"""Immutable plan contracts for process-sensor calibration campaigns."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .process_sensor_calibration import (
    CalibrationTraceDisposition,
    ProcessSensorCalibrationCell,
)


PROCESS_SENSOR_CALIBRATION_CAMPAIGN_PLAN_SCHEMA_V01 = (
    "ambit.process-sensor-calibration-campaign-plan/v0.1"
)
PROCESS_SENSOR_CALIBRATION_CAMPAIGN_OUTCOME_SCHEMA_V01 = (
    "ambit.process-sensor-calibration-campaign-outcome/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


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


def _sha256(value: str, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ProcessSensorCalibrationCampaignValidationError(
            f"{field} must be a lowercase 64-character SHA-256 digest"
        )


def _utc(value: datetime, field: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise ProcessSensorCalibrationCampaignValidationError(
            f"{field} must be timezone-aware UTC"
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
        _utc(self.created_at_utc, "created_at_utc")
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


class CalibrationCampaignTermination(str, enum.Enum):
    """Why an otherwise sealed campaign stopped executing entries."""

    COMPLETED = "completed"
    STOPPED_NON_CLEAN = "stopped-non-clean"


@dataclass(frozen=True)
class CalibrationCampaignRunIndexEntry:
    """Digest-bound pointer to one sealed run inside a campaign."""

    ordinal: int
    run_id: str
    relative_path: str
    trace_disposition: CalibrationTraceDisposition
    run_outcome_sha256: str
    calibration_validation_sha256: str

    def __post_init__(self) -> None:
        _positive_integer(self.ordinal, "ordinal")
        _simple_name(self.run_id, "run_id")
        if self.relative_path != f"runs/{self.run_id}":
            raise ProcessSensorCalibrationCampaignValidationError(
                "relative_path must be the indexed run below runs/"
            )
        if not isinstance(self.trace_disposition, CalibrationTraceDisposition):
            raise ProcessSensorCalibrationCampaignValidationError(
                "trace_disposition must be a CalibrationTraceDisposition"
            )
        _sha256(self.run_outcome_sha256, "run_outcome_sha256")
        _sha256(
            self.calibration_validation_sha256,
            "calibration_validation_sha256",
        )


@dataclass(frozen=True)
class ProcessSensorCalibrationCampaignOutcome:
    """Final index for a completed or deliberately stopped campaign."""

    campaign_id: str
    campaign_plan_sha256: str
    completed_at_utc: datetime
    termination: CalibrationCampaignTermination
    planned_runs: int
    attempted_runs: int
    clean_runs: int
    stopping_run_id: str | None
    runs: tuple[CalibrationCampaignRunIndexEntry, ...]
    schema_version: str = PROCESS_SENSOR_CALIBRATION_CAMPAIGN_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        _simple_name(self.campaign_id, "campaign_id")
        if self.schema_version != PROCESS_SENSOR_CALIBRATION_CAMPAIGN_OUTCOME_SCHEMA_V01:
            raise ProcessSensorCalibrationCampaignValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        _sha256(self.campaign_plan_sha256, "campaign_plan_sha256")
        _utc(self.completed_at_utc, "completed_at_utc")
        if not isinstance(self.termination, CalibrationCampaignTermination):
            raise ProcessSensorCalibrationCampaignValidationError(
                "termination must be a CalibrationCampaignTermination"
            )
        _positive_integer(self.planned_runs, "planned_runs")
        _positive_integer(self.attempted_runs, "attempted_runs")
        if (
            not isinstance(self.clean_runs, int)
            or isinstance(self.clean_runs, bool)
            or self.clean_runs < 0
        ):
            raise ProcessSensorCalibrationCampaignValidationError(
                "clean_runs must be a non-negative integer"
            )
        if self.attempted_runs > self.planned_runs:
            raise ProcessSensorCalibrationCampaignValidationError(
                "attempted_runs cannot exceed planned_runs"
            )
        if (
            not isinstance(self.runs, tuple)
            or len(self.runs) != self.attempted_runs
            or any(
                not isinstance(item, CalibrationCampaignRunIndexEntry)
                for item in self.runs
            )
        ):
            raise ProcessSensorCalibrationCampaignValidationError(
                "runs must index every attempted run"
            )
        if tuple(item.ordinal for item in self.runs) != tuple(
            range(1, self.attempted_runs + 1)
        ):
            raise ProcessSensorCalibrationCampaignValidationError(
                "run index ordinals must be contiguous from one"
            )
        run_ids = tuple(item.run_id for item in self.runs)
        if len(set(run_ids)) != len(run_ids):
            raise ProcessSensorCalibrationCampaignValidationError(
                "run index run_id values must be unique"
            )

        dispositions = tuple(item.trace_disposition for item in self.runs)
        if self.termination is CalibrationCampaignTermination.COMPLETED:
            if (
                self.attempted_runs != self.planned_runs
                or self.clean_runs != self.attempted_runs
                or self.stopping_run_id is not None
                or any(
                    item is not CalibrationTraceDisposition.CLEAN
                    for item in dispositions
                )
            ):
                raise ProcessSensorCalibrationCampaignValidationError(
                    "completed campaign must index every planned run as clean"
                )
        elif (
            self.clean_runs != self.attempted_runs - 1
            or not isinstance(self.stopping_run_id, str)
            or self.stopping_run_id != self.runs[-1].run_id
            or any(
                item is not CalibrationTraceDisposition.CLEAN
                for item in dispositions[:-1]
            )
            or dispositions[-1] is CalibrationTraceDisposition.CLEAN
        ):
            raise ProcessSensorCalibrationCampaignValidationError(
                "stopped campaign must end at its first non-clean run"
            )
