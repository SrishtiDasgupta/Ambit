"""Canonical JSON encoding for the deterministic pilot graph input."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ..pilot_job_graph_input import (
    PILOT_JOB_GRAPH_INPUT_SCHEMA_V01,
    PilotGraphArtifactSupport,
    PilotGraphDeferredAssertion,
    PilotGraphDeferredKind,
    PilotGraphRelationship,
    PilotGraphRelationshipAssertion,
    PilotGraphVertexAssertion,
    PilotGraphVertexType,
    PilotJobGraphInput,
    PilotJobGraphInputError,
)


class PilotJobGraphInputDecodeError(ValueError):
    """Raised when graph-input JSON is invalid or noncanonical."""


def _support(value: PilotGraphArtifactSupport) -> dict[str, object]:
    return {
        "artifact_name": value.artifact_name,
        "artifact_sha256": value.artifact_sha256,
        "json_pointer": value.json_pointer,
    }


def encode_pilot_job_graph_input(value: PilotJobGraphInput) -> bytes:
    if not isinstance(value, PilotJobGraphInput):
        raise TypeError("value must be PilotJobGraphInput")
    data = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "step_id": value.step_id,
        "node_name": value.node_name,
        "source_manifest_sha256": value.source_manifest_sha256,
        "vertices": [{
            "vertex_id": item.vertex_id,
            "vertex_type": item.vertex_type.value,
            "canonical_identity": item.canonical_identity,
            "support_references": [_support(x) for x in item.support_references],
        } for item in value.vertices],
        "relationships": [{
            "relationship_id": item.relationship_id,
            "source_vertex_id": item.source_vertex_id,
            "relationship": item.relationship.value,
            "target_vertex_id": item.target_vertex_id,
            "support_references": [_support(x) for x in item.support_references],
        } for item in value.relationships],
        "deferred": [{"kind": item.kind.value, "reason": item.reason} for item in value.deferred],
    }
    return (
        json.dumps(data, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def _supports(value: object) -> tuple[PilotGraphArtifactSupport, ...]:
    if not isinstance(value, list):
        raise ValueError("supports")
    return tuple(
        PilotGraphArtifactSupport(x["artifact_name"], x["artifact_sha256"], x["json_pointer"])
        for raw in value
        for x in [_exact(raw, {"artifact_name", "artifact_sha256", "json_pointer"})]
    )


def decode_pilot_job_graph_input(payload: bytes) -> PilotJobGraphInput:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        data = _exact(json.loads(payload), {
            "schema_version", "run_id", "cluster_name", "job_id", "step_id",
            "node_name", "source_manifest_sha256", "vertices", "relationships",
            "deferred",
        })
        if data["schema_version"] != PILOT_JOB_GRAPH_INPUT_SCHEMA_V01:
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
        deferred = tuple(PilotGraphDeferredAssertion(
            PilotGraphDeferredKind(item["kind"]), item["reason"]
        ) for raw in data["deferred"] for item in [_exact(raw, {"kind", "reason"})])
        result = PilotJobGraphInput(
            data["run_id"], data["cluster_name"], data["job_id"], data["step_id"],
            data["node_name"], data["source_manifest_sha256"], vertices,
            relationships, deferred, data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, PilotJobGraphInputError) as exc:
        raise PilotJobGraphInputDecodeError("pilot graph input is invalid") from exc
    if encode_pilot_job_graph_input(result) != payload:
        raise PilotJobGraphInputDecodeError("pilot graph input is not canonical")
    return result


def write_pilot_job_graph_input(path: Path, value: PilotJobGraphInput) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_pilot_job_graph_input(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_pilot_job_graph_input(path: Path) -> PilotJobGraphInput:
    try:
        payload = Path(path).read_bytes()
    except OSError as exc:
        raise PilotJobGraphInputDecodeError("cannot read pilot graph input") from exc
    return decode_pilot_job_graph_input(payload)
