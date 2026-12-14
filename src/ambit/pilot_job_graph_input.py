"""Evidence-to-graph contract for the deterministic Slurm pilot.

This is deliberately narrower than the general AMBIT graph.  It exposes only
entities and relationships established by the sealed identity derivation.
"""

from __future__ import annotations

import enum
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Mapping

from .pilot_process_parent_reconciliation import (
    PilotProcessParentReconciliation,
)
from .pilot_process_scope_normalizer import ProcessScopeRole
from .pilot_task_process_projection import PilotTaskProcessProjection


PILOT_JOB_GRAPH_INPUT_SCHEMA_V01 = "ambit.pilot-job-graph-input/v0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotJobGraphInputError(ValueError):
    """Raised when derived evidence cannot support an honest graph input."""


class PilotGraphVertexType(str, enum.Enum):
    SLURM_JOB = "slurm-job"
    SLURM_STEP = "slurm-step"
    COMPUTE_NODE = "compute-node"
    PROCESS = "process"


class PilotGraphRelationship(str, enum.Enum):
    SCHEDULED_ON = "scheduled-on"
    PART_OF = "part-of"
    PARENT_OF = "parent-of"
    OBSERVED_WITHIN = "observed-within"


class PilotGraphDeferredKind(str, enum.Enum):
    CONTAINER_INSTANCE = "container-instance"
    EXECUTABLE_IDENTITY = "executable-identity"
    AGENT_OR_CONTROLLER = "agent-or-controller"


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PilotJobGraphInputError(f"{field} must be non-empty text")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise PilotJobGraphInputError(f"{field} must be a lowercase SHA-256 digest")
    return value


def _identity(prefix: str, value: Mapping[str, object]) -> str:
    payload = json.dumps(
        value, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return f"{prefix}-sha256:{hashlib.sha256(payload).hexdigest()}"


@dataclass(frozen=True, order=True)
class PilotGraphArtifactSupport:
    artifact_name: str
    artifact_sha256: str
    json_pointer: str

    def __post_init__(self) -> None:
        _text(self.artifact_name, "artifact_name")
        if "/" in self.artifact_name or self.artifact_name in (".", ".."):
            raise PilotJobGraphInputError("artifact_name must be a basename")
        _digest(self.artifact_sha256, "artifact_sha256")
        if not isinstance(self.json_pointer, str) or not self.json_pointer.startswith("/"):
            raise PilotJobGraphInputError("json_pointer must be an absolute JSON pointer")

    @property
    def identity_token(self) -> str:
        return f"artifact:{self.artifact_name}:{self.artifact_sha256}:{self.json_pointer}"


@dataclass(frozen=True)
class PilotGraphVertexAssertion:
    vertex_id: str
    vertex_type: PilotGraphVertexType
    canonical_identity: str
    support_references: tuple[PilotGraphArtifactSupport, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.vertex_type, PilotGraphVertexType):
            raise PilotJobGraphInputError("vertex_type is invalid")
        _text(self.canonical_identity, "canonical_identity")
        _supports(self.support_references)
        expected = _identity("pilot-vertex", {
            "type": self.vertex_type.value,
            "identity": self.canonical_identity,
            "supports": sorted(item.identity_token for item in self.support_references),
        })
        if self.vertex_id != expected:
            raise PilotJobGraphInputError("vertex_id disagrees with vertex content")
        object.__setattr__(self, "support_references", tuple(sorted(self.support_references)))


@dataclass(frozen=True)
class PilotGraphRelationshipAssertion:
    relationship_id: str
    source_vertex_id: str
    relationship: PilotGraphRelationship
    target_vertex_id: str
    support_references: tuple[PilotGraphArtifactSupport, ...]

    def __post_init__(self) -> None:
        _text(self.source_vertex_id, "source_vertex_id")
        _text(self.target_vertex_id, "target_vertex_id")
        if self.source_vertex_id == self.target_vertex_id:
            raise PilotJobGraphInputError("self relationship is forbidden")
        if not isinstance(self.relationship, PilotGraphRelationship):
            raise PilotJobGraphInputError("relationship is invalid")
        _supports(self.support_references)
        expected = _identity("pilot-relationship", {
            "source": self.source_vertex_id,
            "relationship": self.relationship.value,
            "target": self.target_vertex_id,
            "supports": sorted(item.identity_token for item in self.support_references),
        })
        if self.relationship_id != expected:
            raise PilotJobGraphInputError(
                "relationship_id disagrees with relationship content"
            )
        object.__setattr__(self, "support_references", tuple(sorted(self.support_references)))


@dataclass(frozen=True, order=True)
class PilotGraphDeferredAssertion:
    kind: PilotGraphDeferredKind
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, PilotGraphDeferredKind):
            raise PilotJobGraphInputError("deferred kind is invalid")
        _text(self.reason, "deferred reason")


