"""Outcome contract for process-sensor boundary campaigns."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .process_sensor_calibration import CalibrationTraceDisposition
from .process_sensor_calibration_campaign import CalibrationCampaignRunIndexEntry


PROCESS_SENSOR_BOUNDARY_OUTCOME_SCHEMA_V01 = (
    "ambit.process-sensor-boundary-outcome/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ProcessSensorBoundaryOutcomeValidationError(ValueError):
    """Raised when a boundary outcome violates its immutable contract."""


class CalibrationBoundaryTermination(str, enum.Enum):
    """Why a boundary campaign stopped."""

    COMPLETED = "completed"
    STOPPED_UNQUALIFIED = "stopped-unqualified"


def _nonnegative(value: object, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProcessSensorBoundaryOutcomeValidationError(
            f"{field} must be a non-negative integer"
        )


@dataclass(frozen=True)
class ProcessSensorCalibrationBoundaryOutcome:
    """Digest-bound accounting for one boundary campaign."""

    campaign_id: str
    boundary_selection_sha256: str
    campaign_plan_sha256: str
    completed_at_utc: datetime
    termination: CalibrationBoundaryTermination
    planned_runs: int
    attempted_runs: int
    clean_runs: int
    detected_incomplete_runs: int
    unqualified_runs: int
    stopping_run_id: str | None
    runs: tuple[CalibrationCampaignRunIndexEntry, ...]
    schema_version: str = PROCESS_SENSOR_BOUNDARY_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        if (
            not isinstance(self.campaign_id, str)
            or not self.campaign_id
            or "/" in self.campaign_id
            or "\x00" in self.campaign_id
        ):
            raise ProcessSensorBoundaryOutcomeValidationError(
                "campaign_id must be a simple non-empty name"
            )
        if self.schema_version != PROCESS_SENSOR_BOUNDARY_OUTCOME_SCHEMA_V01:
            raise ProcessSensorBoundaryOutcomeValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        for field in ("boundary_selection_sha256", "campaign_plan_sha256"):
            if not isinstance(getattr(self, field), str) or not _SHA256_RE.fullmatch(
                getattr(self, field)
            ):
                raise ProcessSensorBoundaryOutcomeValidationError(
                    f"{field} must be a lowercase SHA-256 digest"
                )
        if (
            not isinstance(self.completed_at_utc, datetime)
            or self.completed_at_utc.tzinfo is None
            or self.completed_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.completed_at_utc)
        ):
            raise ProcessSensorBoundaryOutcomeValidationError(
                "completed_at_utc must be timezone-aware UTC"
            )
        if not isinstance(self.termination, CalibrationBoundaryTermination):
            raise ProcessSensorBoundaryOutcomeValidationError(
                "termination must be a CalibrationBoundaryTermination"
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
            raise ProcessSensorBoundaryOutcomeValidationError(
                "planned_runs and attempted_runs must be positive"
            )
        if self.attempted_runs > self.planned_runs:
            raise ProcessSensorBoundaryOutcomeValidationError(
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
            raise ProcessSensorBoundaryOutcomeValidationError(
                "runs must index every attempted run"
            )
        if tuple(item.ordinal for item in self.runs) != tuple(
            range(1, self.attempted_runs + 1)
        ):
            raise ProcessSensorBoundaryOutcomeValidationError(
                "run index ordinals must be contiguous from one"
            )
        dispositions = tuple(item.trace_disposition for item in self.runs)
        counts = (
            dispositions.count(CalibrationTraceDisposition.CLEAN),
            dispositions.count(CalibrationTraceDisposition.DETECTED_INCOMPLETE),
            dispositions.count(CalibrationTraceDisposition.UNQUALIFIED),
        )
        if counts != (
            self.clean_runs,
            self.detected_incomplete_runs,
            self.unqualified_runs,
        ):
            raise ProcessSensorBoundaryOutcomeValidationError(
                "boundary disposition counts do not match indexed runs"
            )
        if self.termination is CalibrationBoundaryTermination.COMPLETED:
            if (
                self.attempted_runs != self.planned_runs
                or self.unqualified_runs != 0
                or self.stopping_run_id is not None
            ):
                raise ProcessSensorBoundaryOutcomeValidationError(
                    "completed boundary must attempt all runs without unqualified evidence"
                )
        elif (
            self.unqualified_runs != 1
            or self.runs[-1].trace_disposition
            is not CalibrationTraceDisposition.UNQUALIFIED
            or any(
                item is CalibrationTraceDisposition.UNQUALIFIED
                for item in dispositions[:-1]
            )
            or self.stopping_run_id != self.runs[-1].run_id
        ):
            raise ProcessSensorBoundaryOutcomeValidationError(
                "stopped boundary must end at its first unqualified run"
            )
