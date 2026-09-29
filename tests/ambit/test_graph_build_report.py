from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from src.ambit.identifiers import graph_edge_id, graph_vertex_id
from src.ambit.schemas.graph_build_report import (
    GraphBuildReport,
    GraphBuildReportValidationError,
    GraphRecordDisposition,
    GraphRecordDispositionEntry,
    validate_graph_build_accounting,
    validate_graph_build_outputs,
)
from src.ambit.schemas.job_graph import (
    GraphCertainty,
    GraphEdge,
    GraphRelationship,
    GraphSupportReference,
    GraphSupportSource,
    GraphVertex,
    GraphVertexType,
    JobGraph,
)
from src.ambit.schemas.run_artifacts import VersionedReference


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
RECORD_A = "record-sha256:" + "a" * 64
RECORD_B = "record-sha256:" + "b" * 64
RECORD_C = "record-sha256:" + "c" * 64
EDGE_A = "edge-sha256:" + "a" * 64
EDGE_B = "edge-sha256:" + "b" * 64
STREAM_SHA = "d" * 64
GRAPH_SHA = "e" * 64
PLAN_SHA = "f" * 64
BUILDER = VersionedReference("job-graph-builder", "0.1")


def entry(
    *,
    record_id: str = RECORD_A,
    disposition: GraphRecordDisposition = GraphRecordDisposition.INCLUDED_CONFIRMED,
    graph_edge_id: str | None = EDGE_A,
    reason: str = "accepted platform evidence under pilot policy",
) -> GraphRecordDispositionEntry:
    return GraphRecordDispositionEntry(
        record_id=record_id,
        disposition=disposition,
        graph_edge_id=graph_edge_id,
        reason=reason,
    )


def report(
    *, entries: tuple[GraphRecordDispositionEntry, ...] | None = None
) -> GraphBuildReport:
    if entries is None:
        entries = (
            entry(),
            entry(
                record_id=RECORD_B,
                disposition=GraphRecordDisposition.INCLUDED_UNCERTAIN,
                graph_edge_id=EDGE_B,
                reason="source role is not sufficient for confirmation",
            ),
            entry(
                record_id=RECORD_C,
                disposition=GraphRecordDisposition.UNRESOLVED,
                graph_edge_id=None,
                reason="object has no canonical identity",
            ),
        )
    return GraphBuildReport(
        run_id=RUN_ID,
        graph_builder=VersionedReference("job-graph-builder", "0.1"),
        evidence_policy=VersionedReference("pilot-graph-evidence", "0.1"),
        canonical_record_stream_sha256=STREAM_SHA,
        job_graph_sha256=GRAPH_SHA,
        entries=entries,
    )


