"""Fail-closed experiment-readiness evidence and decision records."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


EXPERIMENT_READINESS_INPUT_SCHEMA_V01 = (
    "ambit.experiment-readiness-input/v0.1"
)
EXPERIMENT_READINESS_DECISION_SCHEMA_V01 = (
    "ambit.experiment-readiness-decision/v0.1"
)

_CANONICAL_ID = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_COMPATIBILITY_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")


class ExperimentReadinessValidationError(ValueError):
    """Raised when readiness evidence or a decision is ambiguous."""


class ExperimentReadinessGate(str, enum.Enum):
    G1_SEMANTICS = "g1-semantics"
    G2_IMPLEMENTATION = "g2-implementation"
    G3_PORTABLE_VERIFICATION = "g3-portable-verification"
    G4_LINUX_BUILD = "g4-linux-build"
    G5_PLATFORM_QUALIFICATION = "g5-platform-qualification"
    G6_LIFECYCLE = "g6-lifecycle"
    G7_EVIDENCE = "g7-evidence"
    G8_BUNDLE_INTEGRATION = "g8-bundle-integration"
    G9_INTERPRETATION = "g9-interpretation"
    G10_OPERATIONS = "g10-operations"


class ExperimentReadinessGateDisposition(str, enum.Enum):
    PASS = "pass"
    BLOCKED = "blocked"


class ExperimentReadinessDisposition(str, enum.Enum):
    EXPERIMENT_READY = "experiment-ready"
    BLOCKED = "blocked"


def _canonical_text(value: object, field: str) -> str:
    if (
        not isinstance(value, str)
        or not _CANONICAL_ID.fullmatch(value)
        or value != value.strip()
    ):
        raise ExperimentReadinessValidationError(
            f"{field} must be canonical identifier text"
        )
    return value


def _canonical_tuple(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise ExperimentReadinessValidationError(f"{field} must be a tuple")
    for item in value:
        _canonical_text(item, field)
    if len(value) != len(set(value)) or value != tuple(sorted(value)):
        raise ExperimentReadinessValidationError(
            f"{field} must be unique and sorted"
        )
    return value


@dataclass(frozen=True)
class ExperimentReadinessArtifact:
    """Digest identity of one immutable artifact cited by a readiness gate."""

    artifact_id: str
    schema_version: str
    sha256: str

    def __post_init__(self) -> None:
        _canonical_text(self.artifact_id, "artifact_id")
        if (
            not isinstance(self.schema_version, str)
            or not self.schema_version.startswith("ambit.")
            or "/v" not in self.schema_version
            or self.schema_version != self.schema_version.strip()
        ):
            raise ExperimentReadinessValidationError(
                "schema_version must identify a versioned AMBIT artifact"
            )
        if not isinstance(self.sha256, str) or not _SHA256.fullmatch(self.sha256):
            raise ExperimentReadinessValidationError(
                "sha256 must be a lowercase SHA-256 digest"
            )


@dataclass(frozen=True)
class ExperimentReadinessAssessment:
    """Evidence-backed disposition for exactly one production readiness gate."""

    gate: ExperimentReadinessGate
    disposition: ExperimentReadinessGateDisposition
    evidence_artifact_ids: tuple[str, ...]
    blocker_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.gate, ExperimentReadinessGate):
            raise ExperimentReadinessValidationError("readiness gate is invalid")
        if not isinstance(self.disposition, ExperimentReadinessGateDisposition):
            raise ExperimentReadinessValidationError(
                "readiness gate disposition is invalid"
            )
        evidence = _canonical_tuple(
            self.evidence_artifact_ids, "evidence_artifact_ids"
        )
        blockers = _canonical_tuple(self.blocker_codes, "blocker_codes")
        if self.disposition is ExperimentReadinessGateDisposition.PASS:
            if not evidence:
                raise ExperimentReadinessValidationError(
                    "a passing gate requires evidence"
                )
            if blockers:
                raise ExperimentReadinessValidationError(
                    "a passing gate forbids blocker codes"
                )
        elif not blockers:
            raise ExperimentReadinessValidationError(
                "a blocked gate requires at least one blocker code"
            )


@dataclass(frozen=True)
class ExperimentReadinessInput:
    """Complete G1-G10 evidence ledger for one compatibility epoch."""

    epoch_id: str
    compatibility_epoch: str
    artifacts: tuple[ExperimentReadinessArtifact, ...]
    assessments: tuple[ExperimentReadinessAssessment, ...]
    schema_version: str = EXPERIMENT_READINESS_INPUT_SCHEMA_V01

    def __post_init__(self) -> None:
        _canonical_text(self.epoch_id, "epoch_id")
        if not isinstance(self.compatibility_epoch, str) or not (
            _COMPATIBILITY_EPOCH.fullmatch(self.compatibility_epoch)
        ):
            raise ExperimentReadinessValidationError(
                "compatibility_epoch must be a compatibility SHA-256 identity"
            )
        if (
            not isinstance(self.artifacts, tuple)
            or not self.artifacts
            or not all(
                isinstance(item, ExperimentReadinessArtifact)
                for item in self.artifacts
            )
        ):
            raise ExperimentReadinessValidationError("artifacts are invalid")
        artifact_ids = tuple(item.artifact_id for item in self.artifacts)
        if len(artifact_ids) != len(set(artifact_ids)):
            raise ExperimentReadinessValidationError("artifact IDs must be unique")
        ordered_artifacts = tuple(
            sorted(self.artifacts, key=lambda item: item.artifact_id)
        )
        object.__setattr__(self, "artifacts", ordered_artifacts)
        artifact_ids = tuple(item.artifact_id for item in ordered_artifacts)
        if not isinstance(self.assessments, tuple) or not all(
            isinstance(item, ExperimentReadinessAssessment)
            for item in self.assessments
        ):
            raise ExperimentReadinessValidationError("assessments are invalid")
        observed_gates = tuple(item.gate for item in self.assessments)
        if observed_gates != tuple(ExperimentReadinessGate):
            raise ExperimentReadinessValidationError(
                "every readiness gate must occur exactly once in canonical order"
            )
        referenced = {
            artifact_id
            for item in self.assessments
            for artifact_id in item.evidence_artifact_ids
        }
        known = set(artifact_ids)
        unknown = referenced - known
        if unknown:
            raise ExperimentReadinessValidationError(
                "a readiness gate references an unknown artifact"
            )
        if known - referenced:
            raise ExperimentReadinessValidationError(
                "readiness input contains an unreferenced artifact"
            )
        if self.schema_version != EXPERIMENT_READINESS_INPUT_SCHEMA_V01:
            raise ExperimentReadinessValidationError(
                "unsupported experiment-readiness input schema"
            )


@dataclass(frozen=True)
class ExperimentReadinessDecision:
    """Deterministic readiness result; blocked gates are never hidden."""

    epoch_id: str
    compatibility_epoch: str
    disposition: ExperimentReadinessDisposition
    passed_gates: tuple[ExperimentReadinessGate, ...]
    blocked_gates: tuple[ExperimentReadinessGate, ...]
    blocker_codes: tuple[str, ...]
    schema_version: str = EXPERIMENT_READINESS_DECISION_SCHEMA_V01

    def __post_init__(self) -> None:
        _canonical_text(self.epoch_id, "epoch_id")
        if not isinstance(self.compatibility_epoch, str) or not (
            _COMPATIBILITY_EPOCH.fullmatch(self.compatibility_epoch)
        ):
            raise ExperimentReadinessValidationError(
                "compatibility_epoch must be a compatibility SHA-256 identity"
            )
        if not isinstance(self.disposition, ExperimentReadinessDisposition):
            raise ExperimentReadinessValidationError(
                "readiness disposition is invalid"
            )
        all_gates = tuple(ExperimentReadinessGate)
        if not isinstance(self.passed_gates, tuple) or not isinstance(
            self.blocked_gates, tuple
        ):
            raise ExperimentReadinessValidationError("gate sets must be tuples")
        if (
            any(not isinstance(item, ExperimentReadinessGate) for item in self.passed_gates)
            or any(
                not isinstance(item, ExperimentReadinessGate)
                for item in self.blocked_gates
            )
            or tuple(
                gate
                for gate in all_gates
                if gate in set(self.passed_gates) | set(self.blocked_gates)
            )
            != all_gates
            or set(self.passed_gates) & set(self.blocked_gates)
            or self.passed_gates
            != tuple(gate for gate in all_gates if gate in self.passed_gates)
            or self.blocked_gates
            != tuple(gate for gate in all_gates if gate in self.blocked_gates)
        ):
            raise ExperimentReadinessValidationError(
                "passed and blocked gates must partition all ten gates"
            )
        blockers = _canonical_tuple(self.blocker_codes, "blocker_codes")
        ready = not self.blocked_gates
        if ready != (
            self.disposition is ExperimentReadinessDisposition.EXPERIMENT_READY
        ):
            raise ExperimentReadinessValidationError(
                "readiness disposition disagrees with blocked gates"
            )
        if ready == bool(blockers):
            raise ExperimentReadinessValidationError(
                "blocker codes disagree with blocked gates"
            )
        if self.schema_version != EXPERIMENT_READINESS_DECISION_SCHEMA_V01:
            raise ExperimentReadinessValidationError(
                "unsupported experiment-readiness decision schema"
            )

