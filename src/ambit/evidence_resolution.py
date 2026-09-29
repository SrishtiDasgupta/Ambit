"""Resolve canonical-record provenance against sealed run artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .identifiers import RawEvidenceReference
from .schemas.canonical_records import CanonicalRecordEnvelope
from .schemas.run_artifacts import (
    CollectionStatus,
    EvidenceManifest,
    EvidenceSourceRole,
    RunPlan,
    VersionedReference,
)


class EvidenceResolutionError(ValueError):
    """Raised when canonical-record provenance cannot be resolved exactly."""


class CanonicalRecordLike(Protocol):
    envelope: CanonicalRecordEnvelope


@dataclass(frozen=True, order=True)
class ResolvedEvidenceReference:
    """One exact raw reference joined to its sealed artifact metadata."""

    raw_reference: RawEvidenceReference
    source_role: EvidenceSourceRole
    artifact_relative_path: str
    artifact_sha256: str


@dataclass(frozen=True)
class ResolvedRecordEvidence:
    """Validated provenance for one canonical record, without interpretation."""

    record_id: str
    normalizer: VersionedReference
    references: tuple[ResolvedEvidenceReference, ...]


def resolve_record_evidence(
    record: CanonicalRecordLike,
    plan: RunPlan,
    manifest: EvidenceManifest,
) -> ResolvedRecordEvidence:
    """Join a record's raw references to one run's sealed evidence manifest."""

    envelope = record.envelope
    if not (
        envelope.run_id == plan.run_id == manifest.run_id
    ):
        raise EvidenceResolutionError(
            "record, run plan, and evidence manifest run_id values must match"
        )

    normalizer = VersionedReference(
        envelope.producer_id,
        envelope.producer_version,
    )
    if normalizer not in plan.component_versions:
        raise EvidenceResolutionError(
            f"normalizer is not registered in the run plan: "
            f"{normalizer.identifier}@{normalizer.version}"
        )

    artifacts = {item.artifact_id: item for item in manifest.artifacts}
    resolved = []
    for raw_reference in envelope.raw_evidence_references:
        artifact = artifacts.get(raw_reference.artifact_id)
        if artifact is None:
            raise EvidenceResolutionError(
                "raw evidence artifact is not in sealed manifest: "
                f"{raw_reference.artifact_id}"
            )
        if artifact.collection_status is not CollectionStatus.COLLECTED:
            raise EvidenceResolutionError(
                "raw evidence artifact was not collected: "
                f"{raw_reference.artifact_id} "
                f"({artifact.collection_status.value})"
            )
        if artifact.sha256 is None:
            raise EvidenceResolutionError(
                "collected raw evidence artifact has no digest: "
                f"{raw_reference.artifact_id}"
            )
        resolved.append(
            ResolvedEvidenceReference(
                raw_reference=raw_reference,
                source_role=artifact.source,
                artifact_relative_path=artifact.relative_path,
                artifact_sha256=artifact.sha256,
            )
        )

    return ResolvedRecordEvidence(
        record_id=envelope.record_id,
        normalizer=normalizer,
        references=tuple(sorted(resolved)),
    )
