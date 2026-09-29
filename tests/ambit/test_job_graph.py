from __future__ import annotations

from dataclasses import FrozenInstanceError, replace

import pytest

from src.ambit.identifiers import graph_edge_id, graph_vertex_id
from src.ambit.schemas.job_graph import (
    GraphCertainty,
    GraphEdge,
    GraphRelationship,
    GraphSupportReference,
    GraphSupportSource,
    GraphVertex,
    GraphVertexType,
    JobGraph,
    JobGraphValidationError,
)
from src.ambit.schemas.run_artifacts import VersionedReference


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
PLAN_SHA = "a" * 64
STREAM_SHA = "b" * 64
RECORD_A = "record-sha256:" + "a" * 64
RECORD_B = "record-sha256:" + "b" * 64
BUILDER = VersionedReference("job-graph-builder", "0.1")


def plan_support(locator: str = "/run_id") -> GraphSupportReference:
    return GraphSupportReference(
        source=GraphSupportSource.RUN_PLAN,
        source_identity=PLAN_SHA,
        locator=locator,
    )


def record_support(record_id: str = RECORD_A) -> GraphSupportReference:
    return GraphSupportReference(
        source=GraphSupportSource.CANONICAL_RECORD,
        source_identity=record_id,
        locator=None,
    )


def builder_identity() -> str:
    return f"{BUILDER.identifier}@{BUILDER.version}"


def vertex(
    vertex_type: GraphVertexType,
    canonical_identity: str,
    *,
    supports: tuple[GraphSupportReference, ...] = (record_support(),),
    certainty: GraphCertainty = GraphCertainty.CONFIRMED,
    uncertainty_reason: str | None = None,
    derivation_rule: str = "observed-object",
) -> GraphVertex:
    vertex_id = graph_vertex_id(
        run_id=RUN_ID,
        vertex_type=vertex_type.value,
        canonical_identity=canonical_identity,
        graph_builder_version=builder_identity(),
        certainty=certainty.value,
        derivation_rule=derivation_rule,
        support_references=tuple(item.identity_token for item in supports),
    )
    return GraphVertex(
        vertex_id=vertex_id,
        vertex_type=vertex_type,
        canonical_identity=canonical_identity,
        certainty=certainty,
        uncertainty_reason=uncertainty_reason,
        derivation_rule=derivation_rule,
        support_references=supports,
    )


def run_vertex() -> GraphVertex:
    return vertex(
        GraphVertexType.RUN,
        RUN_ID,
        supports=(plan_support(),),
        derivation_rule="run-from-plan",
    )


def edge(
    source: GraphVertex,
    relationship: GraphRelationship,
    target: GraphVertex,
    *,
    supports: tuple[GraphSupportReference, ...] = (record_support(RECORD_B),),
    certainty: GraphCertainty = GraphCertainty.CONFIRMED,
    uncertainty_reason: str | None = None,
    derivation_rule: str = "observed-relationship",
) -> GraphEdge:
    edge_id = graph_edge_id(
        run_id=RUN_ID,
        source_vertex_id=source.vertex_id,
        relationship=relationship.value,
        target_vertex_id=target.vertex_id,
        graph_builder_version=builder_identity(),
        certainty=certainty.value,
        derivation_rule=derivation_rule,
        support_references=tuple(item.identity_token for item in supports),
    )
    return GraphEdge(
        edge_id=edge_id,
        source_vertex_id=source.vertex_id,
        relationship=relationship,
        target_vertex_id=target.vertex_id,
        certainty=certainty,
        uncertainty_reason=uncertainty_reason,
        derivation_rule=derivation_rule,
        support_references=supports,
    )


def minimal_graph(**changes: object) -> JobGraph:
    run = run_vertex()
    controller = vertex(GraphVertexType.CONTROLLER, "controller:C1")
    values = {
        "run_id": RUN_ID,
        "graph_builder": BUILDER,
        "run_plan_sha256": PLAN_SHA,
        "canonical_record_stream_sha256": STREAM_SHA,
        "vertices": (controller, run),
        "edges": (
            edge(run, GraphRelationship.CONTAINS, controller),
        ),
    }
    values.update(changes)
    return JobGraph(**values)


