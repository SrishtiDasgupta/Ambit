"""Infrastructure-independent run artifact models for AMBIT schema v0.1.

These models define the in-memory boundary agreed in D-017. They deliberately do
not select JSON, JSONL, Parquet, a database, or a directory layout. Persistence is a
separate adapter decision.

The models are immutable and contain no Slurm, Apptainer, sensor, or legacy-analysis
imports. Identifiers are opaque non-empty strings: their final encoding remains an
explicit design decision.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath


RUN_PLAN_SCHEMA_V01 = "ambit.run-plan/v0.1"
EVIDENCE_MANIFEST_SCHEMA_V01 = "ambit.evidence-manifest/v0.1"
RUN_OUTCOME_SCHEMA_V01 = "ambit.run-outcome/v0.1"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class RunArtifactValidationError(ValueError):
    """Raised when a run artifact violates its schema-level invariants."""


class ControllerKind(str, enum.Enum):
    """How the controller's next operation is selected."""

    DETERMINISTIC = "deterministic"
    AGENT = "agent"


class CollectionStatus(str, enum.Enum):
    """Collection result for one expected raw-evidence artifact."""

    COLLECTED = "collected"
    PARTIAL = "partial"
    MISSING = "missing"
    ERROR = "error"


class EvidenceSourceRole(str, enum.Enum):
    """Stable role of the system that produced an evidence artifact."""

    SCHEDULER = "scheduler"
    CONTAINER_RUNTIME = "container-runtime"
    ACTIVE_SENSOR = "active-sensor"
    CONTROLLER_JOURNAL = "controller-journal"
    VALIDATOR = "validator"
    EXPERIMENT_HARNESS = "experiment-harness"


class ControllerTermination(str, enum.Enum):
    """How the controller process ended, independent of task correctness."""

    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    HARNESS_ERROR = "harness-error"


class TaskResult(str, enum.Enum):
    """Result-validator outcome, independent of trace quality."""

    PASS = "pass"
    FAIL = "fail"
    NOT_RUN = "not-run"


class TraceQuality(str, enum.Enum):
    """Whether the trace supports the intended analysis."""

    PASS = "pass"
    QUALIFIED = "qualified"
    FAIL = "fail"
    NOT_ASSESSED = "not-assessed"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise RunArtifactValidationError(f"{field_name} must be a non-empty string")


def _require_sha256(field_name: str, value: str) -> None:
    if not _SHA256_RE.fullmatch(value):
        raise RunArtifactValidationError(
            f"{field_name} must be a lowercase 64-character SHA-256 digest"
        )


def _require_utc(field_name: str, value: datetime) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise RunArtifactValidationError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timezone.utc.utcoffset(value):
        raise RunArtifactValidationError(f"{field_name} must use UTC")


def _require_relative_path(field_name: str, value: str) -> None:
    _require_text(field_name, value)
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or value != path.as_posix():
        raise RunArtifactValidationError(
            f"{field_name} must be a normalized run-relative POSIX path"
        )


def _require_unique(field_name: str, values: tuple[str, ...]) -> None:
    if len(values) != len(set(values)):
        raise RunArtifactValidationError(f"{field_name} entries must be unique")


@dataclass(frozen=True)
class VersionedReference:
    """Reference to a named, versioned task, contract, profile, or producer."""

    identifier: str
    version: str

    def __post_init__(self) -> None:
        _require_text("identifier", self.identifier)
        _require_text("version", self.version)


@dataclass(frozen=True)
class FrozenInput:
    """One immutable input named by the run plan."""

    logical_name: str
    relative_path: str
    sha256: str

    def __post_init__(self) -> None:
        _require_text("logical_name", self.logical_name)
        _require_relative_path("relative_path", self.relative_path)
        _require_sha256("sha256", self.sha256)


@dataclass(frozen=True)
class RunPlan:
    """Configuration frozen before workflow execution begins."""

    run_id: str
    run_label: str
    created_at_utc: datetime
    task: VersionedReference
    contract: VersionedReference
    result_validator: VersionedReference
    controller_kind: ControllerKind
    decision_policy: VersionedReference
    runtime_profile: VersionedReference
    inputs: tuple[FrozenInput, ...]
    component_versions: tuple[VersionedReference, ...]
    experimental_repeat: int
    injected_fault: str | None = None
    replacement_for_run_id: str | None = None
    schema_version: str = RUN_PLAN_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("run_id", self.run_id)
        _require_text("run_label", self.run_label)
        _require_utc("created_at_utc", self.created_at_utc)
        if self.schema_version != RUN_PLAN_SCHEMA_V01:
            raise RunArtifactValidationError(
                f"unsupported run-plan schema_version: {self.schema_version!r}"
            )
        if self.experimental_repeat < 1:
            raise RunArtifactValidationError("experimental_repeat must be >= 1")
        if self.injected_fault is not None:
            _require_text("injected_fault", self.injected_fault)
        if self.replacement_for_run_id is not None:
            _require_text("replacement_for_run_id", self.replacement_for_run_id)
            if self.replacement_for_run_id == self.run_id:
                raise RunArtifactValidationError(
                    "replacement_for_run_id must differ from run_id"
                )
        _require_unique(
            "input logical_name", tuple(item.logical_name for item in self.inputs)
        )
        _require_unique(
            "input relative_path", tuple(item.relative_path for item in self.inputs)
        )
        _require_unique(
            "component identifier",
            tuple(item.identifier for item in self.component_versions),
        )
        object.__setattr__(
            self, "inputs", tuple(sorted(self.inputs, key=lambda item: item.logical_name))
        )
        object.__setattr__(
            self,
            "component_versions",
            tuple(
                sorted(
                    self.component_versions,
                    key=lambda item: (item.identifier, item.version),
                )
            ),
        )


