from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.evidence_resolution import (
    ResolvedEvidenceReference,
    ResolvedRecordEvidence,
)
from src.ambit.graph_evidence_policy import (
    PILOT_GRAPH_EVIDENCE_POLICY_V01,
    GraphEvidenceAssessment,
    GraphEvidenceDecision,
    GraphEvidencePolicyError,
    assess_runtime_relationship,
)
from src.ambit.identifiers import RawEvidenceReference
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.run_artifacts import EvidenceSourceRole, VersionedReference
from src.ambit.schemas.runtime_relationship_records import (
    RuntimeEntityReference,
    RuntimeEntityType,
    RuntimeRelationship,
    RuntimeRelationshipRecord,
)


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
RECORD_ID = "record-sha256:" + "a" * 64
OTHER_RECORD_ID = "record-sha256:" + "b" * 64
ARTIFACT_SHA = "c" * 64


def entity(
    entity_type: RuntimeEntityType,
    *,
    canonical: bool = True,
) -> RuntimeEntityReference:
    identities = {
        RuntimeEntityType.SLURM_JOB: (
            "job:4182",
            "slurm-job:pilot-cluster:4182",
        ),
        RuntimeEntityType.COMPUTE_NODE: (
            "pilot-cn01",
            "compute-node:pilot-cluster:pilot-cn01",
        ),
        RuntimeEntityType.CONTAINER: (
            "instance:K1",
            "container:pilot-cluster:4182:K1",
        ),
        RuntimeEntityType.PROCESS: (
            "pid:1260",
            "process:pilot-cluster:4182:1260",
        ),
    }
    observed, canonical_identity = identities[entity_type]
    return RuntimeEntityReference(
        entity_type,
        observed,
        canonical_identity if canonical else None,
    )


def relationship_record(
    *,
    subject_type: RuntimeEntityType = RuntimeEntityType.SLURM_JOB,
    relationship: RuntimeRelationship = RuntimeRelationship.SCHEDULED_ON,
    object_type: RuntimeEntityType = RuntimeEntityType.COMPUTE_NODE,
    subject_canonical: bool = True,
    object_canonical: bool = True,
    producer_id: str = "slurm-relationship-normalizer",
    producer_version: str = "0.1",
) -> RuntimeRelationshipRecord:
    return RuntimeRelationshipRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version="ambit.runtime-relationship/v0.1",
            record_type=RecordType.RUNTIME_RELATIONSHIP,
            record_id=RECORD_ID,
            run_id=RUN_ID,
            producer_id=producer_id,
            producer_version=producer_version,
            raw_evidence_references=(
                RawEvidenceReference("source-artifact", "line:1"),
            ),
        ),
        subject=entity(subject_type, canonical=subject_canonical),
        relationship=relationship,
        object=entity(object_type, canonical=object_canonical),
    )


def resolved(
    *,
    record_id: str = RECORD_ID,
    source_roles: tuple[EvidenceSourceRole, ...] = (
        EvidenceSourceRole.SCHEDULER,
    ),
    normalizer: VersionedReference = VersionedReference(
        "slurm-relationship-normalizer", "0.1"
    ),
) -> ResolvedRecordEvidence:
    references = tuple(
        ResolvedEvidenceReference(
            raw_reference=RawEvidenceReference(
                f"artifact-{index}",
                "line:1",
            ),
            source_role=role,
            artifact_relative_path=f"raw/artifact-{index}.jsonl",
            artifact_sha256=ARTIFACT_SHA,
        )
        for index, role in enumerate(source_roles)
    )
    return ResolvedRecordEvidence(record_id, normalizer, references)


def test_policy_has_frozen_versioned_identity() -> None:
    assert PILOT_GRAPH_EVIDENCE_POLICY_V01 == VersionedReference(
        "pilot-graph-evidence", "0.1"
    )


def test_scheduler_evidence_confirms_scheduled_on_relationship() -> None:
    assessment = assess_runtime_relationship(
        relationship_record(),
        resolved(),
        policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
    )

    assert assessment.decision is GraphEvidenceDecision.CONFIRMED
    assert assessment.record_id == RECORD_ID
    assert assessment.policy == PILOT_GRAPH_EVIDENCE_POLICY_V01
    assert "scheduler" in assessment.reason


