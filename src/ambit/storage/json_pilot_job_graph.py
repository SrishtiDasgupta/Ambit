"""Canonical JSON for the deterministic pilot graph and build report."""

from __future__ import annotations

import json
from pathlib import Path

from ..pilot_job_graph_build import (
    PILOT_JOB_GRAPH_BUILD_REPORT_SCHEMA_V01,
    PILOT_JOB_GRAPH_SCHEMA_V01,
    PilotGraphBuildDisposition,
    PilotGraphBuildEntry,
    PilotGraphBuildSourceKind,
    PilotJobGraph,
    PilotJobGraphBuildError,
    PilotJobGraphBuildReport,
)
from ..pilot_job_graph_input import (
    PilotGraphRelationship,
    PilotGraphRelationshipAssertion,
    PilotGraphVertexAssertion,
    PilotGraphVertexType,
)
from ..schemas.run_artifacts import VersionedReference
from .json_pilot_job_graph_input import (
    _support,
    _supports,
)


class PilotJobGraphDecodeError(ValueError):
    pass


class PilotJobGraphBuildReportDecodeError(ValueError):
    pass


def _canonical(data: dict[str, object]) -> bytes:
    return (
        json.dumps(data, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _builder(value: VersionedReference) -> dict[str, str]:
    return {"identifier": value.identifier, "version": value.version}


def _assertion_data(
    vertices: tuple[PilotGraphVertexAssertion, ...],
    relationships: tuple[PilotGraphRelationshipAssertion, ...],
) -> tuple[list[object], list[object]]:
    return (
        [{
            "vertex_id": x.vertex_id,
            "vertex_type": x.vertex_type.value,
            "canonical_identity": x.canonical_identity,
            "support_references": [_support(s) for s in x.support_references],
        } for x in vertices],
        [{
            "relationship_id": x.relationship_id,
            "source_vertex_id": x.source_vertex_id,
            "relationship": x.relationship.value,
            "target_vertex_id": x.target_vertex_id,
            "support_references": [_support(s) for s in x.support_references],
        } for x in relationships],
    )


def encode_pilot_job_graph(value: PilotJobGraph) -> bytes:
    if not isinstance(value, PilotJobGraph):
        raise TypeError("value must be PilotJobGraph")
    vertices, relationships = _assertion_data(value.vertices, value.relationships)
    return _canonical({
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "step_id": value.step_id,
        "node_name": value.node_name,
        "graph_builder": _builder(value.graph_builder),
        "source_graph_input_sha256": value.source_graph_input_sha256,
        "vertices": vertices,
        "relationships": relationships,
    })


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def _reference(value: object) -> VersionedReference:
    item = _exact(value, {"identifier", "version"})
    return VersionedReference(item["identifier"], item["version"])


def decode_pilot_job_graph(payload: bytes) -> PilotJobGraph:
    try:
        data = _exact(json.loads(payload), {
            "schema_version", "run_id", "cluster_name", "job_id", "step_id",
            "node_name", "graph_builder", "source_graph_input_sha256", "vertices",
            "relationships",
        })
        if data["schema_version"] != PILOT_JOB_GRAPH_SCHEMA_V01:
            raise ValueError("schema")
        vertices = tuple(PilotGraphVertexAssertion(
            item["vertex_id"], PilotGraphVertexType(item["vertex_type"]),
            item["canonical_identity"], _supports(item["support_references"]),
        ) for raw in data["vertices"] for item in [_exact(raw, {
            "vertex_id", "vertex_type", "canonical_identity", "support_references",
        })])
        relationships = tuple(PilotGraphRelationshipAssertion(
            item["relationship_id"], item["source_vertex_id"],
            PilotGraphRelationship(item["relationship"]), item["target_vertex_id"],
            _supports(item["support_references"]),
        ) for raw in data["relationships"] for item in [_exact(raw, {
            "relationship_id", "source_vertex_id", "relationship",
            "target_vertex_id", "support_references",
        })])
        result = PilotJobGraph(
            data["run_id"], data["cluster_name"], data["job_id"], data["step_id"],
            data["node_name"], _reference(data["graph_builder"]),
            data["source_graph_input_sha256"], vertices,
            relationships, data["schema_version"],
        )
    except (
        KeyError, TypeError, ValueError, PilotJobGraphBuildError,
    ) as exc:
        raise PilotJobGraphDecodeError("pilot job graph is invalid") from exc
    if encode_pilot_job_graph(result) != payload:
        raise PilotJobGraphDecodeError("pilot job graph is not canonical")
    return result


def encode_pilot_job_graph_build_report(value: PilotJobGraphBuildReport) -> bytes:
    if not isinstance(value, PilotJobGraphBuildReport):
        raise TypeError("value must be PilotJobGraphBuildReport")
    return _canonical({
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "graph_builder": _builder(value.graph_builder),
        "source_graph_input_sha256": value.source_graph_input_sha256,
        "job_graph_sha256": value.job_graph_sha256,
        "entries": [{
            "source_kind": x.source_kind.value,
            "source_identity": x.source_identity,
            "disposition": x.disposition.value,
            "graph_identity": x.graph_identity,
            "reason": x.reason,
        } for x in value.entries],
    })


def decode_pilot_job_graph_build_report(payload: bytes) -> PilotJobGraphBuildReport:
    try:
        data = _exact(json.loads(payload), {
            "schema_version", "run_id", "graph_builder",
            "source_graph_input_sha256", "job_graph_sha256", "entries",
        })
        if data["schema_version"] != PILOT_JOB_GRAPH_BUILD_REPORT_SCHEMA_V01:
            raise ValueError("schema")
        entries = tuple(PilotGraphBuildEntry(
            PilotGraphBuildSourceKind(item["source_kind"]),
            item["source_identity"], PilotGraphBuildDisposition(item["disposition"]),
            item["graph_identity"], item["reason"],
        ) for raw in data["entries"] for item in [_exact(raw, {
            "source_kind", "source_identity", "disposition", "graph_identity", "reason",
        })])
        result = PilotJobGraphBuildReport(
            data["run_id"], _reference(data["graph_builder"]),
            data["source_graph_input_sha256"], data["job_graph_sha256"], entries,
            data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, PilotJobGraphBuildError) as exc:
        raise PilotJobGraphBuildReportDecodeError("build report is invalid") from exc
    if encode_pilot_job_graph_build_report(result) != payload:
        raise PilotJobGraphBuildReportDecodeError("build report is not canonical")
    return result


def read_pilot_job_graph(path: Path) -> PilotJobGraph:
    try:
        return decode_pilot_job_graph(Path(path).read_bytes())
    except OSError as exc:
        raise PilotJobGraphDecodeError("cannot read pilot job graph") from exc


def read_pilot_job_graph_build_report(path: Path) -> PilotJobGraphBuildReport:
    try:
        return decode_pilot_job_graph_build_report(Path(path).read_bytes())
    except OSError as exc:
        raise PilotJobGraphBuildReportDecodeError("cannot read build report") from exc