def runtime_graph(
    *,
    certainty: GraphCertainty = GraphCertainty.CONFIRMED,
    supporting_record_id: str = RECORD_A,
) -> JobGraph:
    builder_identity = f"{BUILDER.identifier}@{BUILDER.version}"
    plan_support_token = f"run-plan:{PLAN_SHA}:/run_id"
    run_id = graph_vertex_id(
        run_id=RUN_ID,
        vertex_type=GraphVertexType.RUN.value,
        canonical_identity=RUN_ID,
        graph_builder_version=builder_identity,
        certainty=GraphCertainty.CONFIRMED.value,
        derivation_rule="run-from-plan",
        support_references=(plan_support_token,),
    )
    record_support = GraphSupportReference(
        GraphSupportSource.CANONICAL_RECORD,
        supporting_record_id,
        None,
    )
    run = GraphVertex(
        vertex_id=run_id,
        vertex_type=GraphVertexType.RUN,
        canonical_identity=RUN_ID,
        certainty=GraphCertainty.CONFIRMED,
        uncertainty_reason=None,
        derivation_rule="run-from-plan",
        support_references=(
            GraphSupportReference(
                GraphSupportSource.RUN_PLAN,
                PLAN_SHA,
                "/run_id",
            ),
        ),
    )

    def runtime_vertex(
        vertex_type: GraphVertexType, canonical_identity: str
    ) -> GraphVertex:
        vertex_id = graph_vertex_id(
            run_id=RUN_ID,
            vertex_type=vertex_type.value,
            canonical_identity=canonical_identity,
            graph_builder_version=builder_identity,
            certainty=GraphCertainty.CONFIRMED.value,
            derivation_rule="runtime-object",
            support_references=(record_support.identity_token,),
        )
        return GraphVertex(
            vertex_id=vertex_id,
            vertex_type=vertex_type,
            canonical_identity=canonical_identity,
            certainty=GraphCertainty.CONFIRMED,
            uncertainty_reason=None,
            derivation_rule="runtime-object",
            support_references=(record_support,),
        )

    job = runtime_vertex(
        GraphVertexType.SLURM_JOB,
        "slurm-job:pilot-cluster:4182",
    )
    node = runtime_vertex(
        GraphVertexType.COMPUTE_NODE,
        "compute-node:pilot-cluster:pilot-cn01",
    )
    uncertainty_reason = (
        "source role is not sufficient for confirmation"
        if certainty is GraphCertainty.UNCERTAIN
        else None
    )
    edge_id = graph_edge_id(
        run_id=RUN_ID,
        source_vertex_id=job.vertex_id,
        relationship=GraphRelationship.SCHEDULED_ON.value,
        target_vertex_id=node.vertex_id,
        graph_builder_version=builder_identity,
        certainty=certainty.value,
        derivation_rule="pilot-scheduled-on",
        support_references=(record_support.identity_token,),
    )
    edge = GraphEdge(
        edge_id=edge_id,
        source_vertex_id=job.vertex_id,
        relationship=GraphRelationship.SCHEDULED_ON,
        target_vertex_id=node.vertex_id,
        certainty=certainty,
        uncertainty_reason=uncertainty_reason,
        derivation_rule="pilot-scheduled-on",
        support_references=(record_support,),
    )
    return JobGraph(
        run_id=RUN_ID,
        graph_builder=BUILDER,
        run_plan_sha256=PLAN_SHA,
        canonical_record_stream_sha256=STREAM_SHA,
        vertices=(run, job, node),
        edges=(edge,),
    )


def report_for_graph(graph: JobGraph) -> GraphBuildReport:
    return GraphBuildReport(
        run_id=RUN_ID,
        graph_builder=BUILDER,
        evidence_policy=VersionedReference("pilot-graph-evidence", "0.1"),
        canonical_record_stream_sha256=STREAM_SHA,
        job_graph_sha256=GRAPH_SHA,
        entries=(
            entry(
                record_id=RECORD_A,
                disposition=(
                    GraphRecordDisposition.INCLUDED_CONFIRMED
                    if graph.edges[0].certainty is GraphCertainty.CONFIRMED
                    else GraphRecordDisposition.INCLUDED_UNCERTAIN
                ),
                graph_edge_id=graph.edges[0].edge_id,
            ),
        ),
    )


@pytest.mark.parametrize("disposition", list(GraphRecordDisposition))
def test_each_disposition_is_representable(
    disposition: GraphRecordDisposition,
) -> None:
    edge_id = (
        None
        if disposition is GraphRecordDisposition.UNRESOLVED
        else EDGE_A
    )
    value = entry(disposition=disposition, graph_edge_id=edge_id)

    assert value.disposition is disposition


@pytest.mark.parametrize(
    "disposition",
    [
        GraphRecordDisposition.INCLUDED_CONFIRMED,
        GraphRecordDisposition.INCLUDED_UNCERTAIN,
    ],
)
def test_included_record_requires_graph_edge(
    disposition: GraphRecordDisposition,
) -> None:
    with pytest.raises(GraphBuildReportValidationError, match="graph_edge_id"):
        entry(disposition=disposition, graph_edge_id=None)


def test_unresolved_record_forbids_graph_edge() -> None:
    with pytest.raises(GraphBuildReportValidationError, match="graph_edge_id"):
        entry(
            disposition=GraphRecordDisposition.UNRESOLVED,
            graph_edge_id=EDGE_A,
        )


