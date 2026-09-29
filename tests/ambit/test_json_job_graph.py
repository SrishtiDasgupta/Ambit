from __future__ import annotations

import json
from pathlib import Path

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
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.storage.json_job_graph import (
    JobGraphAlreadyExistsError,
    JobGraphDecodeError,
    encode_job_graph,
    read_job_graph,
    write_job_graph,
)


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
PLAN_SHA = "a" * 64
STREAM_SHA = "b" * 64
RECORD_A = "record-sha256:" + "a" * 64
RECORD_B = "record-sha256:" + "b" * 64
BUILDER = VersionedReference("job-graph-builder", "0.1")


def builder_identity() -> str:
    return f"{BUILDER.identifier}@{BUILDER.version}"


def plan_support() -> GraphSupportReference:
    return GraphSupportReference(
        GraphSupportSource.RUN_PLAN, PLAN_SHA, "/run_id"
    )


def record_support(record_id: str) -> GraphSupportReference:
    return GraphSupportReference(
        GraphSupportSource.CANONICAL_RECORD, record_id, None
    )


def vertex(
    vertex_type: GraphVertexType,
    canonical_identity: str,
    supports: tuple[GraphSupportReference, ...],
    *,
    derivation_rule: str,
    certainty: GraphCertainty = GraphCertainty.CONFIRMED,
    uncertainty_reason: str | None = None,
) -> GraphVertex:
    identity = graph_vertex_id(
        run_id=RUN_ID,
        vertex_type=vertex_type.value,
        canonical_identity=canonical_identity,
        graph_builder_version=builder_identity(),
        certainty=certainty.value,
        derivation_rule=derivation_rule,
        support_references=tuple(item.identity_token for item in supports),
    )
    return GraphVertex(
        vertex_id=identity,
        vertex_type=vertex_type,
        canonical_identity=canonical_identity,
        certainty=certainty,
        uncertainty_reason=uncertainty_reason,
        derivation_rule=derivation_rule,
        support_references=supports,
    )


def edge(
    source: GraphVertex,
    relationship: GraphRelationship,
    target: GraphVertex,
    supports: tuple[GraphSupportReference, ...],
    *,
    derivation_rule: str,
    certainty: GraphCertainty = GraphCertainty.CONFIRMED,
    uncertainty_reason: str | None = None,
) -> GraphEdge:
    identity = graph_edge_id(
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
        edge_id=identity,
        source_vertex_id=source.vertex_id,
        relationship=relationship,
        target_vertex_id=target.vertex_id,
        certainty=certainty,
        uncertainty_reason=uncertainty_reason,
        derivation_rule=derivation_rule,
        support_references=supports,
    )


def graph() -> JobGraph:
    run = vertex(
        GraphVertexType.RUN,
        RUN_ID,
        (plan_support(),),
        derivation_rule="run-from-plan",
    )
    controller = vertex(
        GraphVertexType.CONTROLLER,
        "controller:C1",
        (record_support(RECORD_A),),
        derivation_rule="controller-operation",
    )
    containment = edge(
        run,
        GraphRelationship.CONTAINS,
        controller,
        (record_support(RECORD_B),),
        derivation_rule="controller-belongs-to-run",
    )
    return JobGraph(
        run_id=RUN_ID,
        graph_builder=BUILDER,
        run_plan_sha256=PLAN_SHA,
        canonical_record_stream_sha256=STREAM_SHA,
        # Deliberately reverse canonical order where possible. The schema owns order.
        vertices=(controller, run),
        edges=(containment,),
    )


def test_job_graph_round_trip_preserves_exact_types(tmp_path: Path) -> None:
    path = tmp_path / "job-graph.json"
    expected = graph()

    write_job_graph(path, expected)

    actual = read_job_graph(path)
    assert actual == expected
    assert all(type(item) is GraphVertex for item in actual.vertices)
    assert all(type(item) is GraphEdge for item in actual.edges)


