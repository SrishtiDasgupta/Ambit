"""Common envelope shared by AMBIT canonical record types."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from src.ambit.identifiers import RawEvidenceReference


_RECORD_ID_RE = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class CanonicalRecordValidationError(ValueError):
    """Raised when a canonical-record envelope violates its invariants."""


class RecordType(str, enum.Enum):
    OPERATION = "operation"
    STATE_CHANGE = "state-change"
    BINDING = "binding"
    RUNTIME_RELATIONSHIP = "runtime-relationship"
    SENSOR_HEALTH = "sensor-health"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise CanonicalRecordValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_record_id(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not _RECORD_ID_RE.fullmatch(value):
        raise CanonicalRecordValidationError(
            f"{field_name} must be a canonical record-sha256 identity"
        )


def _require_optional_nonnegative_int(field_name: str, value: int | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise CanonicalRecordValidationError(
            f"{field_name} must be a non-negative integer or null"
        )


@dataclass(frozen=True)
class CanonicalRecordEnvelope:
    """Observation provenance common to every canonical record.

    Interpretation fields are deliberately absent. Type-specific record models own
    their payloads and classification remains a separate derived artifact.
    """

    schema_version: str
    record_type: RecordType
    record_id: str
    run_id: str
    producer_id: str
    producer_version: str
    raw_evidence_references: tuple[RawEvidenceReference, ...]
    observed_wall_time_utc: datetime | None = None
    observed_monotonic_time_ns: int | None = None
    source_host: str | None = None
    source_sequence: int | None = None
    clock_uncertainty_ns: int | None = None
    cause_record_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_text("schema_version", self.schema_version)
        if not isinstance(self.record_type, RecordType):
            raise CanonicalRecordValidationError(
                "record_type must be a supported RecordType"
            )
        _require_record_id("record_id", self.record_id)
        _require_text("run_id", self.run_id)
        _require_text("producer_id", self.producer_id)
        _require_text("producer_version", self.producer_version)

        if not self.raw_evidence_references:
            raise CanonicalRecordValidationError(
                "canonical record requires raw evidence"
            )
        if not all(
            isinstance(item, RawEvidenceReference)
            for item in self.raw_evidence_references
        ):
            raise CanonicalRecordValidationError(
                "raw evidence entries must be RawEvidenceReference values"
            )
        if len(self.raw_evidence_references) != len(
            set(self.raw_evidence_references)
        ):
            raise CanonicalRecordValidationError("duplicate raw evidence reference")

        if self.observed_wall_time_utc is not None:
            observed = self.observed_wall_time_utc
            if not isinstance(observed, datetime) or observed.tzinfo is None:
                raise CanonicalRecordValidationError(
                    "observed_wall_time_utc must be timezone-aware UTC or null"
                )
            if observed.utcoffset() != timezone.utc.utcoffset(observed):
                raise CanonicalRecordValidationError(
                    "observed_wall_time_utc must use UTC"
                )

        _require_optional_nonnegative_int(
            "observed_monotonic_time_ns", self.observed_monotonic_time_ns
        )
        _require_optional_nonnegative_int("source_sequence", self.source_sequence)
        _require_optional_nonnegative_int(
            "clock_uncertainty_ns", self.clock_uncertainty_ns
        )
        if self.source_host is not None:
            _require_text("source_host", self.source_host)

        for cause_record_id in self.cause_record_ids:
            _require_record_id("cause_record_id", cause_record_id)
        if len(self.cause_record_ids) != len(set(self.cause_record_ids)):
            raise CanonicalRecordValidationError("duplicate cause record ID")
        if self.record_id in self.cause_record_ids:
            raise CanonicalRecordValidationError("record cannot cause itself")

        object.__setattr__(
            self,
            "raw_evidence_references",
            tuple(sorted(self.raw_evidence_references)),
        )
        object.__setattr__(
            self, "cause_record_ids", tuple(sorted(self.cause_record_ids))
        )