@dataclass(frozen=True)
class EvidenceArtifact:
    """One raw artifact indexed by a sealed evidence manifest."""

    artifact_id: str
    source: EvidenceSourceRole
    relative_path: str
    collection_status: CollectionStatus
    size_bytes: int | None = None
    sha256: str | None = None
    error_code: str | None = None

    def __post_init__(self) -> None:
        _require_text("artifact_id", self.artifact_id)
        if not isinstance(self.source, EvidenceSourceRole):
            raise RunArtifactValidationError(
                "source must be a supported EvidenceSourceRole"
            )
        _require_relative_path("relative_path", self.relative_path)
        if self.size_bytes is not None and self.size_bytes < 0:
            raise RunArtifactValidationError("size_bytes must be >= 0")
        if self.sha256 is not None:
            _require_sha256("sha256", self.sha256)
        if self.error_code is not None:
            _require_text("error_code", self.error_code)

        if self.collection_status is CollectionStatus.COLLECTED:
            if self.size_bytes is None or self.sha256 is None:
                raise RunArtifactValidationError(
                    "collected evidence requires size_bytes and sha256"
                )
            if self.error_code is not None:
                raise RunArtifactValidationError(
                    "collected evidence cannot carry error_code"
                )
        elif self.collection_status is CollectionStatus.ERROR:
            if self.error_code is None:
                raise RunArtifactValidationError(
                    "error evidence requires error_code"
                )


@dataclass(frozen=True)
class EvidenceManifest:
    """Immutable index created when raw evidence collection is sealed."""

    run_id: str
    sealed_at_utc: datetime
    artifacts: tuple[EvidenceArtifact, ...]
    collector_versions: tuple[VersionedReference, ...]
    schema_version: str = EVIDENCE_MANIFEST_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("run_id", self.run_id)
        _require_utc("sealed_at_utc", self.sealed_at_utc)
        if self.schema_version != EVIDENCE_MANIFEST_SCHEMA_V01:
            raise RunArtifactValidationError(
                "unsupported evidence-manifest schema_version: "
                f"{self.schema_version!r}"
            )
        _require_unique(
            "artifact_id", tuple(item.artifact_id for item in self.artifacts)
        )
        _require_unique(
            "artifact relative_path",
            tuple(item.relative_path for item in self.artifacts),
        )
        _require_unique(
            "collector identifier",
            tuple(item.identifier for item in self.collector_versions),
        )
        object.__setattr__(
            self,
            "artifacts",
            tuple(sorted(self.artifacts, key=lambda item: item.artifact_id)),
        )
        object.__setattr__(
            self,
            "collector_versions",
            tuple(
                sorted(
                    self.collector_versions,
                    key=lambda item: (item.identifier, item.version),
                )
            ),
        )


@dataclass(frozen=True)
class RunOutcome:
    """Post-run outcome kept separate from plan and raw evidence."""

    run_id: str
    created_at_utc: datetime
    controller_termination: ControllerTermination
    task_result: TaskResult
    trace_quality: TraceQuality
    evidence_manifest_sha256: str
    result_validation_report: EvidenceArtifact | None
    producer_versions: tuple[VersionedReference, ...]
    schema_version: str = RUN_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("run_id", self.run_id)
        _require_utc("created_at_utc", self.created_at_utc)
        if self.schema_version != RUN_OUTCOME_SCHEMA_V01:
            raise RunArtifactValidationError(
                f"unsupported run-outcome schema_version: {self.schema_version!r}"
            )
        _require_sha256("evidence_manifest_sha256", self.evidence_manifest_sha256)
        if (
            self.task_result is not TaskResult.NOT_RUN
            and self.result_validation_report is None
        ):
            raise RunArtifactValidationError(
                "evaluated task_result requires a result_validation_report"
            )
        _require_unique(
            "producer identifier",
            tuple(item.identifier for item in self.producer_versions),
        )
        object.__setattr__(
            self,
            "producer_versions",
            tuple(
                sorted(
                    self.producer_versions,
                    key=lambda item: (item.identifier, item.version),
                )
            ),
        )



def validate_run_artifact_set(
    plan: RunPlan,
    evidence: EvidenceManifest,
    outcome: RunOutcome,
) -> None:
    """Validate invariants spanning the three separately immutable artifacts."""

    run_ids = {plan.run_id, evidence.run_id, outcome.run_id}
    if len(run_ids) != 1:
        raise RunArtifactValidationError(
            "run plan, evidence manifest, and outcome must share one run_id"
        )
    if evidence.sealed_at_utc < plan.created_at_utc:
        raise RunArtifactValidationError(
            "evidence cannot be sealed before the run plan is created"
        )
    if outcome.created_at_utc < evidence.sealed_at_utc:
        raise RunArtifactValidationError(
            "run outcome cannot predate the sealed evidence manifest"
        )
