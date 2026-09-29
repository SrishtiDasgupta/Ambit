"""Deterministic JSON persistence for complete AMBIT job graphs."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Type, TypeVar

from src.ambit.schemas.job_graph import (
    JOB_GRAPH_SCHEMA_V01,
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


EnumValue = TypeVar("EnumValue")


class JobGraphAlreadyExistsError(FileExistsError):
    """Raised when immutable graph publication would overwrite a path."""


class JobGraphDecodeError(ValueError):
    """Raised when JSON cannot be decoded as an exact supported job graph."""


_GRAPH_FIELDS = {
    "schema_version",
    "run_id",
    "graph_builder",
    "run_plan_sha256",
    "canonical_record_stream_sha256",
    "vertices",
    "edges",
}
_VERTEX_FIELDS = {
    "vertex_id",
    "vertex_type",
    "canonical_identity",
    "certainty",
    "uncertainty_reason",
    "derivation_rule",
    "support_references",
}
_EDGE_FIELDS = {
    "edge_id",
    "source_vertex_id",
    "relationship",
    "target_vertex_id",
    "certainty",
    "uncertainty_reason",
    "derivation_rule",
    "support_references",
}
_SUPPORT_FIELDS = {"source", "source_identity", "locator"}


def _exact_fields(
    data: Mapping[str, Any], expected: set[str], context: str
) -> None:
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise JobGraphDecodeError(
            f"{context} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise JobGraphDecodeError(
            f"{context} has unexpected fields: {', '.join(sorted(unexpected))}"
        )


def _mapping(value: Any, context: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise JobGraphDecodeError(f"{context} must be an object")
    return value


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise JobGraphDecodeError(f"{context} must be an array")
    return value


def _enum(enum_type: Type[EnumValue], value: Any, field_name: str) -> EnumValue:
    try:
        return enum_type(value)
    except (TypeError, ValueError) as exc:
        raise JobGraphDecodeError(f"invalid {field_name}: {value!r}") from exc


def _support_to_data(value: GraphSupportReference) -> dict[str, Any]:
    return {
        "source": value.source.value,
        "source_identity": value.source_identity,
        "locator": value.locator,
    }


def _support_from_data(value: Any) -> GraphSupportReference:
    data = _mapping(value, "support reference")
    _exact_fields(data, _SUPPORT_FIELDS, "support reference")
    return GraphSupportReference(
        source=_enum(GraphSupportSource, data["source"], "support source"),
        source_identity=data["source_identity"],
        locator=data["locator"],
    )


def _vertex_to_data(value: GraphVertex) -> dict[str, Any]:
    return {
        "vertex_id": value.vertex_id,
        "vertex_type": value.vertex_type.value,
        "canonical_identity": value.canonical_identity,
        "certainty": value.certainty.value,
        "uncertainty_reason": value.uncertainty_reason,
        "derivation_rule": value.derivation_rule,
        "support_references": [
            _support_to_data(item) for item in value.support_references
        ],
    }


def _vertex_from_data(value: Any) -> GraphVertex:
    data = _mapping(value, "vertex")
    _exact_fields(data, _VERTEX_FIELDS, "vertex")
    return GraphVertex(
        vertex_id=data["vertex_id"],
        vertex_type=_enum(GraphVertexType, data["vertex_type"], "vertex_type"),
        canonical_identity=data["canonical_identity"],
        certainty=_enum(GraphCertainty, data["certainty"], "certainty"),
        uncertainty_reason=data["uncertainty_reason"],
        derivation_rule=data["derivation_rule"],
        support_references=tuple(
            _support_from_data(item)
            for item in _list(data["support_references"], "support_references")
        ),
    )


def _edge_to_data(value: GraphEdge) -> dict[str, Any]:
    return {
        "edge_id": value.edge_id,
        "source_vertex_id": value.source_vertex_id,
        "relationship": value.relationship.value,
        "target_vertex_id": value.target_vertex_id,
        "certainty": value.certainty.value,
        "uncertainty_reason": value.uncertainty_reason,
        "derivation_rule": value.derivation_rule,
        "support_references": [
            _support_to_data(item) for item in value.support_references
        ],
    }


def _edge_from_data(value: Any) -> GraphEdge:
    data = _mapping(value, "edge")
    _exact_fields(data, _EDGE_FIELDS, "edge")
    return GraphEdge(
        edge_id=data["edge_id"],
        source_vertex_id=data["source_vertex_id"],
        relationship=_enum(
            GraphRelationship, data["relationship"], "relationship"
        ),
        target_vertex_id=data["target_vertex_id"],
        certainty=_enum(GraphCertainty, data["certainty"], "certainty"),
        uncertainty_reason=data["uncertainty_reason"],
        derivation_rule=data["derivation_rule"],
        support_references=tuple(
            _support_from_data(item)
            for item in _list(data["support_references"], "support_references")
        ),
    )


def _graph_to_data(value: JobGraph) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "graph_builder": {
            "identifier": value.graph_builder.identifier,
            "version": value.graph_builder.version,
        },
        "run_plan_sha256": value.run_plan_sha256,
        "canonical_record_stream_sha256": (
            value.canonical_record_stream_sha256
        ),
        "vertices": [_vertex_to_data(item) for item in value.vertices],
        "edges": [_edge_to_data(item) for item in value.edges],
    }


def _graph_from_data(value: Any) -> JobGraph:
    data = _mapping(value, "job graph root")
    _exact_fields(data, _GRAPH_FIELDS, "job graph")
    if data["schema_version"] != JOB_GRAPH_SCHEMA_V01:
        raise JobGraphDecodeError(
            f"unsupported schema_version: {data['schema_version']!r}"
        )
    builder = _mapping(data["graph_builder"], "graph_builder")
    _exact_fields(builder, {"identifier", "version"}, "graph_builder")
    return JobGraph(
        schema_version=data["schema_version"],
        run_id=data["run_id"],
        graph_builder=VersionedReference(
            builder["identifier"], builder["version"]
        ),
        run_plan_sha256=data["run_plan_sha256"],
        canonical_record_stream_sha256=data[
            "canonical_record_stream_sha256"
        ],
        vertices=tuple(
            _vertex_from_data(item)
            for item in _list(data["vertices"], "vertices")
        ),
        edges=tuple(
            _edge_from_data(item) for item in _list(data["edges"], "edges")
        ),
    )


def encode_job_graph(graph: JobGraph) -> bytes:
    """Return the exact canonical bytes used to persist one job graph."""

    if not isinstance(graph, JobGraph):
        raise TypeError("graph must be a JobGraph")
    return (
        json.dumps(
            _graph_to_data(graph),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def write_job_graph(path: Path, graph: JobGraph) -> None:
    """Atomically publish a new deterministic graph without overwriting."""

    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = encode_job_graph(graph)

    fd, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise JobGraphAlreadyExistsError(str(destination)) from exc
    finally:
        temporary.unlink(missing_ok=True)


def read_job_graph(path: Path) -> JobGraph:
    """Read and fully revalidate one versioned job-graph artifact."""

    try:
        text = Path(path).read_text(encoding="utf-8")
        decoded = json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise JobGraphDecodeError(f"invalid JSON in {path}") from exc
    try:
        return _graph_from_data(decoded)
    except JobGraphDecodeError:
        raise
    except (KeyError, TypeError, ValueError, JobGraphValidationError) as exc:
        raise JobGraphDecodeError(f"job graph violates its schema: {exc}") from exc