def test_plan_support_requires_digest_and_exact_locator() -> None:
    assert plan_support().identity_token == f"run-plan:{PLAN_SHA}:/run_id"

    with pytest.raises(JobGraphValidationError, match="source_identity"):
        GraphSupportReference(GraphSupportSource.RUN_PLAN, "not-a-digest", "/run_id")
    with pytest.raises(JobGraphValidationError, match="locator"):
        GraphSupportReference(GraphSupportSource.RUN_PLAN, PLAN_SHA, None)


def test_record_support_requires_record_identity_and_forbids_locator() -> None:
    assert record_support().identity_token == f"record:{RECORD_A}"

    with pytest.raises(JobGraphValidationError, match="source_identity"):
        GraphSupportReference(GraphSupportSource.CANONICAL_RECORD, "record-1", None)
    with pytest.raises(JobGraphValidationError, match="locator"):
        GraphSupportReference(
            GraphSupportSource.CANONICAL_RECORD, RECORD_A, "/payload"
        )


@pytest.mark.parametrize("vertex_type", list(GraphVertexType))
def test_each_initial_vertex_type_is_representable(
    vertex_type: GraphVertexType,
) -> None:
    if vertex_type is GraphVertexType.RUN:
        value = run_vertex()
    else:
        value = vertex(vertex_type, f"{vertex_type.value}:example")
    assert value.vertex_type is vertex_type


def test_run_vertex_requires_plan_support() -> None:
    with pytest.raises(JobGraphValidationError, match="run-plan"):
        vertex(GraphVertexType.RUN, RUN_ID)


def test_runtime_vertex_requires_canonical_record_support() -> None:
    with pytest.raises(JobGraphValidationError, match="canonical-record"):
        vertex(
            GraphVertexType.CONTROLLER,
            "controller:C1",
            supports=(plan_support("/controller"),),
        )


def test_vertex_requires_correct_deterministic_identity() -> None:
    valid = vertex(GraphVertexType.SLURM_JOB, "slurm-job:cluster-a:4182")
    invalid = replace(valid, vertex_id="vertex-sha256:" + "f" * 64)
    with pytest.raises(JobGraphValidationError, match="vertex_id"):
        minimal_graph(vertices=(run_vertex(), invalid), edges=())


def test_edge_requires_correct_deterministic_identity() -> None:
    graph = minimal_graph()
    invalid = replace(graph.edges[0], edge_id="edge-sha256:" + "f" * 64)
    with pytest.raises(JobGraphValidationError, match="edge_id"):
        minimal_graph(vertices=graph.vertices, edges=(invalid,))


def test_confirmed_item_forbids_uncertainty_reason() -> None:
    with pytest.raises(JobGraphValidationError, match="uncertainty_reason"):
        vertex(
            GraphVertexType.SLURM_JOB,
            "slurm-job:cluster-a:4182",
            uncertainty_reason="should not be here",
        )


def test_uncertain_item_requires_reason_and_has_no_numeric_score() -> None:
    with pytest.raises(JobGraphValidationError, match="uncertainty_reason"):
        vertex(
            GraphVertexType.SLURM_JOB,
            "slurm-job:cluster-a:4182",
            certainty=GraphCertainty.UNCERTAIN,
        )
    value = vertex(
        GraphVertexType.SLURM_JOB,
        "slurm-job:cluster-a:4182",
        certainty=GraphCertainty.UNCERTAIN,
        uncertainty_reason="binding relationship could not be confirmed",
    )
    assert not hasattr(value, "confidence")
    assert not hasattr(value, "confidence_score")


