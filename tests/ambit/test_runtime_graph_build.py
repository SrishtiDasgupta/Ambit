from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.evidence_resolution import EvidenceResolutionError
from src.ambit.graph_evidence_policy import PILOT_GRAPH_EVIDENCE_POLICY_V01
from src.ambit.identifiers import RawEvidenceReference
from src.ambit.runtime_graph_build import (
    RuntimeGraphBuildResult,
    build_runtime_job_graph,
)
from src.ambit.schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from src.ambit.schemas.graph_build_report import (
    GraphRecordDisposition,
    validate_graph_build_outputs,
)
from src.ambit.schemas.job_graph import (
    GraphCertainty,
    GraphRelationship,
    GraphSupportSource,
    GraphVertexType,
)
from src.ambit.schemas.run_artifacts import (
    CollectionStatus,
    ControllerKind,
    EvidenceArtifact,
    EvidenceManifest,
    EvidenceSourceRole,
    FrozenInput,
    RunPlan,
    VersionedReference,
)
from src.ambit.schemas.runtime_relationship_records import (
    RuntimeEntityReference,
    RuntimeEntityType,
    RuntimeRelationship,
    RuntimeRelationshipRecord,
)
from src.ambit.storage.json_job_graph import encode_job_graph


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
PLAN_SHA = "a" * 64
STREAM_SHA = "b" * 64
SLURM_SHA = "c" * 64
RUNTIME_SHA = "d" * 64
JOURNAL_SHA = "e" * 64
NOW = datetime(2026, 9, 29, 10, 0, tzinfo=timezone.utc)
BUILDER = VersionedReference("job-graph-builder", "0.1")
SLURM_NORMALIZER = VersionedReference(
    "slurm-relationship-normalizer", "0.1"
)
RUNTIME_NORMALIZER = VersionedReference(
    "runtime-relationship-normalizer", "0.1"
)


def record_id(character: str) -> str:
    return "record-sha256:" + character * 64


def plan(*, run_id: str = RUN_ID) -> RunPlan:
    return RunPlan(
        run_id=run_id,
        run_label="pilot-csv-summary_direct_repeat-001",
        created_at_utc=NOW,
        task=VersionedReference("pilot-csv-summary", "0.1"),
        contract=VersionedReference("pilot-csv-summary-contract", "0.1"),
        result_validator=VersionedReference(
            "pilot-csv-summary-validator", "0.1"
        ),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=VersionedReference("direct-controller", "0.1"),
        runtime_profile=VersionedReference(
            "pilot-apptainer-default", "0.1"
        ),
        inputs=(
            FrozenInput(
                "task_input",
                "input/input.csv",
                "4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0",
            ),
        ),
        component_versions=(SLURM_NORMALIZER, RUNTIME_NORMALIZER, BUILDER),
        experimental_repeat=1,
    )


def artifact(
    artifact_id: str,
    source: EvidenceSourceRole,
    digest: str,
) -> EvidenceArtifact:
    return EvidenceArtifact(
        artifact_id=artifact_id,
        source=source,
        relative_path=f"raw/{artifact_id}.jsonl",
        collection_status=CollectionStatus.COLLECTED,
        size_bytes=128,
        sha256=digest,
    )


def manifest(*, run_id: str = RUN_ID) -> EvidenceManifest:
    return EvidenceManifest(
        run_id=run_id,
        sealed_at_utc=NOW,
        artifacts=(
            artifact(
                "slurm-records", EvidenceSourceRole.SCHEDULER, SLURM_SHA
            ),
            artifact(
                "runtime-records",
                EvidenceSourceRole.CONTAINER_RUNTIME,
                RUNTIME_SHA,
            ),
            artifact(
                "controller-journal",
                EvidenceSourceRole.CONTROLLER_JOURNAL,
                JOURNAL_SHA,
            ),
        ),
        collector_versions=(
            VersionedReference("slurm-collector", "0.1"),
            VersionedReference("runtime-collector", "0.1"),
        ),
    )


def entity(
    entity_type: RuntimeEntityType,
    observed: str,
    canonical: str | None,
) -> RuntimeEntityReference:
    return RuntimeEntityReference(entity_type, observed, canonical)


