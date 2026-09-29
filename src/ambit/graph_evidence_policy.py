"""Versioned evidence policy for runtime relationships in the first pilot."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .evidence_resolution import ResolvedRecordEvidence
from .schemas.run_artifacts import EvidenceSourceRole, VersionedReference
from .schemas.runtime_relationship_records import (
    RuntimeRelationship,
    RuntimeRelationshipRecord,
)


PILOT_GRAPH_EVIDENCE_POLICY_V01 = VersionedReference(
    "pilot-graph-evidence",
    "0.1",
)
_SLURM_NORMALIZER = VersionedReference(
    "slurm-relationship-normalizer",
    "0.1",
)
_RUNTIME_NORMALIZER = VersionedReference(
    "runtime-relationship-normalizer",
    "0.1",
)


class GraphEvidencePolicyError(ValueError):
    """Raised when policy inputs do not belong to one valid assessment."""


class GraphEvidenceDecision(str, enum.Enum):
    CONFIRMED = "confirmed"
    UNCERTAIN = "uncertain"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True)
class GraphEvidenceAssessment:
    """Policy conclusion for one provenance-resolved relationship record."""

    record_id: str
    policy: VersionedReference
    decision: GraphEvidenceDecision
    reason: str


def assess_runtime_relationship(
    record: RuntimeRelationshipRecord,
    resolved_evidence: ResolvedRecordEvidence,
    *,
    policy: VersionedReference,
) -> GraphEvidenceAssessment:
    """Apply the exact first-pilot policy to one relationship observation."""

    if not isinstance(record, RuntimeRelationshipRecord):
        raise GraphEvidencePolicyError(
            "record must be a RuntimeRelationshipRecord"
        )
    if not isinstance(resolved_evidence, ResolvedRecordEvidence):
        raise GraphEvidencePolicyError(
            "resolved_evidence must be a ResolvedRecordEvidence"
        )
    if policy != PILOT_GRAPH_EVIDENCE_POLICY_V01:
        raise GraphEvidencePolicyError(
            f"unsupported graph evidence policy: {policy}"
        )
    if record.envelope.record_id != resolved_evidence.record_id:
        raise GraphEvidencePolicyError(
            "record_id does not match resolved evidence"
        )

    record_normalizer = VersionedReference(
        record.envelope.producer_id,
        record.envelope.producer_version,
    )
    if record_normalizer != resolved_evidence.normalizer:
        raise GraphEvidencePolicyError(
            "record normalizer does not match resolved evidence normalizer"
        )

    missing = []
    if record.subject.canonical_identity is None:
        missing.append("subject")
    if record.object.canonical_identity is None:
        missing.append("object")
    if missing:
        return GraphEvidenceAssessment(
            record_id=record.envelope.record_id,
            policy=policy,
            decision=GraphEvidenceDecision.UNRESOLVED,
            reason=(
                "missing canonical identity for " + " and ".join(missing)
            ),
        )

    if record.relationship is RuntimeRelationship.SCHEDULED_ON:
        required_normalizer = _SLURM_NORMALIZER
        required_role = EvidenceSourceRole.SCHEDULER
    else:
        required_normalizer = _RUNTIME_NORMALIZER
        required_role = EvidenceSourceRole.CONTAINER_RUNTIME

    observed_roles = {
        item.source_role for item in resolved_evidence.references
    }
    if (
        record_normalizer == required_normalizer
        and required_role in observed_roles
    ):
        return GraphEvidenceAssessment(
            record_id=record.envelope.record_id,
            policy=policy,
            decision=GraphEvidenceDecision.CONFIRMED,
            reason=(
                f"accepted {required_role.value} evidence from "
                f"{required_normalizer.identifier}@{required_normalizer.version}"
            ),
        )

    roles = ",".join(sorted(item.value for item in observed_roles))
    return GraphEvidenceAssessment(
        record_id=record.envelope.record_id,
        policy=policy,
        decision=GraphEvidenceDecision.UNCERTAIN,
        reason=(
            "source-role and normalizer pair is not accepted by policy; "
            f"roles={roles}; normalizer="
            f"{record_normalizer.identifier}@{record_normalizer.version}"
        ),
    )
