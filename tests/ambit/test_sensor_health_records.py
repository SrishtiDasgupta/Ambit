from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_health_records import (
    LossReportingState,
    SensorHealthRecord,
    SensorHealthRecordValidationError,
    SensorHealthStatus,
    SensorInstanceReference,
    SensorLossReport,
)


RECORD_ID = "record-sha256:" + "a" * 64


def envelope(
    *,
    record_type: RecordType = RecordType.SENSOR_HEALTH,
    schema_version: str = "ambit.sensor-health/v0.1",
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        schema_version=schema_version,
        record_type=record_type,
        record_id=RECORD_ID,
        run_id="6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92",
        producer_id="sensor-health-normalizer",
        producer_version="0.1",
        raw_evidence_references=(
            RawEvidenceReference("filesystem-primary", "health:stop"),
        ),
    )


def sensor() -> SensorInstanceReference:
    return SensorInstanceReference(
        sensor=VersionedReference("filesystem-primary", "0.1"),
        instance_id="sensor-instance:compute-01:47",
    )


def reported_loss(
    *, lost: int = 0, emitted: int | None = 120
) -> SensorLossReport:
    return SensorLossReport(
        reporting_state=LossReportingState.REPORTED,
        cumulative_records_lost=lost,
        cumulative_records_emitted=emitted,
    )


def health_record(**changes: object) -> SensorHealthRecord:
    values = {
        "envelope": envelope(),
        "sensor_instance": sensor(),
        "status": SensorHealthStatus.STOPPED,
        "loss_report": reported_loss(),
        "error_code": None,
    }
    values.update(changes)
    return SensorHealthRecord(**values)


def test_clean_stop_can_explicitly_report_zero_loss() -> None:
    value = health_record()

    assert value.loss_report is not None
    assert value.loss_report.cumulative_records_lost == 0


def test_sensor_health_requires_sensor_health_envelope() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="record_type"):
        health_record(envelope=envelope(record_type=RecordType.OPERATION))


def test_sensor_health_requires_v01_schema() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="schema_version"):
        health_record(envelope=envelope(schema_version="ambit.operation/v0.1"))


def test_sensor_instance_identity_must_not_be_blank() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="instance_id"):
        SensorInstanceReference(
            sensor=VersionedReference("filesystem-primary", "0.1"),
            instance_id=" ",
        )


def test_sensor_reference_must_be_versioned() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="sensor"):
        SensorInstanceReference(
            sensor="filesystem-primary",  # type: ignore[arg-type]
            instance_id="sensor-instance:47",
        )


@pytest.mark.parametrize("status", list(SensorHealthStatus))
def test_every_health_status_is_representable_with_valid_fields(
    status: SensorHealthStatus,
) -> None:
    cases = {
        SensorHealthStatus.STARTED: {"loss_report": None, "error_code": None},
        SensorHealthStatus.STOPPED: {
            "loss_report": reported_loss(),
            "error_code": None,
        },
        SensorHealthStatus.FAILED: {
            "loss_report": SensorLossReport(
                LossReportingState.UNAVAILABLE, None, None
            ),
            "error_code": "collector-exited-17",
        },
        SensorHealthStatus.LOSS_REPORTED: {
            "loss_report": reported_loss(lost=3),
            "error_code": None,
        },
    }

    assert health_record(status=status, **cases[status]).status is status


@pytest.mark.parametrize("field", ["cumulative_records_lost", "cumulative_records_emitted"])
@pytest.mark.parametrize("invalid", [-1, True])
def test_loss_counters_require_nonnegative_integers(
    field: str, invalid: object
) -> None:
    values = {
        "reporting_state": LossReportingState.REPORTED,
        "cumulative_records_lost": 0,
        "cumulative_records_emitted": 120,
    }
    values[field] = invalid
    with pytest.raises(SensorHealthRecordValidationError, match=field):
        SensorLossReport(**values)