JOB = entity(
    RuntimeEntityType.SLURM_JOB,
    "job:4182",
    "slurm-job:pilot-cluster:4182",
)
NODE = entity(
    RuntimeEntityType.COMPUTE_NODE,
    "pilot-cn01",
    "compute-node:pilot-cluster:pilot-cn01",
)
LAUNCHER = entity(
    RuntimeEntityType.PROCESS,
    "pid:1200",
    "process:pilot-cluster:4182:1200",
)
CONTAINER = entity(
    RuntimeEntityType.CONTAINER,
    "instance:K1",
    "container:pilot-cluster:4182:K1",
)
WORKER = entity(
    RuntimeEntityType.PROCESS,
    "pid:1260",
    "process:pilot-cluster:4182:1260",
)


def relationship_record(
    character: str,
    *,
    subject: RuntimeEntityReference,
    relationship: RuntimeRelationship,
    object: RuntimeEntityReference,
    producer: VersionedReference,
    artifact_id: str,
    run_id: str = RUN_ID,
) -> RuntimeRelationshipRecord:
    return RuntimeRelationshipRecord(
        envelope=CanonicalRecordEnvelope(
            schema_version="ambit.runtime-relationship/v0.1",
            record_type=RecordType.RUNTIME_RELATIONSHIP,
            record_id=record_id(character),
            run_id=run_id,
            producer_id=producer.identifier,
            producer_version=producer.version,
            raw_evidence_references=(
                RawEvidenceReference(artifact_id, f"line:{character}"),
            ),
        ),
        subject=subject,
        relationship=relationship,
        object=object,
    )


def nominal_records() -> tuple[RuntimeRelationshipRecord, ...]:
    return (
        relationship_record(
            "1",
            subject=JOB,
            relationship=RuntimeRelationship.SCHEDULED_ON,
            object=NODE,
            producer=SLURM_NORMALIZER,
            artifact_id="slurm-records",
        ),
        relationship_record(
            "2",
            subject=JOB,
            relationship=RuntimeRelationship.LAUNCHED,
            object=LAUNCHER,
            producer=RUNTIME_NORMALIZER,
            artifact_id="runtime-records",
        ),
        relationship_record(
            "3",
            subject=JOB,
            relationship=RuntimeRelationship.LAUNCHED,
            object=CONTAINER,
            producer=RUNTIME_NORMALIZER,
            artifact_id="runtime-records",
        ),
        relationship_record(
            "4",
            subject=CONTAINER,
            relationship=RuntimeRelationship.LAUNCHED,
            object=WORKER,
            producer=RUNTIME_NORMALIZER,
            artifact_id="runtime-records",
        ),
    )


def build(
    records: tuple[RuntimeRelationshipRecord, ...] | None = None,
    *,
    run_plan: RunPlan | None = None,
    evidence_manifest: EvidenceManifest | None = None,
) -> RuntimeGraphBuildResult:
    return build_runtime_job_graph(
        plan=run_plan or plan(),
        manifest=evidence_manifest or manifest(),
        records=nominal_records() if records is None else records,
        run_plan_sha256=PLAN_SHA,
        canonical_record_stream_sha256=STREAM_SHA,
        graph_builder=BUILDER,
        evidence_policy=PILOT_GRAPH_EVIDENCE_POLICY_V01,
    )


def test_golden_runtime_evidence_builds_auditable_partial_job_graph() -> None:
    result = build()

    assert isinstance(result, RuntimeGraphBuildResult)
    assert result.graph.run_id == RUN_ID
    assert len(result.graph.vertices) == 6
    assert len(result.graph.edges) == 4
    assert {
        (vertex.vertex_type, vertex.canonical_identity)
        for vertex in result.graph.vertices
    } == {
        (GraphVertexType.RUN, RUN_ID),
        (GraphVertexType.SLURM_JOB, JOB.canonical_identity),
        (GraphVertexType.COMPUTE_NODE, NODE.canonical_identity),
        (GraphVertexType.PROCESS, LAUNCHER.canonical_identity),
        (GraphVertexType.CONTAINER, CONTAINER.canonical_identity),
        (GraphVertexType.PROCESS, WORKER.canonical_identity),
    }
    assert [edge.relationship for edge in result.graph.edges].count(
        GraphRelationship.SCHEDULED_ON
    ) == 1
    assert [edge.relationship for edge in result.graph.edges].count(
        GraphRelationship.LAUNCHED
    ) == 3
    assert all(
        edge.certainty is GraphCertainty.CONFIRMED
        for edge in result.graph.edges
    )
    assert all(
        entry.disposition is GraphRecordDisposition.INCLUDED_CONFIRMED
        for entry in result.report.entries
    )

    run_vertex = next(
        vertex
        for vertex in result.graph.vertices
        if vertex.vertex_type is GraphVertexType.RUN
    )
    assert run_vertex.support_references == (
        next(
            support
            for support in run_vertex.support_references
            if support.source is GraphSupportSource.RUN_PLAN
        ),
    )
    assert run_vertex.support_references[0].source_identity == PLAN_SHA
    assert run_vertex.support_references[0].locator == "/run_id"

    graph_bytes = encode_job_graph(result.graph)
    graph_sha256 = hashlib.sha256(graph_bytes).hexdigest()
    assert result.report.job_graph_sha256 == graph_sha256
    validate_graph_build_outputs(
        result.report,
        result.graph,
        actual_job_graph_sha256=graph_sha256,
        expected_runtime_relationship_record_ids=tuple(
            record.envelope.record_id for record in nominal_records()
        ),
    )