def _supports(value: tuple[PilotGraphArtifactSupport, ...]) -> None:
    if (
        not isinstance(value, tuple)
        or not value
        or not all(isinstance(item, PilotGraphArtifactSupport) for item in value)
        or len(value) != len(set(value))
    ):
        raise PilotJobGraphInputError("support references are invalid")


_ENDPOINTS = {
    PilotGraphRelationship.SCHEDULED_ON: {
        (PilotGraphVertexType.SLURM_JOB, PilotGraphVertexType.COMPUTE_NODE)
    },
    PilotGraphRelationship.PART_OF: {
        (PilotGraphVertexType.SLURM_STEP, PilotGraphVertexType.SLURM_JOB)
    },
    PilotGraphRelationship.PARENT_OF: {
        (PilotGraphVertexType.PROCESS, PilotGraphVertexType.PROCESS)
    },
    PilotGraphRelationship.OBSERVED_WITHIN: {
        (PilotGraphVertexType.PROCESS, PilotGraphVertexType.SLURM_JOB),
        (PilotGraphVertexType.PROCESS, PilotGraphVertexType.SLURM_STEP),
    },
}


def validate_pilot_graph_assertions(
    vertices: tuple[PilotGraphVertexAssertion, ...],
    relationships: tuple[PilotGraphRelationshipAssertion, ...],
) -> None:
    """Validate identity uniqueness and the complete allowed endpoint grammar."""

    if not all(isinstance(item, PilotGraphVertexAssertion) for item in vertices):
        raise PilotJobGraphInputError("vertices are invalid")
    if not all(
        isinstance(item, PilotGraphRelationshipAssertion) for item in relationships
    ):
        raise PilotJobGraphInputError("relationships are invalid")
    by_id = {item.vertex_id: item for item in vertices}
    if len(by_id) != len(vertices):
        raise PilotJobGraphInputError("duplicate vertex")
    logical_vertices = {(x.vertex_type, x.canonical_identity) for x in vertices}
    if len(logical_vertices) != len(vertices):
        raise PilotJobGraphInputError("duplicate logical vertex")
    logical_edges = set()
    for edge in relationships:
        if edge.source_vertex_id not in by_id or edge.target_vertex_id not in by_id:
            raise PilotJobGraphInputError("relationship has unknown endpoint")
        endpoints = (
            by_id[edge.source_vertex_id].vertex_type,
            by_id[edge.target_vertex_id].vertex_type,
        )
        if endpoints not in _ENDPOINTS[edge.relationship]:
            raise PilotJobGraphInputError("relationship endpoints are invalid")
        logical = (edge.source_vertex_id, edge.relationship, edge.target_vertex_id)
        if logical in logical_edges:
            raise PilotJobGraphInputError("duplicate logical relationship")
        logical_edges.add(logical)


@dataclass(frozen=True)
class PilotJobGraphInput:
    run_id: str
    cluster_name: str
    job_id: int
    step_id: str
    node_name: str
    source_manifest_sha256: str
    vertices: tuple[PilotGraphVertexAssertion, ...]
    relationships: tuple[PilotGraphRelationshipAssertion, ...]
    deferred: tuple[PilotGraphDeferredAssertion, ...]
    schema_version: str = PILOT_JOB_GRAPH_INPUT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_JOB_GRAPH_INPUT_SCHEMA_V01:
            raise PilotJobGraphInputError("unsupported graph-input schema")
        for field in ("run_id", "cluster_name", "step_id", "node_name"):
            _text(getattr(self, field), field)
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise PilotJobGraphInputError("job_id must be positive")
        _digest(self.source_manifest_sha256, "source_manifest_sha256")
        validate_pilot_graph_assertions(self.vertices, self.relationships)
        if not all(isinstance(item, PilotGraphDeferredAssertion) for item in self.deferred):
            raise PilotJobGraphInputError("deferred assertions are invalid")
        if {item.kind for item in self.deferred} != set(PilotGraphDeferredKind):
            raise PilotJobGraphInputError("deferred-identity accounting is incomplete")
        object.__setattr__(self, "vertices", tuple(sorted(self.vertices, key=lambda x: x.vertex_id)))
        object.__setattr__(
            self,
            "relationships",
            tuple(sorted(self.relationships, key=lambda x: x.relationship_id)),
        )
        object.__setattr__(self, "deferred", tuple(sorted(self.deferred)))


