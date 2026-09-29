"""Canonical health records for AMBIT-managed active sensors."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .canonical_records import CanonicalRecordEnvelope, RecordType
from .run_artifacts import VersionedReference


SENSOR_HEALTH_SCHEMA_V01 = "ambit.sensor-health/v0.1"


class SensorHealthRecordValidationError(ValueError):
    """Raised when a sensor-health value violates its invariants."""


class SensorHealthStatus(str, enum.Enum):
    STARTED = "started"
    STOPPED = "stopped"
    FAILED = "failed"
    LOSS_REPORTED = "loss-reported"


class LossReportingState(str, enum.Enum):
    REPORTED = "reported"
    UNSUPPORTED = "unsupported"
    UNAVAILABLE = "unavailable"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise SensorHealthRecordValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_optional_counter(field_name: str, value: int | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SensorHealthRecordValidationError(
            f"{field_name} must be a non-negative integer or null"
        )


@dataclass(frozen=True)
class SensorInstanceReference:
    """One execution of a named and versioned active sensor."""

    sensor: VersionedReference
    instance_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.sensor, VersionedReference):
            raise SensorHealthRecordValidationError(
                "sensor must be a VersionedReference"
            )
        _require_text("instance_id", self.instance_id)


@dataclass(frozen=True)
class SensorLossReport:
    """Cumulative record counters or an explicit reason they are absent."""

    reporting_state: LossReportingState
    cumulative_records_lost: int | None
    cumulative_records_emitted: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.reporting_state, LossReportingState):
            raise SensorHealthRecordValidationError(
                "reporting_state must be a supported LossReportingState"
            )
        _require_optional_counter(
            "cumulative_records_lost", self.cumulative_records_lost
        )
        _require_optional_counter(
            "cumulative_records_emitted", self.cumulative_records_emitted
        )
        if self.reporting_state is LossReportingState.REPORTED:
            if self.cumulative_records_lost is None:
                raise SensorHealthRecordValidationError(
                    "reported loss requires cumulative_records_lost"
                )
        elif (
            self.cumulative_records_lost is not None
            or self.cumulative_records_emitted is not None
        ):
            raise SensorHealthRecordValidationError(
                "unsupported or unavailable loss reporting forbids counters"
            )


@dataclass(frozen=True)
class SensorHealthRecord:
    """One native lifecycle or cumulative-loss fact for a sensor instance."""

    envelope: CanonicalRecordEnvelope
    sensor_instance: SensorInstanceReference
    status: SensorHealthStatus
    loss_report: SensorLossReport | None
    error_code: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.envelope, CanonicalRecordEnvelope):
            raise SensorHealthRecordValidationError(
                "envelope must be a CanonicalRecordEnvelope"
            )
        if self.envelope.record_type is not RecordType.SENSOR_HEALTH:
            raise SensorHealthRecordValidationError(
                "envelope record_type must be sensor-health"
            )
        if self.envelope.schema_version != SENSOR_HEALTH_SCHEMA_V01:
            raise SensorHealthRecordValidationError(
                f"envelope schema_version must be {SENSOR_HEALTH_SCHEMA_V01}"
            )
        if not isinstance(self.sensor_instance, SensorInstanceReference):
            raise SensorHealthRecordValidationError(
                "sensor_instance must be a SensorInstanceReference"
            )
        if not isinstance(self.status, SensorHealthStatus):
            raise SensorHealthRecordValidationError(
                "status must be a supported SensorHealthStatus"
            )
        if self.loss_report is not None and not isinstance(
            self.loss_report, SensorLossReport
        ):
            raise SensorHealthRecordValidationError(
                "loss_report must be a SensorLossReport or null"
            )
        if self.error_code is not None:
            _require_text("error_code", self.error_code)

        if self.status is SensorHealthStatus.STARTED:
            self._validate_started()
        elif self.status is SensorHealthStatus.STOPPED:
            self._validate_stopped()
        elif self.status is SensorHealthStatus.FAILED:
            self._validate_failed()
        else:
            self._validate_loss_reported()

    def _validate_started(self) -> None:
        if self.loss_report is not None:
            raise SensorHealthRecordValidationError(
                "started sensor forbids loss_report"
            )
        if self.error_code is not None:
            raise SensorHealthRecordValidationError(
                "started sensor forbids error_code"
            )

    def _validate_stopped(self) -> None:
        if self.loss_report is None:
            raise SensorHealthRecordValidationError(
                "stopped sensor requires loss_report"
            )
        if self.loss_report.reporting_state is LossReportingState.UNAVAILABLE:
            raise SensorHealthRecordValidationError(
                "stopped sensor cannot mark loss reporting unavailable"
            )
        if self.error_code is not None:
            raise SensorHealthRecordValidationError(
                "stopped sensor forbids error_code"
            )

    def _validate_failed(self) -> None:
        if self.error_code is None:
            raise SensorHealthRecordValidationError(
                "failed sensor requires error_code"
            )
        if self.loss_report is None:
            raise SensorHealthRecordValidationError(
                "failed sensor requires explicit loss_report state"
            )

    def _validate_loss_reported(self) -> None:
        if (
            self.loss_report is None
            or self.loss_report.reporting_state is not LossReportingState.REPORTED
        ):
            raise SensorHealthRecordValidationError(
                "loss-reported status requires a reported loss counter"
            )
        if not self.loss_report.cumulative_records_lost:
            raise SensorHealthRecordValidationError(
                "loss-reported status requires a positive loss count"
            )
        if self.error_code is not None:
            raise SensorHealthRecordValidationError(
                "loss-reported status forbids error_code"
            )