@pytest.mark.parametrize(
    ("source_type", "relationship", "target_type"),
    [
        (GraphVertexType.RUN, GraphRelationship.CONTAINS, GraphVertexType.CONTROLLER),
        (GraphVertexType.CONTROLLER, GraphRelationship.SUBMITTED, GraphVertexType.SLURM_JOB),
        (GraphVertexType.CONTROLLER, GraphRelationship.SUBMITTED_TO, GraphVertexType.SCHEDULER),
        (GraphVertexType.SLURM_JOB, GraphRelationship.SCHEDULED_ON, GraphVertexType.COMPUTE_NODE),
        (GraphVertexType.SLURM_JOB, GraphRelationship.LAUNCHED, GraphVertexType.CONTAINER),
        (GraphVertexType.SLURM_JOB, GraphRelationship.LAUNCHED, GraphVertexType.PROCESS),
        (GraphVertexType.CONTAINER, GraphRelationship.LAUNCHED, GraphVertexType.PROCESS),
        (GraphVertexType.CONTAINER, GraphRelationship.USED_IMAGE, GraphVertexType.CONTAINER_IMAGE),
        (GraphVertexType.PROCESS, GraphRelationship.EXECUTED, GraphVertexType.EXECUTABLE),
        (GraphVertexType.PROCESS, GraphRelationship.READ_CONTENT, GraphVertexType.FILE),
        (GraphVertexType.CONTROLLER, GraphRelationship.READ_CONTENT, GraphVertexType.FILE),
        (GraphVertexType.PROCESS, GraphRelationship.CREATED, GraphVertexType.FILE),
        (GraphVertexType.PROCESS, GraphRelationship.WROTE_CONTENT, GraphVertexType.FILE),
        (GraphVertexType.SLURM_JOB, GraphRelationship.PRODUCED, GraphVertexType.FILE),
    ],
)
def test_initial_relationship_endpoint_pairs_are_valid(
    source_type: GraphVertexType,
    relationship: GraphRelationship,
    target_type: GraphVertexType,
) -> None:
    source = run_vertex() if source_type is GraphVertexType.RUN else vertex(source_type, f"{source_type.value}:source")
    target = vertex(target_type, f"{target_type.value}:target")
    candidate = edge(source, relationship, target)

    graph = minimal_graph(
        vertices=(run_vertex(), source, target)
        if source_type is not GraphVertexType.RUN
        else (source, target),
        edges=(candidate,),
    )
    assert graph.edges[0].relationship is relationship


def test_incompatible_relationship_endpoints_are_rejected() -> None:
    process = vertex(GraphVertexType.PROCESS, "process:P1")
    scheduler = vertex(GraphVertexType.SCHEDULER, "scheduler:cluster-a")

    with pytest.raises(JobGraphValidationError, match="not valid"):
        minimal_graph(
            vertices=(run_vertex(), process, scheduler),
            edges=(edge(process, GraphRelationship.READ_CONTENT, scheduler),),
        )


def test_edge_requires_canonical_record_support() -> None:
    run = run_vertex()
    controller = vertex(GraphVertexType.CONTROLLER, "controller:C1")
    with pytest.raises(JobGraphValidationError, match="canonical-record"):
        edge(
            run,
            GraphRelationship.CONTAINS,
            controller,
            supports=(plan_support(),),
        )


def test_self_edge_is_rejected() -> None:
    controller = vertex(GraphVertexType.CONTROLLER, "controller:C1")
    with pytest.raises(JobGraphValidationError, match="self-edge"):
        edge(controller, GraphRelationship.CONTAINS, controller)


def test_graph_requires_exactly_one_run_vertex_matching_run_id() -> None:
    controller = vertex(GraphVertexType.CONTROLLER, "controller:C1")
    with pytest.raises(JobGraphValidationError, match="exactly one run"):
        minimal_graph(vertices=(controller,), edges=())

    wrong_run = vertex(
        GraphVertexType.RUN,
        "different-run",
        supports=(plan_support(),),
        derivation_rule="run-from-plan",
    )
    with pytest.raises(JobGraphValidationError, match="run_id"):
        minimal_graph(vertices=(wrong_run,), edges=())


def test_graph_rejects_dangling_edge() -> None:
    run = run_vertex()
    controller = vertex(GraphVertexType.CONTROLLER, "controller:C1")
    relationship = edge(run, GraphRelationship.CONTAINS, controller)

    with pytest.raises(JobGraphValidationError, match="dangling"):
        minimal_graph(vertices=(run,), edges=(relationship,))