def test_build_is_deterministic_across_record_order() -> None:
    records = nominal_records()

    first = build(records)
    second = build(tuple(reversed(records)))

    assert first == second
    assert encode_job_graph(first.graph) == encode_job_graph(second.graph)


def test_accepted_and_unaccepted_observations_merge_without_losing_support() -> None:
    accepted = nominal_records()[0]
    unaccepted = relationship_record(
        "5",
        subject=JOB,
        relationship=RuntimeRelationship.SCHEDULED_ON,
        object=NODE,
        producer=SLURM_NORMALIZER,
        artifact_id="controller-journal",
    )

    result = build((accepted, unaccepted))

    assert len(result.graph.edges) == 1
    edge = result.graph.edges[0]
    assert edge.certainty is GraphCertainty.CONFIRMED
    assert {
        support.source_identity for support in edge.support_references
    } == {accepted.envelope.record_id, unaccepted.envelope.record_id}
    assert all(
        entry.disposition is GraphRecordDisposition.INCLUDED_CONFIRMED
        for entry in result.report.entries
    )


def test_unresolved_identity_is_accounted_for_without_inventing_graph_items() -> None:
    unresolved_node = replace(NODE, canonical_identity=None)
    unresolved = relationship_record(
        "1",
        subject=JOB,
        relationship=RuntimeRelationship.SCHEDULED_ON,
        object=unresolved_node,
        producer=SLURM_NORMALIZER,
        artifact_id="slurm-records",
    )

    result = build((unresolved,))

    assert {
        (vertex.vertex_type, vertex.canonical_identity)
        for vertex in result.graph.vertices
    } == {(GraphVertexType.RUN, RUN_ID)}
    assert result.graph.edges == ()
    assert result.report.entries[0].disposition is GraphRecordDisposition.UNRESOLVED
    assert result.report.entries[0].graph_edge_id is None


def test_record_from_another_run_cannot_be_mixed_into_build() -> None:
    foreign = replace(
        nominal_records()[0],
        envelope=replace(nominal_records()[0].envelope, run_id="other-run"),
    )

    with pytest.raises(EvidenceResolutionError, match="run_id"):
        build((foreign,))


def test_manifest_from_another_run_cannot_be_mixed_into_build() -> None:
    with pytest.raises(EvidenceResolutionError, match="run_id"):
        build(evidence_manifest=manifest(run_id="other-run"))


def test_record_reference_missing_from_sealed_manifest_stops_build() -> None:
    bad = replace(
        nominal_records()[0],
        envelope=replace(
            nominal_records()[0].envelope,
            raw_evidence_references=(
                RawEvidenceReference("not-sealed", "line:1"),
            ),
        ),
    )

    with pytest.raises(EvidenceResolutionError, match="not in sealed manifest"):
        build((bad,))


def test_unregistered_normalizer_stops_build_before_interpretation() -> None:
    bad = relationship_record(
        "1",
        subject=JOB,
        relationship=RuntimeRelationship.SCHEDULED_ON,
        object=NODE,
        producer=VersionedReference("unknown-normalizer", "0.1"),
        artifact_id="slurm-records",
    )

    with pytest.raises(EvidenceResolutionError, match="not registered"):
        build((bad,))
