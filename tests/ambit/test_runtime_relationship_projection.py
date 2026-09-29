from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.graph_evidence_policy import (
    PILOT_GRAPH_EVIDENCE_POLICY_V01,
    GraphEvidenceAssessment,
    GraphEvidenceDecision,
)
from src.ambit.identifiers import RawEvidenceReference
from src.ambit.runtime_relationship_projection import (
    RuntimeRelationshipProjection,
    RuntimeRelationshipProjectionError,
    project_runtime_relationships,
)
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.graph_build_report import GraphRecordDisposition
from src.ambit.schemas.job_graph import (
    GraphCertainty,
    GraphRelationship,
    GraphSupportSource,
    GraphVertexType,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.runtime_relationship_records import (
    RuntimeEntityReference,
    RuntimeEntityType,
    RuntimeRelationship,
    RuntimeRelationshipRecord,
)


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
BUILDER = VersionedReference("job-graph-builder", "0.1")


def record_id(character: str) -> str:
    return "record-sha256:" + character * 64


def entity(
    entity_type: RuntimeEntityType,
    name: str,
    *,
    canonical: bool = True,
) -> RuntimeEntityReference:
    prefixes = {
        RuntimeEntityType.SLURM_JOB: "slurm-job:pilot-cluster",
        RuntimeEntityType.COMPUTE_NODE: "compute-node:pilot-cluster",
        RuntimeEntityType.CONTAINER: "container:pilot-cluster:4182",
        RuntimeEntityType.PROCESS: "process:pilot-cluster:4182",
    }
    return RuntimeEntityReference(
        entity_type=entity_type,
        observed_identity=name,
        canonical_identity=(
            f"{prefixes[entity_type]}:{name}" if canonical else None
        ),
    )


def relationship_record(
    character: str,
    *,
    subject: RuntimeEntityReference | None = None,
    relationship: RuntimeRelationship = RuntimeRelationship.SCHEDULED_ON,
    object: RuntimeEntityReference | None = None,
    run_id: str = RUN_ID,
) -> RuntimeRelationshipRecord:
    if subject is None:
        subject = entity(RuntimeEntityType.SLURM_JOB, "4182")
    if object is None:
        object = entity(RuntimeEntityType.COMPUTE_NODE, "pilot-cn01")
    return RuntimeRelationshipRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version="ambit.runtime-relationship/v0.1",
            record_type=RecordType.RUNTIME_RELATIONSHIP,
            record_id=record_id(character),
            run_id=run_id,
            producer_id="relationship-normalizer",
            producer_version="0.1",
            raw_evidence_references=(
                RawEvidenceReference("runtime-records", f"line:{character}"),
            ),
        ),
        subject=subject,
        relationship=relationship,
        object=object,
    )


def assessment(
    character: str,
    decision: GraphEvidenceDecision = GraphEvidenceDecision.CONFIRMED,
    *,
    policy: VersionedReference = PILOT_GRAPH_EVIDENCE_POLICY_V01,
) -> GraphEvidenceAssessment:
    reasons = {
        GraphEvidenceDecision.CONFIRMED: "accepted platform evidence",
        GraphEvidenceDecision.UNCERTAIN: "source pair is not accepted",
        GraphEvidenceDecision.UNRESOLVED: "object has no canonical identity",
    }
    return GraphEvidenceAssessment(
        record_id=record_id(character),
        policy=policy,
        decision=decision,
        reason=reasons[decision],
    )


def project(
    records: tuple[RuntimeRelationshipRecord, ...],
    assessments: tuple[GraphEvidenceAssessment, ...],
) -> RuntimeRelationshipProjection:
    return project_runtime_relationships(
        run_id=RUN_ID,
        graph_builder=BUILDER,
        evidence_policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
        records=records,
        assessments=assessments,
    )


def nominal_records() -> tuple[RuntimeRelationshipRecord, ...]:
    job = entity(RuntimeEntityType.SLURM_JOB, "4182")
    container = entity(RuntimeEntityType.CONTAINER, "K1")
    return (
        relationship_record(
            "a",
            subject=job,
            relationship=RuntimeRelationship.SCHEDULED_ON,
            object=entity(RuntimeEntityType.COMPUTE_NODE, "pilot-cn01"),
        ),
        relationship_record(
            "b",
            subject=job,
            relationship=RuntimeRelationship.LAUNCHED,
            object=entity(RuntimeEntityType.PROCESS, "1200"),
        ),
        relationship_record(
            "c",
            subject=job,
            relationship=RuntimeRelationship.LAUNCHED,
            object=container,
        ),
        relationship_record(
            "d",
            subject=container,
            relationship=RuntimeRelationship.LAUNCHED,
            object=entity(RuntimeEntityType.PROCESS, "1260"),
        ),
    )


def test_nominal_runtime_records_create_only_runtime_projection() -> None:
    records = nominal_records()
    value = project(
        records,
        tuple(assessment(character) for character in "abcd"),
    )

    assert len(value.vertices) == 5
    assert len(value.edges) == 4
    assert len(value.entries) == 4
    assert all(item.certainty is GraphCertainty.CONFIRMED for item in value.edges)
    assert all(
        item.disposition is GraphRecordDisposition.INCLUDED_CONFIRMED
        for item in value.entries
    )
    assert GraphVertexType.RUN not in {item.vertex_type for item in value.vertices}


