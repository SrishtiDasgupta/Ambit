"""Domain model for independent verification of one sealed evidence package."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath


EVIDENCE_VERIFICATION_REPORT_SCHEMA_V01 = (
    "ambit.evidence-verification-report/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")


class EvidenceVerificationValidationError(ValueError):
    """Raised when a verification report is internally inconsistent."""


class VerificationDisposition(str, enum.Enum):
    VERIFIED = "verified"
    REJECTED = "rejected"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise EvidenceVerificationValidationError(
            f"{field} must be non-empty canonical text"
        )


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise EvidenceVerificationValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


def _relative(value: object, field: str) -> None:
    _text(value, field)
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        raise EvidenceVerificationValidationError(
            f"{field} must be a normalized relative POSIX path"
        )


@dataclass(frozen=True)
class VerifiedFile:
    """Exact file identity observed by the independent verifier."""

    logical_id: str
    relative_path: str
    size_bytes: int
    sha256: str

    def __post_init__(self) -> None:
        _text(self.logical_id, "logical_id")
        _relative(self.relative_path, "relative_path")
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int):
            raise EvidenceVerificationValidationError("size_bytes must be an integer")
        if self.size_bytes < 0:
            raise EvidenceVerificationValidationError("size_bytes must be non-negative")
        _digest(self.sha256, "sha256")


@dataclass(frozen=True)
class EvidenceVerificationReport:
    """Portable terminal report from verification independent of collection."""

    verification_id: str
    run_id: str
    verified_at_utc: datetime
    disposition: VerificationDisposition
    failure_codes: tuple[str, ...]
    compatibility_epoch_id: str
    control_artifacts: tuple[VerifiedFile, ...]
    verified_inputs: tuple[VerifiedFile, ...]
    verified_evidence: tuple[VerifiedFile, ...]
    schema_version: str = EVIDENCE_VERIFICATION_REPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.verification_id, "verification_id")
        _text(self.run_id, "run_id")
        if (
            not isinstance(self.verified_at_utc, datetime)
            or self.verified_at_utc.tzinfo is None
            or self.verified_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.verified_at_utc)
        ):
            raise EvidenceVerificationValidationError(
                "verified_at_utc must use UTC"
            )
        if not isinstance(self.disposition, VerificationDisposition):
            raise EvidenceVerificationValidationError("disposition is invalid")
        if (
            not isinstance(self.failure_codes, tuple)
            or any(
                not isinstance(item, str) or not item.strip()
                for item in self.failure_codes
            )
            or len(self.failure_codes) != len(set(self.failure_codes))
        ):
            raise EvidenceVerificationValidationError(
                "failure_codes must be unique non-empty strings"
            )
        if self.disposition is VerificationDisposition.VERIFIED and self.failure_codes:
            raise EvidenceVerificationValidationError(
                "verified report cannot contain failure codes"
            )
        if self.disposition is VerificationDisposition.REJECTED and not self.failure_codes:
            raise EvidenceVerificationValidationError(
                "rejected report requires at least one failure code"
            )
        if not isinstance(self.compatibility_epoch_id, str) or not _EPOCH.fullmatch(
            self.compatibility_epoch_id
        ):
            raise EvidenceVerificationValidationError(
                "compatibility_epoch_id is invalid"
            )
        for field, values in (
            ("control_artifacts", self.control_artifacts),
            ("verified_inputs", self.verified_inputs),
            ("verified_evidence", self.verified_evidence),
        ):
            if not isinstance(values, tuple) or not all(
                isinstance(item, VerifiedFile) for item in values
            ):
                raise EvidenceVerificationValidationError(f"{field} is invalid")
            identities = tuple(item.logical_id for item in values)
            if len(identities) != len(set(identities)):
                raise EvidenceVerificationValidationError(
                    f"{field} logical IDs must be unique"
                )
        if len(self.control_artifacts) != 4:
            raise EvidenceVerificationValidationError(
                "exactly four control artifacts are required"
            )
        if self.schema_version != EVIDENCE_VERIFICATION_REPORT_SCHEMA_V01:
            raise EvidenceVerificationValidationError(
                "unsupported evidence verification report schema"
            )
        object.__setattr__(self, "failure_codes", tuple(sorted(self.failure_codes)))
        for field in (
            "control_artifacts",
            "verified_inputs",
            "verified_evidence",
        ):
            object.__setattr__(
                self,
                field,
                tuple(sorted(getattr(self, field), key=lambda item: item.logical_id)),
            )

    @property
    def verified_input_count(self) -> int:
        return len(self.verified_inputs)

    @property
    def verified_evidence_count(self) -> int:
        return len(self.verified_evidence)
