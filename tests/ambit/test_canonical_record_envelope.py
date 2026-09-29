from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import (
    CanonicalRecordEnvelope,
    CanonicalRecordValidationError,
    RecordType,
)


RECORD_A = "record-sha256:" + "a" * 64
RECORD_B = "record-sha256:" + "b" * 64


def raw(artifact: str, locator: str) -> RawEvidenceReference:
    return RawEvidenceReference(artifact_id=artifact, record_locator=locator)


def envelope(**changes: object) -> CanonicalRecordEnvelope:
    values = {
        "schema_version": "ambit.operation/v0.1",
        "record_type": RecordType.OPERATION,
        "record_id": RECORD_A,
        "run_id": "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92",
        "producer_id": "filesystem-normalizer",
        "producer_version": "0.1",
        "raw_evidence_references": (
            raw("z-sensor", "line:2"),
            raw("a-sensor", "line:1"),
        ),
        "observed_wall_time_utc": datetime(
            2026, 9, 29, 10, 0, tzinfo=timezone.utc
        ),
        "observed_monotonic_time_ns": 100,
        "source_host": "compute-01",
        "source_sequence": 7,
        "clock_uncertainty_ns": 1_000,
        "cause_record_ids": (RECORD_B,),
    }
    values.update(changes)
    return CanonicalRecordEnvelope(**values)


def test_valid_envelope_normalizes_set_like_fields() -> None:
    value = envelope()

    assert value.raw_evidence_references == (
        raw("a-sensor", "line:1"),
        raw("z-sensor", "line:2"),
    )
    assert value.cause_record_ids == (RECORD_B,)


@pytest.mark.parametrize("record_type", list(RecordType))
def test_envelope_supports_each_agreed_record_type(record_type: RecordType) -> None:
    assert envelope(record_type=record_type).record_type is record_type


def test_all_observation_time_fields_may_be_unknown() -> None:
    value = envelope(
        observed_wall_time_utc=None,
        observed_monotonic_time_ns=None,
        source_host=None,
        source_sequence=None,
        clock_uncertainty_ns=None,
    )

    assert value.observed_wall_time_utc is None
    assert value.observed_monotonic_time_ns is None
    assert value.source_sequence is None


def test_non_utc_observed_time_is_rejected() -> None:
    non_utc = timezone(timedelta(hours=2))
    with pytest.raises(CanonicalRecordValidationError, match="UTC"):
        envelope(
            observed_wall_time_utc=datetime(
                2026, 9, 29, 12, 0, tzinfo=non_utc
            )
        )


@pytest.mark.parametrize(
    "field",
    ["observed_monotonic_time_ns", "source_sequence", "clock_uncertainty_ns"],
)
def test_negative_ordering_value_is_rejected(field: str) -> None:
    with pytest.raises(CanonicalRecordValidationError, match=field):
        envelope(**{field: -1})


@pytest.mark.parametrize(
    "field",
    ["observed_monotonic_time_ns", "source_sequence", "clock_uncertainty_ns"],
)
def test_boolean_is_not_accepted_as_integer_ordering_value(field: str) -> None:
    with pytest.raises(CanonicalRecordValidationError, match=field):
        envelope(**{field: True})


def test_duplicate_raw_evidence_is_rejected() -> None:
    item = raw("sensor", "line:1")
    with pytest.raises(CanonicalRecordValidationError, match="duplicate raw"):
        envelope(raw_evidence_references=(item, item))


def test_canonical_record_requires_raw_evidence() -> None:
    with pytest.raises(CanonicalRecordValidationError, match="raw evidence"):
        envelope(raw_evidence_references=())


def test_duplicate_causes_are_rejected() -> None:
    with pytest.raises(CanonicalRecordValidationError, match="duplicate cause"):
        envelope(cause_record_ids=(RECORD_B, RECORD_B))


def test_record_cannot_cause_itself() -> None:
    with pytest.raises(CanonicalRecordValidationError, match="cause itself"):
        envelope(cause_record_ids=(RECORD_A,))


@pytest.mark.parametrize(
    "field",
    ["schema_version", "record_id", "run_id", "producer_id", "producer_version"],
)
def test_required_identity_and_producer_fields_reject_blanks(field: str) -> None:
    with pytest.raises(CanonicalRecordValidationError, match=field):
        envelope(**{field: " "})


def test_record_and_cause_ids_require_canonical_shape() -> None:
    with pytest.raises(CanonicalRecordValidationError, match="record_id"):
        envelope(record_id="record-17")
    with pytest.raises(CanonicalRecordValidationError, match="cause_record_id"):
        envelope(cause_record_ids=("record-18",))


def test_common_envelope_does_not_mix_in_interpretation() -> None:
    value = envelope()

    assert not hasattr(value, "classification")
    assert not hasattr(value, "contract_version")
    assert not hasattr(value, "workflow_state")
    assert not hasattr(value, "created_at_utc")