def test_graph_rejects_duplicate_vertex_and_edge_identities() -> None:
    graph = minimal_graph()
    with pytest.raises(JobGraphValidationError, match="duplicate vertex_id"):
        minimal_graph(vertices=(graph.vertices[0], graph.vertices[0], run_vertex()), edges=())
    with pytest.raises(JobGraphValidationError, match="duplicate edge_id"):
        minimal_graph(edges=(graph.edges[0], graph.edges[0]))


def test_graph_rejects_duplicate_logical_vertex() -> None:
    first = vertex(GraphVertexType.FILE, "file:/run/input.csv")
    second = vertex(
        GraphVertexType.FILE,
        "file:/run/input.csv",
        supports=(record_support(RECORD_B),),
        derivation_rule="other-rule",
    )
    with pytest.raises(JobGraphValidationError, match="duplicate logical"):
        minimal_graph(vertices=(run_vertex(), first, second), edges=())


def test_confirmed_edge_cannot_depend_on_uncertain_vertex() -> None:
    run = run_vertex()
    controller = vertex(
        GraphVertexType.CONTROLLER,
        "controller:C1",
        certainty=GraphCertainty.UNCERTAIN,
        uncertainty_reason="identity ambiguous",
    )
    relationship = edge(run, GraphRelationship.CONTAINS, controller)

    with pytest.raises(JobGraphValidationError, match="confirmed edge"):
        minimal_graph(vertices=(run, controller), edges=(relationship,))


def test_graph_digests_must_be_lowercase_sha256() -> None:
    with pytest.raises(JobGraphValidationError, match="run_plan_sha256"):
        minimal_graph(run_plan_sha256="not-a-digest")
    with pytest.raises(JobGraphValidationError, match="canonical_record_stream_sha256"):
        minimal_graph(canonical_record_stream_sha256="not-a-digest")


def test_plan_support_must_match_graph_plan_digest() -> None:
    other_support = GraphSupportReference(
        GraphSupportSource.RUN_PLAN, "c" * 64, "/run_id"
    )
    run = vertex(
        GraphVertexType.RUN,
        RUN_ID,
        supports=(other_support,),
        derivation_rule="run-from-plan",
    )
    with pytest.raises(JobGraphValidationError, match="run-plan digest"):
        minimal_graph(vertices=(run,), edges=())


def test_runtime_item_plan_support_must_match_graph_plan_digest() -> None:
    other_plan = GraphSupportReference(
        GraphSupportSource.RUN_PLAN, "c" * 64, "/inputs/task_input"
    )
    file_vertex = vertex(
        GraphVertexType.FILE,
        "file:/run/input.csv",
        supports=(record_support(), other_plan),
    )
    with pytest.raises(JobGraphValidationError, match="run-plan digest"):
        minimal_graph(vertices=(run_vertex(), file_vertex), edges=())


def test_graph_rejects_duplicate_logical_edge() -> None:
    graph = minimal_graph()
    original = graph.edges[0]
    duplicate = edge(
        next(item for item in graph.vertices if item.vertex_type is GraphVertexType.RUN),
        GraphRelationship.CONTAINS,
        next(
            item
            for item in graph.vertices
            if item.vertex_type is GraphVertexType.CONTROLLER
        ),
        supports=(record_support(),),
        derivation_rule="different-derivation",
    )
    assert duplicate.edge_id != original.edge_id

    with pytest.raises(JobGraphValidationError, match="duplicate logical edge"):
        minimal_graph(vertices=graph.vertices, edges=(original, duplicate))


def test_graph_collections_are_deterministically_sorted() -> None:
    graph = minimal_graph()
    assert graph.vertices == tuple(sorted(graph.vertices, key=lambda item: item.vertex_id))
    assert graph.edges == tuple(sorted(graph.edges, key=lambda item: item.edge_id))


def test_graph_is_immutable() -> None:
    graph = minimal_graph()
    with pytest.raises(FrozenInstanceError):
        graph.run_id = "changed"  # type: ignore[misc]