def test_reported_loss_requires_explicit_lost_count() -> None:
    with pytest.raises(
        SensorHealthRecordValidationError, match="cumulative_records_lost"
    ):
        SensorLossReport(LossReportingState.REPORTED, None, None)


@pytest.mark.parametrize(
    "reporting_state",
    [LossReportingState.UNSUPPORTED, LossReportingState.UNAVAILABLE],
)
def test_nonreported_loss_forbids_numeric_counters(
    reporting_state: LossReportingState,
) -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="forbids counters"):
        SensorLossReport(reporting_state, 0, None)


def test_started_sensor_makes_no_loss_claim() -> None:
    value = health_record(status=SensorHealthStatus.STARTED, loss_report=None)
    assert value.loss_report is None

    with pytest.raises(SensorHealthRecordValidationError, match="loss_report"):
        health_record(status=SensorHealthStatus.STARTED)


def test_started_sensor_forbids_error_code() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="error_code"):
        health_record(
            status=SensorHealthStatus.STARTED,
            loss_report=None,
            error_code="unexpected",
        )


def test_stopped_sensor_must_report_loss_capability() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="loss_report"):
        health_record(status=SensorHealthStatus.STOPPED, loss_report=None)


def test_stopped_sensor_may_explicitly_not_support_loss_reporting() -> None:
    value = health_record(
        loss_report=SensorLossReport(
            LossReportingState.UNSUPPORTED, None, None
        )
    )

    assert value.loss_report.reporting_state is LossReportingState.UNSUPPORTED


def test_stopped_sensor_cannot_use_unavailable_loss_state() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="unavailable"):
        health_record(
            loss_report=SensorLossReport(
                LossReportingState.UNAVAILABLE, None, None
            )
        )


def test_stopped_sensor_forbids_error_code() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="error_code"):
        health_record(error_code="unexpected")


def test_failed_sensor_requires_native_error_code() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="error_code"):
        health_record(
            status=SensorHealthStatus.FAILED,
            loss_report=SensorLossReport(
                LossReportingState.UNAVAILABLE, None, None
            ),
            error_code=None,
        )


def test_failed_sensor_requires_explicit_loss_reporting_state() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="loss_report"):
        health_record(
            status=SensorHealthStatus.FAILED,
            loss_report=None,
            error_code="collector-exited-17",
        )


def test_blank_error_code_is_rejected() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="error_code"):
        health_record(
            status=SensorHealthStatus.FAILED,
            loss_report=SensorLossReport(
                LossReportingState.UNAVAILABLE, None, None
            ),
            error_code=" ",
        )


def test_loss_reported_requires_positive_loss_count() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="positive"):
        health_record(
            status=SensorHealthStatus.LOSS_REPORTED,
            loss_report=reported_loss(lost=0),
        )


@pytest.mark.parametrize(
    "loss_report",
    [
        None,
        SensorLossReport(LossReportingState.UNSUPPORTED, None, None),
        SensorLossReport(LossReportingState.UNAVAILABLE, None, None),
    ],
)
def test_loss_reported_requires_reported_counter(
    loss_report: SensorLossReport | None,
) -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="reported"):
        health_record(
            status=SensorHealthStatus.LOSS_REPORTED,
            loss_report=loss_report,
        )


def test_loss_reported_forbids_error_code() -> None:
    with pytest.raises(SensorHealthRecordValidationError, match="error_code"):
        health_record(
            status=SensorHealthStatus.LOSS_REPORTED,
            loss_report=reported_loss(lost=2),
            error_code="unexpected",
        )


def test_sensor_health_record_is_immutable() -> None:
    value = health_record()
    with pytest.raises(FrozenInstanceError):
        value.status = SensorHealthStatus.FAILED  # type: ignore[misc]


def test_sensor_health_does_not_contain_trace_quality_judgment() -> None:
    value = health_record()

    assert not hasattr(value, "trace_quality")
    assert not hasattr(value, "acceptable_loss")
    assert not hasattr(value, "usable")
    assert not hasattr(value, "classification")