def test_same_logical_relationship_is_merged_and_all_support_is_retained() -> None:
    first = relationship_record("a")
    second = relationship_record("b")

    value = project(
        (first, second),
        (
            assessment("a", GraphEvidenceDecision.UNCERTAIN),
            assessment("b", GraphEvidenceDecision.CONFIRMED),
        ),
    )

    assert len(value.edges) == 1
    edge = value.edges[0]
    assert edge.certainty is GraphCertainty.CONFIRMED
    assert {
        item.source_identity
        for item in edge.support_references
        if item.source is GraphSupportSource.CANONICAL_RECORD
    } == {record_id("a"), record_id("b")}
    assert all(
        item.disposition is GraphRecordDisposition.INCLUDED_CONFIRMED
        and item.graph_edge_id == edge.edge_id
        for item in value.entries
    )
    weak_entry = next(item for item in value.entries if item.record_id == record_id("a"))
    assert "another accepted record" in weak_entry.reason


def test_all_uncertain_support_creates_uncertain_edge_and_vertices() -> None:
    value = project(
        (relationship_record("a"), relationship_record("b")),
        (
            assessment("a", GraphEvidenceDecision.UNCERTAIN),
            assessment("b", GraphEvidenceDecision.UNCERTAIN),
        ),
    )

    assert len(value.edges) == 1
    assert value.edges[0].certainty is GraphCertainty.UNCERTAIN
    assert all(
        item.certainty is GraphCertainty.UNCERTAIN for item in value.vertices
    )
    assert all(
        item.disposition is GraphRecordDisposition.INCLUDED_UNCERTAIN
        for item in value.entries
    )


def test_unresolved_record_creates_entry_but_no_vertex_or_edge() -> None:
    unresolved = relationship_record(
        "a",
        object=entity(
            RuntimeEntityType.COMPUTE_NODE,
            "pilot-cn01",
            canonical=False,
        ),
    )

    value = project(
        (unresolved,),
        (assessment("a", GraphEvidenceDecision.UNRESOLVED),),
    )

    assert value.vertices == ()
    assert value.edges == ()
    assert value.entries[0].disposition is GraphRecordDisposition.UNRESOLVED
    assert value.entries[0].graph_edge_id is None


def test_different_children_remain_separate_edges() -> None:
    job = entity(RuntimeEntityType.SLURM_JOB, "4182")
    first = relationship_record(
        "a",
        subject=job,
        relationship=RuntimeRelationship.LAUNCHED,
        object=entity(RuntimeEntityType.PROCESS, "1200"),
    )
    second = relationship_record(
        "b",
        subject=job,
        relationship=RuntimeRelationship.LAUNCHED,
        object=entity(RuntimeEntityType.PROCESS, "1201"),
    )

    value = project(
        (first, second),
        (assessment("a"), assessment("b")),
    )

    assert len(value.edges) == 2
    assert {item.relationship for item in value.edges} == {
        GraphRelationship.LAUNCHED
    }


def test_projection_is_deterministic_across_input_order() -> None:
    records = nominal_records()
    assessments = tuple(assessment(character) for character in "abcd")

    first = project(records, assessments)
    second = project(
        tuple(reversed(records)),
        tuple(reversed(assessments)),
    )

    assert first == second


def test_every_record_requires_exactly_one_matching_assessment() -> None:
    with pytest.raises(RuntimeRelationshipProjectionError, match="missing"):
        project((relationship_record("a"),), ())
    with pytest.raises(RuntimeRelationshipProjectionError, match="unexpected"):
        project((), (assessment("a"),))
    with pytest.raises(RuntimeRelationshipProjectionError, match="duplicate"):
        project(
            (relationship_record("a"),),
            (assessment("a"), assessment("a")),
        )


def test_duplicate_record_identity_is_rejected() -> None:
    with pytest.raises(RuntimeRelationshipProjectionError, match="duplicate"):
        project(
            (relationship_record("a"), relationship_record("a")),
            (assessment("a"),),
        )


def test_records_must_belong_to_projection_run() -> None:
    with pytest.raises(RuntimeRelationshipProjectionError, match="run_id"):
        project(
            (relationship_record("a", run_id="other-run"),),
            (assessment("a"),),
        )


def test_assessments_must_use_projection_policy() -> None:
    with pytest.raises(RuntimeRelationshipProjectionError, match="policy"):
        project(
            (relationship_record("a"),),
            (
                assessment(
                    "a",
                    policy=VersionedReference("pilot-graph-evidence", "0.2"),
                ),
            ),
        )


def test_included_assessment_requires_canonical_endpoints() -> None:
    incomplete = relationship_record(
        "a",
        object=entity(
            RuntimeEntityType.COMPUTE_NODE,
            "pilot-cn01",
            canonical=False,
        ),
    )

    with pytest.raises(RuntimeRelationshipProjectionError, match="canonical"):
        project((incomplete,), (assessment("a"),))


def test_projection_is_immutable() -> None:
    value = project(
        (relationship_record("a"),),
        (assessment("a"),),
    )

    with pytest.raises(FrozenInstanceError):
        value.run_id = "changed"  # type: ignore[misc]