@pytest.mark.parametrize(
    ("subject_type", "object_type"),
    [
        (RuntimeEntityType.SLURM_JOB, RuntimeEntityType.PROCESS),
        (RuntimeEntityType.SLURM_JOB, RuntimeEntityType.CONTAINER),
        (RuntimeEntityType.CONTAINER, RuntimeEntityType.PROCESS),
    ],
)
def test_runtime_evidence_confirms_each_launched_relationship(
    subject_type: RuntimeEntityType,
    object_type: RuntimeEntityType,
) -> None:
    assessment = assess_runtime_relationship(
        relationship_record(
            subject_type=subject_type,
            relationship=RuntimeRelationship.LAUNCHED,
            object_type=object_type,
            producer_id="runtime-relationship-normalizer",
        ),
        resolved(
            source_roles=(EvidenceSourceRole.CONTAINER_RUNTIME,),
            normalizer=VersionedReference(
                "runtime-relationship-normalizer", "0.1"
            ),
        ),
        policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
    )

    assert assessment.decision is GraphEvidenceDecision.CONFIRMED


@pytest.mark.parametrize("missing_endpoint", ["subject", "object"])
def test_missing_canonical_endpoint_is_unresolved(
    missing_endpoint: str,
) -> None:
    assessment = assess_runtime_relationship(
        relationship_record(
            subject_canonical=missing_endpoint != "subject",
            object_canonical=missing_endpoint != "object",
        ),
        resolved(),
        policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
    )

    assert assessment.decision is GraphEvidenceDecision.UNRESOLVED
    assert missing_endpoint in assessment.reason


@pytest.mark.parametrize(
    ("source_roles", "normalizer"),
    [
        (
            (EvidenceSourceRole.CONTROLLER_JOURNAL,),
            VersionedReference("slurm-relationship-normalizer", "0.1"),
        ),
        (
            (EvidenceSourceRole.SCHEDULER,),
            VersionedReference("other-normalizer", "0.1"),
        ),
        (
            (EvidenceSourceRole.ACTIVE_SENSOR,),
            VersionedReference("slurm-relationship-normalizer", "0.1"),
        ),
    ],
)
def test_nonaccepted_source_normalizer_pair_is_uncertain(
    source_roles: tuple[EvidenceSourceRole, ...],
    normalizer: VersionedReference,
) -> None:
    assessment = assess_runtime_relationship(
        relationship_record(
            producer_id=normalizer.identifier,
            producer_version=normalizer.version,
        ),
        resolved(source_roles=source_roles, normalizer=normalizer),
        policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
    )

    assert assessment.decision is GraphEvidenceDecision.UNCERTAIN
    assert "not accepted" in assessment.reason


def test_one_accepted_reference_is_sufficient_among_multiple_sources() -> None:
    assessment = assess_runtime_relationship(
        relationship_record(),
        resolved(
            source_roles=(
                EvidenceSourceRole.CONTROLLER_JOURNAL,
                EvidenceSourceRole.SCHEDULER,
            )
        ),
        policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
    )

    assert assessment.decision is GraphEvidenceDecision.CONFIRMED


def test_record_and_resolution_identity_must_match() -> None:
    with pytest.raises(GraphEvidencePolicyError, match="record_id"):
        assess_runtime_relationship(
            relationship_record(),
            resolved(record_id=OTHER_RECORD_ID),
            policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
        )


def test_record_normalizer_and_resolved_normalizer_must_match() -> None:
    with pytest.raises(GraphEvidencePolicyError, match="normalizer"):
        assess_runtime_relationship(
            relationship_record(),
            resolved(normalizer=VersionedReference("other-normalizer", "0.1")),
            policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
        )


def test_unknown_policy_version_is_rejected() -> None:
    with pytest.raises(GraphEvidencePolicyError, match="policy"):
        assess_runtime_relationship(
            relationship_record(),
            resolved(),
            policy=VersionedReference("pilot-graph-evidence", "0.2"),
        )


def test_assessment_is_immutable_and_contains_no_contract_decision() -> None:
    assessment = assess_runtime_relationship(
        relationship_record(),
        resolved(),
        policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
    )

    assert isinstance(assessment, GraphEvidenceAssessment)
    assert not hasattr(assessment, "contract_decision")
    with pytest.raises(FrozenInstanceError):
        assessment.reason = "changed"  # type: ignore[misc]
