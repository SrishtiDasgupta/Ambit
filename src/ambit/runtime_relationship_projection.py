"""Project assessed runtime relationships into deterministic graph fragments."""

from __future__ import annotations

from dataclasses import dataclass

from .graph_evidence_policy import (
    GraphEvidenceAssessment,
    GraphEvidenceDecision,
)
from .identifiers import graph_edge_id, graph_vertex_id
from .schemas.graph_build_report import (
    GraphRecordDisposition,
    GraphRecordDispositionEntry,
)
from .schemas.job_graph import (
    GraphCertainty,
    GraphEdge,
    GraphRelationship,
    GraphSupportReference,
    GraphSupportSource,
    GraphVertex,
    GraphVertexType,
)
from .schemas.run_artifacts import VersionedReference
from .schemas.runtime_relationship_records import (
    RuntimeEntityType,
    RuntimeRelationshipRecord,
)


_VERTEX_DERIVATION_RULE = "runtime-entity-from-relationship-records/0.1"
_EDGE_DERIVATION_RULE = "runtime-relationship-projection/0.1"


class RuntimeRelationshipProjectionError(ValueError):
    """Raised when relationship records cannot form one valid projection."""


@dataclass(frozen=True)
class RuntimeRelationshipProjection:
    """Runtime-only graph fragments plus complete per-record accounting."""

    run_id: str
    graph_builder: VersionedReference
    evidence_policy: VersionedReference
    vertices: tuple[GraphVertex, ...]
    edges: tuple[GraphEdge, ...]
    entries: tuple[GraphRecordDispositionEntry, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise RuntimeRelationshipProjectionError(
                "run_id must be a non-empty string"
            )
        if not isinstance(self.graph_builder, VersionedReference):
            raise RuntimeRelationshipProjectionError(
                "graph_builder must be a VersionedReference"
            )
        if not isinstance(self.evidence_policy, VersionedReference):
            raise RuntimeRelationshipProjectionError(
                "evidence_policy must be a VersionedReference"
            )
        if not all(isinstance(item, GraphVertex) for item in self.vertices):
            raise RuntimeRelationshipProjectionError(
                "vertices must be GraphVertex values"
            )
        if any(item.vertex_type is GraphVertexType.RUN for item in self.vertices):
            raise RuntimeRelationshipProjectionError(
                "runtime projection cannot contain a run vertex"
            )
        if not all(isinstance(item, GraphEdge) for item in self.edges):
            raise RuntimeRelationshipProjectionError(
                "edges must be GraphEdge values"
            )
        if not all(
            isinstance(item, GraphRecordDispositionEntry) for item in self.entries
        ):
            raise RuntimeRelationshipProjectionError(
                "entries must be GraphRecordDispositionEntry values"
            )
        object.__setattr__(
            self,
            "vertices",
            tuple(sorted(self.vertices, key=lambda item: item.vertex_id)),
        )
        object.__setattr__(
            self,
            "edges",
            tuple(sorted(self.edges, key=lambda item: item.edge_id)),
        )
        object.__setattr__(
            self,
            "entries",
            tuple(sorted(self.entries, key=lambda item: item.record_id)),
        )


_VERTEX_TYPE = {
    RuntimeEntityType.SLURM_JOB: GraphVertexType.SLURM_JOB,
    RuntimeEntityType.COMPUTE_NODE: GraphVertexType.COMPUTE_NODE,
    RuntimeEntityType.CONTAINER: GraphVertexType.CONTAINER,
    RuntimeEntityType.PROCESS: GraphVertexType.PROCESS,
}


def _support(record_ids: set[str]) -> tuple[GraphSupportReference, ...]:
    return tuple(
        GraphSupportReference(
            GraphSupportSource.CANONICAL_RECORD,
            record_id,
            None,
        )
        for record_id in sorted(record_ids)
    )


def project_runtime_relationships(
    *,
    run_id: str,
    graph_builder: VersionedReference,
    evidence_policy: VersionedReference,
    records: tuple[RuntimeRelationshipRecord, ...],
    assessments: tuple[GraphEvidenceAssessment, ...],
) -> RuntimeRelationshipProjection:
    """Merge assessed records into runtime vertices, edges, and dispositions."""

    if not isinstance(run_id, str) or not run_id.strip():
        raise RuntimeRelationshipProjectionError(
            "run_id must be a non-empty string"
        )
    if not isinstance(graph_builder, VersionedReference):
        raise RuntimeRelationshipProjectionError(
            "graph_builder must be a VersionedReference"
        )
    if not isinstance(evidence_policy, VersionedReference):
        raise RuntimeRelationshipProjectionError(
            "evidence_policy must be a VersionedReference"
        )
    if not all(isinstance(item, RuntimeRelationshipRecord) for item in records):
        raise RuntimeRelationshipProjectionError(
            "records must be RuntimeRelationshipRecord values"
        )
    if not all(
        isinstance(item, GraphEvidenceAssessment) for item in assessments
    ):
        raise RuntimeRelationshipProjectionError(
            "assessments must be GraphEvidenceAssessment values"
        )

    records_by_id = {item.envelope.record_id: item for item in records}
    if len(records_by_id) != len(records):
        raise RuntimeRelationshipProjectionError("duplicate record_id in records")
    assessments_by_id = {item.record_id: item for item in assessments}
    if len(assessments_by_id) != len(assessments):
        raise RuntimeRelationshipProjectionError(
            "duplicate record_id in assessments"
        )
    missing = set(records_by_id) - set(assessments_by_id)
    unexpected = set(assessments_by_id) - set(records_by_id)
    if missing:
        raise RuntimeRelationshipProjectionError(
            "missing assessments for record IDs: " + ", ".join(sorted(missing))
        )
    if unexpected:
        raise RuntimeRelationshipProjectionError(
            "unexpected assessments for record IDs: "
            + ", ".join(sorted(unexpected))
        )
    for record in records:
        if record.envelope.run_id != run_id:
            raise RuntimeRelationshipProjectionError(
                "record run_id does not match projection run_id"
            )
    for item in assessments:
        if item.policy != evidence_policy:
            raise RuntimeRelationshipProjectionError(
                "assessment policy does not match projection policy"
            )

    unresolved_entries = []
    usable = []
    for record_id in sorted(records_by_id):
        record = records_by_id[record_id]
        item = assessments_by_id[record_id]
        if item.decision is GraphEvidenceDecision.UNRESOLVED:
            unresolved_entries.append(
                GraphRecordDispositionEntry(
                    record_id=record_id,
                    disposition=GraphRecordDisposition.UNRESOLVED,
                    graph_edge_id=None,
                    reason=item.reason,
                )
            )
            continue
        if (
            record.subject.canonical_identity is None
            or record.object.canonical_identity is None
        ):
            raise RuntimeRelationshipProjectionError(
                "included assessment requires canonical endpoint identities"
            )
        usable.append((record, item))

    entity_groups: dict[
        tuple[RuntimeEntityType, str],
        list[tuple[RuntimeRelationshipRecord, GraphEvidenceAssessment]],
    ] = {}
    relationship_groups: dict[
        tuple[
            RuntimeEntityType,
            str,
            str,
            RuntimeEntityType,
            str,
        ],
        list[tuple[RuntimeRelationshipRecord, GraphEvidenceAssessment]],
    ] = {}
    for record, item in usable:
        subject_identity = record.subject.canonical_identity
        object_identity = record.object.canonical_identity
        assert subject_identity is not None
        assert object_identity is not None
        subject_key = (record.subject.entity_type, subject_identity)
        object_key = (record.object.entity_type, object_identity)
        entity_groups.setdefault(subject_key, []).append((record, item))
        entity_groups.setdefault(object_key, []).append((record, item))
        relationship_key = (
            record.subject.entity_type,
            subject_identity,
            record.relationship.value,
            record.object.entity_type,
            object_identity,
        )
        relationship_groups.setdefault(relationship_key, []).append((record, item))

    builder_identity = f"{graph_builder.identifier}@{graph_builder.version}"
    vertices_by_key = {}
    for key, group in entity_groups.items():
        entity_type, canonical_identity = key
        record_ids = {record.envelope.record_id for record, _ in group}
        supports = _support(record_ids)
        confirmed = any(
            item.decision is GraphEvidenceDecision.CONFIRMED
            for _, item in group
        )
        certainty = (
            GraphCertainty.CONFIRMED if confirmed else GraphCertainty.UNCERTAIN
        )
        uncertainty_reason = (
            None
            if confirmed
            else "entity appears only in uncertain relationship evidence"
        )
        vertex_type = _VERTEX_TYPE[entity_type]
        vertex_id = graph_vertex_id(
            run_id=run_id,
            vertex_type=vertex_type.value,
            canonical_identity=canonical_identity,
            graph_builder_version=builder_identity,
            certainty=certainty.value,
            derivation_rule=_VERTEX_DERIVATION_RULE,
            support_references=tuple(
                support.identity_token for support in supports
            ),
        )
        vertices_by_key[key] = GraphVertex(
            vertex_id=vertex_id,
            vertex_type=vertex_type,
            canonical_identity=canonical_identity,
            certainty=certainty,
            uncertainty_reason=uncertainty_reason,
            derivation_rule=_VERTEX_DERIVATION_RULE,
            support_references=supports,
        )

    edges = []
    edge_by_record_id = {}
    certainty_by_record_id = {}
    reason_by_record_id = {}
    for key, group in relationship_groups.items():
        (
            subject_type,
            subject_identity,
            relationship_value,
            object_type,
            object_identity,
        ) = key
        source = vertices_by_key[(subject_type, subject_identity)]
        target = vertices_by_key[(object_type, object_identity)]
        record_ids = {record.envelope.record_id for record, _ in group}
        supports = _support(record_ids)
        confirmed = any(
            item.decision is GraphEvidenceDecision.CONFIRMED
            for _, item in group
        )
        certainty = (
            GraphCertainty.CONFIRMED if confirmed else GraphCertainty.UNCERTAIN
        )
        uncertainty_reason = (
            None
            if confirmed
            else "no relationship record satisfied the evidence policy"
        )
        relationship = GraphRelationship(relationship_value)
        edge_id = graph_edge_id(
            run_id=run_id,
            source_vertex_id=source.vertex_id,
            relationship=relationship.value,
            target_vertex_id=target.vertex_id,
            graph_builder_version=builder_identity,
            certainty=certainty.value,
            derivation_rule=_EDGE_DERIVATION_RULE,
            support_references=tuple(
                support.identity_token for support in supports
            ),
        )
        edge = GraphEdge(
            edge_id=edge_id,
            source_vertex_id=source.vertex_id,
            relationship=relationship,
            target_vertex_id=target.vertex_id,
            certainty=certainty,
            uncertainty_reason=uncertainty_reason,
            derivation_rule=_EDGE_DERIVATION_RULE,
            support_references=supports,
        )
        edges.append(edge)
        for record, item in group:
            record_id = record.envelope.record_id
            edge_by_record_id[record_id] = edge
            certainty_by_record_id[record_id] = certainty
            if (
                certainty is GraphCertainty.CONFIRMED
                and item.decision is GraphEvidenceDecision.UNCERTAIN
            ):
                reason_by_record_id[record_id] = (
                    "relationship group confirmed by another accepted record; "
                    "this record contributed supporting evidence"
                )
            else:
                reason_by_record_id[record_id] = item.reason

    included_entries = []
    for record_id in sorted(edge_by_record_id):
        certainty = certainty_by_record_id[record_id]
        included_entries.append(
            GraphRecordDispositionEntry(
                record_id=record_id,
                disposition=(
                    GraphRecordDisposition.INCLUDED_CONFIRMED
                    if certainty is GraphCertainty.CONFIRMED
                    else GraphRecordDisposition.INCLUDED_UNCERTAIN
                ),
                graph_edge_id=edge_by_record_id[record_id].edge_id,
                reason=reason_by_record_id[record_id],
            )
        )

    return RuntimeRelationshipProjection(
        run_id=run_id,
        graph_builder=graph_builder,
        evidence_policy=evidence_policy,
        vertices=tuple(vertices_by_key.values()),
        edges=tuple(edges),
        entries=tuple(unresolved_entries + included_entries),
    )