def test_encoding_has_exact_top_level_shape_and_explicit_null(tmp_path: Path) -> None:
    path = tmp_path / "job-graph.json"
    write_job_graph(path, graph())
    decoded = json.loads(path.read_text(encoding="utf-8"))

    assert set(decoded) == {
        "schema_version",
        "run_id",
        "graph_builder",
        "run_plan_sha256",
        "canonical_record_stream_sha256",
        "vertices",
        "edges",
    }
    assert decoded["vertices"][0]["uncertainty_reason"] is None
    assert decoded["edges"][0]["uncertainty_reason"] is None


def test_json_bytes_are_canonical(tmp_path: Path) -> None:
    path = tmp_path / "job-graph.json"
    write_job_graph(path, graph())
    payload = path.read_bytes()

    assert payload.endswith(b"\n")
    assert b" " not in payload


def test_in_memory_encoder_matches_persisted_canonical_bytes(
    tmp_path: Path,
) -> None:
    path = tmp_path / "job-graph.json"
    value = graph()

    write_job_graph(path, value)

    assert encode_job_graph(value) == path.read_bytes()


def test_identical_graphs_produce_identical_bytes(tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"

    write_job_graph(first, graph())
    write_job_graph(second, graph())

    assert first.read_bytes() == second.read_bytes()


def test_writer_never_overwrites_existing_graph(tmp_path: Path) -> None:
    path = tmp_path / "job-graph.json"
    path.write_text("original", encoding="utf-8")

    with pytest.raises(JobGraphAlreadyExistsError):
        write_job_graph(path, graph())

    assert path.read_text(encoding="utf-8") == "original"


def test_writer_requires_existing_parent(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "job-graph.json"

    with pytest.raises(FileNotFoundError):
        write_job_graph(path, graph())

    assert not path.parent.exists()


def rewrite(path: Path, mutate: object) -> None:
    source = path.parent / "source.json"
    write_job_graph(source, graph())
    data = json.loads(source.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda data: data.update({"extra": 1}), "unexpected fields"),
        (lambda data: data.pop("edges"), "missing fields"),
        (lambda data: data["graph_builder"].update({"extra": 1}), "unexpected fields"),
        (lambda data: data["vertices"][0].update({"extra": 1}), "unexpected fields"),
        (lambda data: data["edges"][0].update({"extra": 1}), "unexpected fields"),
        (lambda data: data.update({"schema_version": "ambit.job-graph/v9.9"}), "schema_version"),
        (lambda data: data["vertices"][0].update({"vertex_type": "gpu"}), "vertex_type"),
        (lambda data: data["edges"][0].update({"relationship": "guessed"}), "relationship"),
        (lambda data: data["vertices"][0].update({"certainty": "likely"}), "certainty"),
        (lambda data: data["vertices"][0].update({"vertex_id": "vertex-sha256:" + "f" * 64}), "vertex_id"),
    ],
)
def test_reader_rejects_invalid_or_unknown_content(
    tmp_path: Path, mutate: object, message: str
) -> None:
    path = tmp_path / "invalid.json"
    rewrite(path, mutate)

    with pytest.raises(JobGraphDecodeError, match=message):
        read_job_graph(path)


def test_reader_rejects_malformed_json(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(JobGraphDecodeError, match="invalid JSON"):
        read_job_graph(path)


def test_reader_rejects_nonobject_root(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    path.write_text("[]\n", encoding="utf-8")

    with pytest.raises(JobGraphDecodeError, match="root.*object"):
        read_job_graph(path)


def test_reader_rejects_invalid_utf8(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    path.write_bytes(b"\xff")

    with pytest.raises(JobGraphDecodeError, match="invalid JSON"):
        read_job_graph(path)


def test_reader_revalidates_cross_references(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    rewrite(
        path,
        lambda data: data["edges"][0].update(
            {"target_vertex_id": "vertex-sha256:" + "f" * 64}
        ),
    )

    with pytest.raises(JobGraphDecodeError, match="dangling|edge_id"):
        read_job_graph(path)