@pytest.mark.parametrize("reason", ["", " "])
def test_every_disposition_requires_plain_reason(reason: str) -> None:
    with pytest.raises(GraphBuildReportValidationError, match="reason"):
        entry(reason=reason)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("record_id", "record-1"),
        ("graph_edge_id", "edge-1"),
    ],
)
def test_entry_requires_canonical_identities(field: str, value: str) -> None:
    values = {
        "record_id": RECORD_A,
        "graph_edge_id": EDGE_A,
    }
    values[field] = value

    with pytest.raises(GraphBuildReportValidationError, match=field):
        entry(**values)


def test_report_sorts_entries_by_record_id() -> None:
    value = report(
        entries=(
            entry(record_id=RECORD_C),
            entry(record_id=RECORD_A),
            entry(record_id=RECORD_B),
        )
    )

    assert tuple(item.record_id for item in value.entries) == (
        RECORD_A,
        RECORD_B,
        RECORD_C,
    )


def test_report_rejects_duplicate_record_accounting() -> None:
    with pytest.raises(GraphBuildReportValidationError, match="duplicate"):
        report(entries=(entry(), entry()))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("canonical_record_stream_sha256", "not-a-digest"),
        ("job_graph_sha256", "not-a-digest"),
    ],
)
def test_report_requires_artifact_digests(field: str, value: str) -> None:
    values = {field: value}
    valid = report()
    data = {
        name: getattr(valid, name)
        for name in valid.__dataclass_fields__
        if name not in values
    }

    with pytest.raises(GraphBuildReportValidationError, match=field):
        GraphBuildReport(**data, **values)


def test_accounting_accepts_exact_expected_record_set() -> None:
    value = report()

    validate_graph_build_accounting(
        value,
        expected_runtime_relationship_record_ids=(
            RECORD_C,
            RECORD_A,
            RECORD_B,
        ),
    )


def test_accounting_rejects_silently_missing_record() -> None:
    with pytest.raises(GraphBuildReportValidationError, match="missing"):
        validate_graph_build_accounting(
            report(entries=(entry(),)),
            expected_runtime_relationship_record_ids=(RECORD_A, RECORD_B),
        )


def test_accounting_rejects_unexpected_record() -> None:
    with pytest.raises(GraphBuildReportValidationError, match="unexpected"):
        validate_graph_build_accounting(
            report(entries=(entry(), entry(record_id=RECORD_B))),
            expected_runtime_relationship_record_ids=(RECORD_A,),
        )


def test_expected_record_set_must_be_unique_and_canonical() -> None:
    with pytest.raises(GraphBuildReportValidationError, match="unique"):
        validate_graph_build_accounting(
            report(entries=(entry(),)),
            expected_runtime_relationship_record_ids=(RECORD_A, RECORD_A),
        )
    with pytest.raises(GraphBuildReportValidationError, match="canonical"):
        validate_graph_build_accounting(
            report(entries=(entry(),)),
            expected_runtime_relationship_record_ids=("record-1",),
        )


def test_report_has_no_contract_or_trace_quality_decision() -> None:
    value = report()

    assert not hasattr(value, "contract_decision")
    assert not hasattr(value, "trace_quality")


def test_report_and_entries_are_immutable() -> None:
    value = report()

    with pytest.raises(FrozenInstanceError):
        value.run_id = "changed"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        value.entries[0].reason = "changed"  # type: ignore[misc]


@pytest.mark.parametrize(
    "certainty",
    [GraphCertainty.CONFIRMED, GraphCertainty.UNCERTAIN],
)
def test_build_outputs_accept_matching_edge_and_record_support(
    certainty: GraphCertainty,
) -> None:
    graph = runtime_graph(certainty=certainty)

    validate_graph_build_outputs(
        report_for_graph(graph),
        graph,
        actual_job_graph_sha256=GRAPH_SHA,
        expected_runtime_relationship_record_ids=(RECORD_A,),
    )