def _support(name: str, digest: str, pointer: str) -> PilotGraphArtifactSupport:
    return PilotGraphArtifactSupport(name, digest, pointer)


def _vertex(
    kind: PilotGraphVertexType,
    identity: str,
    supports: tuple[PilotGraphArtifactSupport, ...],
) -> PilotGraphVertexAssertion:
    vertex_id = _identity("pilot-vertex", {
        "type": kind.value,
        "identity": identity,
        "supports": sorted(item.identity_token for item in supports),
    })
    return PilotGraphVertexAssertion(vertex_id, kind, identity, supports)


def _edge(
    source: PilotGraphVertexAssertion,
    relationship: PilotGraphRelationship,
    target: PilotGraphVertexAssertion,
    supports: tuple[PilotGraphArtifactSupport, ...],
) -> PilotGraphRelationshipAssertion:
    relationship_id = _identity("pilot-relationship", {
        "source": source.vertex_id,
        "relationship": relationship.value,
        "target": target.vertex_id,
        "supports": sorted(item.identity_token for item in supports),
    })
    return PilotGraphRelationshipAssertion(
        relationship_id, source.vertex_id, relationship, target.vertex_id, supports
    )


def _manifest_artifact_digest(manifest: Mapping[str, object], name: str) -> str:
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list):
        raise PilotJobGraphInputError("manifest artifacts are invalid")
    matches = [item for item in artifacts if isinstance(item, dict) and item.get("name") == name]
    if len(matches) != 1:
        raise PilotJobGraphInputError(f"manifest requires exactly one {name}")
    return _digest(matches[0].get("sha256"), f"{name} digest")


