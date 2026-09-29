"""Versioned, evidence-supported job graph for the deterministic pilot."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from src.ambit.identifiers import graph_edge_id, graph_vertex_id

from .run_artifacts import VersionedReference


JOB_GRAPH_SCHEMA_V01 = "ambit.job-graph/v0.1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID_RE = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class JobGraphValidationError(ValueError):
    """Raised when a job-graph value violates its invariants."""


class GraphSupportSource(str, enum.Enum):
    RUN_PLAN = "run-plan"
    CANONICAL_RECORD = "canonical-record"


class GraphCertainty(str, enum.Enum):
    CONFIRMED = "confirmed"
    UNCERTAIN = "uncertain"


class GraphVertexType(str, enum.Enum):
    RUN = "run"
    CONTROLLER = "controller"
    SLURM_JOB = "slurm-job"
    COMPUTE_NODE = "compute-node"
    CONTAINER = "container"
    PROCESS = "process"
    SCHEDULER = "scheduler"
    CONTAINER_IMAGE = "container-image"
    EXECUTABLE = "executable"
    FILE = "file"


class GraphRelationship(str, enum.Enum):
    CONTAINS = "contains"
    SUBMITTED = "submitted"
    SUBMITTED_TO = "submitted-to"
    SCHEDULED_ON = "scheduled-on"
    LAUNCHED = "launched"
    USED_IMAGE = "used-image"
    EXECUTED = "executed"
    READ_CONTENT = "read-content"
    CREATED = "created"
    WROTE_CONTENT = "wrote-content"
    PRODUCED = "produced"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise JobGraphValidationError(f"{field_name} must be a non-empty string")


def _require_sha256(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise JobGraphValidationError(
            f"{field_name} must be a lowercase 64-character SHA-256 digest"
        )


def _builder_identity(value: VersionedReference) -> str:
    return f"{value.identifier}@{value.version}"


@dataclass(frozen=True, order=True)
class GraphSupportReference:
    """Exact immutable source supporting one graph assertion."""

    source: GraphSupportSource
    source_identity: str
    locator: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.source, GraphSupportSource):
            raise JobGraphValidationError(
                "source must be a supported GraphSupportSource"
            )
        if self.source is GraphSupportSource.RUN_PLAN:
            _require_sha256("source_identity", self.source_identity)
            if (
                not isinstance(self.locator, str)
                or not self.locator.startswith("/")
                or not self.locator.strip()
            ):
                raise JobGraphValidationError(
                    "run-plan support locator must be an absolute non-empty JSON pointer"
                )
        else:
            if not isinstance(self.source_identity, str) or not _RECORD_ID_RE.fullmatch(
                self.source_identity
            ):
                raise JobGraphValidationError(
                    "source_identity must be a canonical record-sha256 identity"
                )
            if self.locator is not None:
                raise JobGraphValidationError(
                    "canonical-record support locator must be null"
                )

    @property
    def identity_token(self) -> str:
        if self.source is GraphSupportSource.RUN_PLAN:
            return f"run-plan:{self.source_identity}:{self.locator}"
        return f"record:{self.source_identity}"


def _validate_assertion(
    *,
    certainty: GraphCertainty,
    uncertainty_reason: str | None,
    derivation_rule: str,
    support_references: tuple[GraphSupportReference, ...],
    context: str,
) -> None:
    if not isinstance(certainty, GraphCertainty):
        raise JobGraphValidationError(
            f"{context} certainty must be a supported GraphCertainty"
        )
    if certainty is GraphCertainty.UNCERTAIN:
        if uncertainty_reason is None:
            raise JobGraphValidationError(
                f"uncertain {context} requires uncertainty_reason"
            )
        _require_text("uncertainty_reason", uncertainty_reason)
    elif uncertainty_reason is not None:
        raise JobGraphValidationError(
            f"confirmed {context} forbids uncertainty_reason"
        )
    _require_text("derivation_rule", derivation_rule)
    if not support_references:
        raise JobGraphValidationError(f"{context} requires support references")
    if not all(
        isinstance(item, GraphSupportReference) for item in support_references
    ):
        raise JobGraphValidationError(
            f"{context} supports must be GraphSupportReference values"
        )
    if len(support_references) != len(set(support_references)):
        raise JobGraphValidationError(f"{context} has duplicate support references")


@dataclass(frozen=True)
class GraphVertex:
    vertex_id: str
    vertex_type: GraphVertexType
    canonical_identity: str
    certainty: GraphCertainty
    uncertainty_reason: str | None
    derivation_rule: str
    support_references: tuple[GraphSupportReference, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.vertex_type, GraphVertexType):
            raise JobGraphValidationError(
                "vertex_type must be a supported GraphVertexType"
            )
        _require_text("canonical_identity", self.canonical_identity)
        _validate_assertion(
            certainty=self.certainty,
            uncertainty_reason=self.uncertainty_reason,
            derivation_rule=self.derivation_rule,
            support_references=self.support_references,
            context="vertex",
        )
        support_sources = {item.source for item in self.support_references}
        if self.vertex_type is GraphVertexType.RUN:
            if GraphSupportSource.RUN_PLAN not in support_sources:
                raise JobGraphValidationError(
                    "run vertex requires run-plan support"
                )
        elif GraphSupportSource.CANONICAL_RECORD not in support_sources:
            raise JobGraphValidationError(
                "runtime vertex requires canonical-record support"
            )

        if not isinstance(self.vertex_id, str) or not self.vertex_id.startswith(
            "vertex-sha256:"
        ):
            raise JobGraphValidationError("vertex_id must be a vertex-sha256 identity")
        object.__setattr__(
            self, "support_references", tuple(sorted(self.support_references))
        )

@dataclass(frozen=True)
class GraphEdge:
    edge_id: str
    source_vertex_id: str
    relationship: GraphRelationship
    target_vertex_id: str
    certainty: GraphCertainty
    uncertainty_reason: str | None
    derivation_rule: str
    support_references: tuple[GraphSupportReference, ...]

    def __post_init__(self) -> None:
        _require_text("source_vertex_id", self.source_vertex_id)
        _require_text("target_vertex_id", self.target_vertex_id)
        if self.source_vertex_id == self.target_vertex_id:
            raise JobGraphValidationError("graph self-edge is not allowed")
        if not isinstance(self.relationship, GraphRelationship):
            raise JobGraphValidationError(
                "relationship must be a supported GraphRelationship"
            )
        _validate_assertion(
            certainty=self.certainty,
            uncertainty_reason=self.uncertainty_reason,
            derivation_rule=self.derivation_rule,
            support_references=self.support_references,
            context="edge",
        )
        if not any(
            item.source is GraphSupportSource.CANONICAL_RECORD
            for item in self.support_references
        ):
            raise JobGraphValidationError(
                "graph edge requires canonical-record support"
            )
        if not isinstance(self.edge_id, str) or not self.edge_id.startswith(
            "edge-sha256:"
        ):
            raise JobGraphValidationError("edge_id must be an edge-sha256 identity")
        object.__setattr__(
            self, "support_references", tuple(sorted(self.support_references))
        )


_ENDPOINTS = {
    GraphRelationship.CONTAINS: {(GraphVertexType.RUN, GraphVertexType.CONTROLLER)},
    GraphRelationship.SUBMITTED: {
        (GraphVertexType.CONTROLLER, GraphVertexType.SLURM_JOB)
    },
    GraphRelationship.SUBMITTED_TO: {
        (GraphVertexType.CONTROLLER, GraphVertexType.SCHEDULER)
    },
    GraphRelationship.SCHEDULED_ON: {
        (GraphVertexType.SLURM_JOB, GraphVertexType.COMPUTE_NODE)
    },
    GraphRelationship.LAUNCHED: {
        (GraphVertexType.SLURM_JOB, GraphVertexType.CONTAINER),
        (GraphVertexType.SLURM_JOB, GraphVertexType.PROCESS),
        (GraphVertexType.CONTAINER, GraphVertexType.PROCESS),
    },
    GraphRelationship.USED_IMAGE: {
        (GraphVertexType.CONTAINER, GraphVertexType.CONTAINER_IMAGE)
    },
    GraphRelationship.EXECUTED: {
        (GraphVertexType.PROCESS, GraphVertexType.EXECUTABLE)
    },
    GraphRelationship.READ_CONTENT: {
        (GraphVertexType.PROCESS, GraphVertexType.FILE),
        (GraphVertexType.CONTROLLER, GraphVertexType.FILE),
    },
    GraphRelationship.CREATED: {
        (GraphVertexType.PROCESS, GraphVertexType.FILE),
        (GraphVertexType.CONTROLLER, GraphVertexType.FILE),
    },
    GraphRelationship.WROTE_CONTENT: {
        (GraphVertexType.PROCESS, GraphVertexType.FILE),
        (GraphVertexType.CONTROLLER, GraphVertexType.FILE),
    },
    GraphRelationship.PRODUCED: {
        (GraphVertexType.SLURM_JOB, GraphVertexType.FILE)
    },
}


@dataclass(frozen=True)
class JobGraph:
    run_id: str
    graph_builder: VersionedReference
    run_plan_sha256: str
    canonical_record_stream_sha256: str
    vertices: tuple[GraphVertex, ...]
    edges: tuple[GraphEdge, ...]
    schema_version: str = JOB_GRAPH_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("run_id", self.run_id)
        if not isinstance(self.graph_builder, VersionedReference):
            raise JobGraphValidationError(
                "graph_builder must be a VersionedReference"
            )
        if self.schema_version != JOB_GRAPH_SCHEMA_V01:
            raise JobGraphValidationError(
                f"schema_version must be {JOB_GRAPH_SCHEMA_V01}"
            )
        _require_sha256("run_plan_sha256", self.run_plan_sha256)
        _require_sha256(
            "canonical_record_stream_sha256",
            self.canonical_record_stream_sha256,
        )
        if not all(isinstance(item, GraphVertex) for item in self.vertices):
            raise JobGraphValidationError("vertices must be GraphVertex values")
        if not all(isinstance(item, GraphEdge) for item in self.edges):
            raise JobGraphValidationError("edges must be GraphEdge values")

        vertex_ids = [item.vertex_id for item in self.vertices]
        if len(vertex_ids) != len(set(vertex_ids)):
            raise JobGraphValidationError("duplicate vertex_id")
        logical_vertices = [
            (item.vertex_type, item.canonical_identity) for item in self.vertices
        ]
        if len(logical_vertices) != len(set(logical_vertices)):
            raise JobGraphValidationError("duplicate logical vertex")
        edge_ids = [item.edge_id for item in self.edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise JobGraphValidationError("duplicate edge_id")
        logical_edges = [
            (item.source_vertex_id, item.relationship, item.target_vertex_id)
            for item in self.edges
        ]
        if len(logical_edges) != len(set(logical_edges)):
            raise JobGraphValidationError("duplicate logical edge")

        for item in (*self.vertices, *self.edges):
            for support in item.support_references:
                if (
                    support.source is GraphSupportSource.RUN_PLAN
                    and support.source_identity != self.run_plan_sha256
                ):
                    raise JobGraphValidationError(
                        "graph item run-plan digest must match graph run_plan_sha256"
                    )

        run_vertices = [
            item for item in self.vertices if item.vertex_type is GraphVertexType.RUN
        ]
        if len(run_vertices) != 1:
            raise JobGraphValidationError("graph requires exactly one run vertex")
        if run_vertices[0].canonical_identity != self.run_id:
            raise JobGraphValidationError(
                "run vertex canonical identity must match graph run_id"
            )
        builder = _builder_identity(self.graph_builder)
        by_id = {item.vertex_id: item for item in self.vertices}
        for item in self.vertices:
            expected_id = graph_vertex_id(
                run_id=self.run_id,
                vertex_type=item.vertex_type.value,
                canonical_identity=item.canonical_identity,
                graph_builder_version=builder,
                certainty=item.certainty.value,
                derivation_rule=item.derivation_rule,
                support_references=tuple(
                    support.identity_token for support in item.support_references
                ),
            )
            if item.vertex_id != expected_id:
                raise JobGraphValidationError(
                    f"vertex_id does not match graph identity inputs: {item.vertex_id}"
                )

        for item in self.edges:
            if (
                item.source_vertex_id not in by_id
                or item.target_vertex_id not in by_id
            ):
                raise JobGraphValidationError("graph contains dangling edge")
            source = by_id[item.source_vertex_id]
            target = by_id[item.target_vertex_id]
            pair = (source.vertex_type, target.vertex_type)
            if pair not in _ENDPOINTS[item.relationship]:
                raise JobGraphValidationError(
                    f"{item.relationship.value} is not valid for "
                    f"{source.vertex_type.value}->{target.vertex_type.value}"
                )
            if item.certainty is GraphCertainty.CONFIRMED and (
                source.certainty is GraphCertainty.UNCERTAIN
                or target.certainty is GraphCertainty.UNCERTAIN
            ):
                raise JobGraphValidationError(
                    "confirmed edge cannot depend on uncertain vertex"
                )
            expected_id = graph_edge_id(
                run_id=self.run_id,
                source_vertex_id=item.source_vertex_id,
                relationship=item.relationship.value,
                target_vertex_id=item.target_vertex_id,
                graph_builder_version=builder,
                certainty=item.certainty.value,
                derivation_rule=item.derivation_rule,
                support_references=tuple(
                    support.identity_token for support in item.support_references
                ),
            )
            if item.edge_id != expected_id:
                raise JobGraphValidationError(
                    f"edge_id does not match graph identity inputs: {item.edge_id}"
                )

        object.__setattr__(
            self, "vertices", tuple(sorted(self.vertices, key=lambda item: item.vertex_id))
        )
        object.__setattr__(
            self, "edges", tuple(sorted(self.edges, key=lambda item: item.edge_id))
        )
