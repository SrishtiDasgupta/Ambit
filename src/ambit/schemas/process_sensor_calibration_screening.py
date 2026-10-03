"""Outcome contracts for bounded process-sensor screening campaigns."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .process_sensor_calibration import CalibrationTraceDisposition
from .process_sensor_calibration_campaign import CalibrationCampaignRunIndexEntry


PROCESS_SENSOR_CALIBRATION_SCREENING_OUTCOME_SCHEMA_V01 = (
    "ambit.process-sensor-calibration-screening-outcome/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ProcessSensorCalibrationScreeningValidationError(ValueError):
    """Raised when a screening outcome violates its immutable contract."""


class CalibrationScreeningTermination(str, enum.Enum):
    """Why a screening campaign stopped executing planned entries."""

    COMPLETED = "completed"
    STOPPED_UNQUALIFIED = "stopped-unqualified"


def _simple_name(value: object, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value in (".", "..")
        or "/" in value
        or "\x00" in value
    ):
        raise ProcessSensorCalibrationScreeningValidationError(
            f"{field} must be a simple non-empty name"
        )


def _nonnegative(value: object, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProcessSensorCalibrationScreeningValidationError(
            f"{field} must be a non-negative integer"
        )


@dataclass(frozen=True)
class ProcessSensorCalibrationScreeningOutcome:
    """Final accounting in which detected loss remains a valid measurement."""

    campaign_id: str
    campaign_plan_sha256: str
    completed_at_utc: datetime
    termination: CalibrationScreeningTermination
    planned_runs: int
    attempted_runs: int
    clean_runs: int
    detected_incomplete_runs: int
    unqualified_runs: int
    stopping_run_id: str | None
    runs: tuple[CalibrationCampaignRunIndexEntry, ...]
    schema_version: str = PROCESS_SENSOR_CALIBRATION_SCREENING_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        _simple_name(self.campaign_id, "campaign_id")
        if self.schema_version != PROCESS_SENSOR_CALIBRATION_SCREENING_OUTCOME_SCHEMA_V01:
            raise ProcessSensorCalibrationScreeningValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if (
            not isinstance(self.campaign_plan_sha256, str)
            or not _SHA256_RE.fullmatch(self.campaign_plan_sha256)
        ):
            raise ProcessSensorCalibrationScreeningValidationError(
                "campaign_plan_sha256 must be a lowercase SHA-256 digest"
            )
        if (
            not isinstance(self.completed_at_utc, datetime)
            or self.completed_at_utc.tzinfo is None
            or self.completed_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.completed_at_utc)
        ):
            raise ProcessSensorCalibrationScreeningValidationError(
                "completed_at_utc must be timezone-aware UTC"
            )
        if not isinstance(self.termination, CalibrationScreeningTermination):
            raise ProcessSensorCalibrationScreeningValidationError(
                "termination must be a CalibrationScreeningTermination"
            )
        for field in (
            "planned_runs",
            "attempted_runs",
            "clean_runs",
            "detected_incomplete_runs",
            "unqualified_runs",
        ):
            _nonnegative(getattr(self, field), field)
        if self.planned_runs < 1 or self.attempted_runs < 1:
            raise ProcessSensorCalibrationScreeningValidationError(
                "planned_runs and attempted_runs must be positive"
            )
        if self.attempted_runs > self.planned_runs:
            raise ProcessSensorCalibrationScreeningValidationError(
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
            raise ProcessSensorCalibrationScreeningValidationError(
                "runs must index every attempted run"
            )
        if tuple(item.ordinal for item in self.runs) != tuple(
            range(1, self.attempted_runs + 1)
        ):
            raise ProcessSensorCalibrationScreeningValidationError(
                "run index ordinals must be contiguous from one"
            )
        if len({item.run_id for item in self.runs}) != len(self.runs):
            raise ProcessSensorCalibrationScreeningValidationError(
                "run index run_id values must be unique"
            )

        dispositions = tuple(item.trace_disposition for item in self.runs)
        observed_clean = dispositions.count(CalibrationTraceDisposition.CLEAN)
        observed_incomplete = dispositions.count(
            CalibrationTraceDisposition.DETECTED_INCOMPLETE
        )
        observed_unqualified = dispositions.count(
            CalibrationTraceDisposition.UNQUALIFIED
        )
        if (
            self.clean_runs != observed_clean
            or self.detected_incomplete_runs != observed_incomplete
            or self.unqualified_runs != observed_unqualified
            or self.clean_runs
            + self.detected_incomplete_runs
            + self.unqualified_runs
            != self.attempted_runs
        ):
            raise ProcessSensorCalibrationScreeningValidationError(
                "screening disposition counts do not match indexed runs"
            )

        if self.termination is CalibrationScreeningTermination.COMPLETED:
            if (
                self.attempted_runs != self.planned_runs
                or self.unqualified_runs != 0
                or self.stopping_run_id is not None
            ):
                raise ProcessSensorCalibrationScreeningValidationError(
                    "completed screening must attempt all runs without unqualified evidence"
                )
        elif (
            self.unqualified_runs != 1
            or self.runs[-1].trace_disposition
            is not CalibrationTraceDisposition.UNQUALIFIED
            or any(
                item is CalibrationTraceDisposition.UNQUALIFIED
                for item in dispositions[:-1]
            )
            or not isinstance(self.stopping_run_id, str)
            or self.stopping_run_id != self.runs[-1].run_id
        ):
            raise ProcessSensorCalibrationScreeningValidationError(
                "stopped screening must end at its first unqualified run"
            )