def test_build_outputs_reject_missing_edge() -> None:
    graph = runtime_graph()
    value = report_for_graph(graph)
    value = GraphBuildReport(
        run_id=value.run_id,
        graph_builder=value.graph_builder,
        evidence_policy=value.evidence_policy,
        canonical_record_stream_sha256=value.canonical_record_stream_sha256,
        job_graph_sha256=value.job_graph_sha256,
        entries=(entry(graph_edge_id=EDGE_B),),
    )

    with pytest.raises(GraphBuildReportValidationError, match="missing graph edge"):
        validate_graph_build_outputs(
            value,
            graph,
            actual_job_graph_sha256=GRAPH_SHA,
            expected_runtime_relationship_record_ids=(RECORD_A,),
        )


def test_build_outputs_reject_certainty_mismatch() -> None:
    graph = runtime_graph(certainty=GraphCertainty.UNCERTAIN)
    value = report_for_graph(graph)
    mismatched = GraphBuildReport(
        run_id=value.run_id,
        graph_builder=value.graph_builder,
        evidence_policy=value.evidence_policy,
        canonical_record_stream_sha256=value.canonical_record_stream_sha256,
        job_graph_sha256=value.job_graph_sha256,
        entries=(
            entry(
                disposition=GraphRecordDisposition.INCLUDED_CONFIRMED,
                graph_edge_id=graph.edges[0].edge_id,
            ),
        ),
    )

    with pytest.raises(GraphBuildReportValidationError, match="certainty"):
        validate_graph_build_outputs(
            mismatched,
            graph,
            actual_job_graph_sha256=GRAPH_SHA,
            expected_runtime_relationship_record_ids=(RECORD_A,),
        )


def test_build_outputs_require_record_in_edge_support() -> None:
    graph = runtime_graph(supporting_record_id=RECORD_B)
    value = report_for_graph(graph)
    value = GraphBuildReport(
        run_id=value.run_id,
        graph_builder=value.graph_builder,
        evidence_policy=value.evidence_policy,
        canonical_record_stream_sha256=value.canonical_record_stream_sha256,
        job_graph_sha256=value.job_graph_sha256,
        entries=(entry(graph_edge_id=graph.edges[0].edge_id),),
    )

    with pytest.raises(GraphBuildReportValidationError, match="support"):
        validate_graph_build_outputs(
            value,
            graph,
            actual_job_graph_sha256=GRAPH_SHA,
            expected_runtime_relationship_record_ids=(RECORD_A,),
        )


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ("run_id", "run_id"),
        ("graph_builder", "graph_builder"),
        ("stream", "canonical-record-stream"),
        ("digest", "job-graph digest"),
    ],
)
def test_build_outputs_require_matching_artifact_identity(
    changed: str, message: str
) -> None:
    graph = runtime_graph()
    value = report_for_graph(graph)
    if changed == "run_id":
        value = GraphBuildReport(
            run_id="other-run",
            graph_builder=value.graph_builder,
            evidence_policy=value.evidence_policy,
            canonical_record_stream_sha256=value.canonical_record_stream_sha256,
            job_graph_sha256=value.job_graph_sha256,
            entries=value.entries,
        )
    elif changed == "graph_builder":
        value = GraphBuildReport(
            run_id=value.run_id,
            graph_builder=VersionedReference("other-builder", "0.1"),
            evidence_policy=value.evidence_policy,
            canonical_record_stream_sha256=value.canonical_record_stream_sha256,
            job_graph_sha256=value.job_graph_sha256,
            entries=value.entries,
        )
    elif changed == "stream":
        value = GraphBuildReport(
            run_id=value.run_id,
            graph_builder=value.graph_builder,
            evidence_policy=value.evidence_policy,
            canonical_record_stream_sha256="9" * 64,
            job_graph_sha256=value.job_graph_sha256,
            entries=value.entries,
        )

    with pytest.raises(GraphBuildReportValidationError, match=message):
        validate_graph_build_outputs(
            value,
            graph,
            actual_job_graph_sha256=("9" * 64 if changed == "digest" else GRAPH_SHA),
            expected_runtime_relationship_record_ids=(RECORD_A,),
        )