def build_pilot_job_graph_input(
    *,
    manifest: Mapping[str, object],
    manifest_sha256: str,
    projection: PilotTaskProcessProjection,
    projection_sha256: str,
    reconciliation: PilotProcessParentReconciliation,
    reconciliation_sha256: str,
) -> PilotJobGraphInput:
    """Map sealed identity outputs to the smallest supported graph vocabulary."""

    if not isinstance(manifest, Mapping):
        raise PilotJobGraphInputError("manifest is invalid")
    _digest(manifest_sha256, "manifest_sha256")
    _digest(projection_sha256, "projection_sha256")
    _digest(reconciliation_sha256, "reconciliation_sha256")
    if manifest.get("schema_version") != (
        "ambit.pilot-identity-derivation-manifest/v0.3"
    ):
        raise PilotJobGraphInputError("manifest schema does not support graph input")
    canonical_manifest = (
        json.dumps(
            manifest,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    if hashlib.sha256(canonical_manifest).hexdigest() != manifest_sha256:
        raise PilotJobGraphInputError("manifest digest disagrees with content")
    from .storage.json_pilot_process_parent_reconciliation import (
        encode_pilot_process_parent_reconciliation,
    )
    from .storage.json_pilot_task_process_projection import (
        encode_pilot_task_process_projection,
    )

    if hashlib.sha256(
        encode_pilot_task_process_projection(projection)
    ).hexdigest() != projection_sha256:
        raise PilotJobGraphInputError("projection digest disagrees with content")
    if hashlib.sha256(
        encode_pilot_process_parent_reconciliation(reconciliation)
    ).hexdigest() != reconciliation_sha256:
        raise PilotJobGraphInputError("reconciliation digest disagrees with content")
    if _manifest_artifact_digest(
        manifest, "task-process-projection.json"
    ) != projection_sha256:
        raise PilotJobGraphInputError("manifest projection digest disagrees")
    if _manifest_artifact_digest(
        manifest, "process-parent-reconciliation.json"
    ) != reconciliation_sha256:
        raise PilotJobGraphInputError("manifest reconciliation digest disagrees")
    run_id = _text(manifest.get("run_id"), "manifest run_id")
    boot_id = _text(manifest.get("boot_id"), "manifest boot_id")
    if projection.run_id != run_id or reconciliation.run_id != run_id:
        raise PilotJobGraphInputError("run identity disagrees across artifacts")
    if projection.boot_id != boot_id or reconciliation.boot_id != boot_id:
        raise PilotJobGraphInputError("boot identity disagrees across artifacts")
    if reconciliation.source_projection_sha256 != projection_sha256:
        raise PilotJobGraphInputError("reconciliation source projection disagrees")
    if reconciliation.unresolved_process_spawns:
        raise PilotJobGraphInputError(
            "unresolved parent sources cannot be silently omitted from the graph input"
        )
    cluster = _text(manifest.get("cluster_name"), "cluster_name")
    node = _text(manifest.get("node_name"), "node_name")
    job_id = manifest.get("job_id")
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
        raise PilotJobGraphInputError("manifest job_id is invalid")
    step_id = _text(manifest.get("step_id"), "step_id")
    if not step_id.startswith(f"{job_id}."):
        raise PilotJobGraphInputError("step identity is not part of the job")

    manifest_name = "identity-derivation-manifest.json"
    job_support = (
        _support(manifest_name, manifest_sha256, "/cluster_name"),
        _support(manifest_name, manifest_sha256, "/job_id"),
    )
    step_support = (
        _support(manifest_name, manifest_sha256, "/step_id"),
    )
    node_support = (
        _support(manifest_name, manifest_sha256, "/node_name"),
    )
    submission = manifest.get("submit_time")
    if submission is None:
        # Legacy manifests support relationships within this sealed graph only.
        qualifier = "manifest-" + manifest_sha256
    else:
        if type(submission) is not int or submission <= 0:
            raise PilotJobGraphInputError("Invalid scheduler SubmitTime")
        qualifier = str(submission)
        job_support += (_support(manifest_name, manifest_sha256, "/submit_time"),)
    step_support += job_support
    job = _vertex(
        PilotGraphVertexType.SLURM_JOB, f"slurm-job:{cluster}:{job_id}:{qualifier}", job_support
    )
    step = _vertex(
        PilotGraphVertexType.SLURM_STEP, f"slurm-step:{cluster}:{step_id}:{qualifier}", step_support
    )
    compute_node = _vertex(
        PilotGraphVertexType.COMPUTE_NODE,
        f"compute-node:{cluster}:{node}",
        node_support,
    )
    vertices = [job, step, compute_node]
    process_vertices: dict[str, PilotGraphVertexAssertion] = {}
    candidates = set(projection.strong_process_candidates)
    projected_process_ids = {
        item.process_vertex_id for item in projection.process_vertices
    }
    if candidates != projected_process_ids:
        raise PilotJobGraphInputError(
            "every projected process must be a strong graph candidate"
        )
    for index, process in enumerate(projection.process_vertices):
        if process.process_vertex_id not in candidates:
            continue
        support = (
            _support(
                "task-process-projection.json",
                projection_sha256,
                f"/process_vertices/{index}",
            ),
        )
        vertex = _vertex(
            PilotGraphVertexType.PROCESS, process.process_vertex_id, support
        )
        process_vertices[process.process_vertex_id] = vertex
        vertices.append(vertex)
    if set(process_vertices) != candidates:
        raise PilotJobGraphInputError("strong process candidate accounting disagrees")

    relationships = [
        _edge(job, PilotGraphRelationship.SCHEDULED_ON, compute_node, (*job_support, *node_support)),
        _edge(step, PilotGraphRelationship.PART_OF, job, step_support),
    ]
    for index, process in enumerate(projection.process_vertices):
        vertex = process_vertices.get(process.process_vertex_id)
        if vertex is None:
            continue
        target = (
            step
            if ProcessScopeRole.VERIFIED_WORKLOAD_STEP in process.scope_roles
            else job
        )
        relationships.append(_edge(
            vertex,
            PilotGraphRelationship.OBSERVED_WITHIN,
            target,
            (_support(
                "task-process-projection.json",
                projection_sha256,
                f"/process_vertices/{index}/scope_roles",
            ),),
        ))
    for index, parent in enumerate(reconciliation.relationships):
        source = process_vertices.get(parent.parent_process_vertex_id)
        target = process_vertices.get(parent.child_process_vertex_id)
        if source is None or target is None:
            raise PilotJobGraphInputError("parent endpoint is not a strong process")
        relationships.append(_edge(
            source,
            PilotGraphRelationship.PARENT_OF,
            target,
            (_support(
                "process-parent-reconciliation.json",
                reconciliation_sha256,
                f"/relationships/{index}",
            ),),
        ))

    deferred = (
        PilotGraphDeferredAssertion(
            PilotGraphDeferredKind.CONTAINER_INSTANCE,
            "the pilot verifies an image and command but not a unique runtime container instance",
        ),
        PilotGraphDeferredAssertion(
            PilotGraphDeferredKind.EXECUTABLE_IDENTITY,
            "observed executable paths do not establish immutable executable identity",
        ),
        PilotGraphDeferredAssertion(
            PilotGraphDeferredKind.AGENT_OR_CONTROLLER,
            "the deterministic identity pilot contains no agent or workflow controller",
        ),
    )
    return PilotJobGraphInput(
        run_id,
        cluster,
        job_id,
        step_id,
        node,
        manifest_sha256,
        tuple(vertices),
        tuple(relationships),
        deferred,
    )
