"""End-to-end construction of the first runtime-only AMBIT job graph."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .evidence_resolution import resolve_record_evidence
from .graph_evidence_policy import (
    GraphEvidenceAssessment,
    assess_runtime_relationship,
)
from .identifiers import graph_vertex_id
from .runtime_relationship_projection import project_runtime_relationships
from .schemas.graph_build_report import (
    GraphBuildReport,
    validate_graph_build_outputs,
)
from .schemas.job_graph import (
    GraphCertainty,
    GraphSupportReference,
    GraphSupportSource,
    GraphVertex,
    GraphVertexType,
    JobGraph,
)
from .schemas.run_artifacts import EvidenceManifest, RunPlan, VersionedReference
from .schemas.runtime_relationship_records import RuntimeRelationshipRecord
from .storage.json_job_graph import encode_job_graph


_RUN_VERTEX_DERIVATION_RULE = "run-from-plan/0.1"


@dataclass(frozen=True)
class RuntimeGraphBuildResult:
    """One derived job graph and its complete relationship-record accounting."""

    graph: JobGraph
    report: GraphBuildReport

    def __post_init__(self) -> None:
        if not isinstance(self.graph, JobGraph):
            raise TypeError("graph must be a JobGraph")
        if not isinstance(self.report, GraphBuildReport):
            raise TypeError("report must be a GraphBuildReport")


def _run_vertex(
    *,
    run_id: str,
    run_plan_sha256: str,
    graph_builder: VersionedReference,
) -> GraphVertex:
    support = GraphSupportReference(
        source=GraphSupportSource.RUN_PLAN,
        source_identity=run_plan_sha256,
        locator="/run_id",
    )
    builder_identity = f"{graph_builder.identifier}@{graph_builder.version}"
    vertex_id = graph_vertex_id(
        run_id=run_id,
        vertex_type=GraphVertexType.RUN.value,
        canonical_identity=run_id,
        graph_builder_version=builder_identity,
        certainty=GraphCertainty.CONFIRMED.value,
        derivation_rule=_RUN_VERTEX_DERIVATION_RULE,
        support_references=(support.identity_token,),
    )
    return GraphVertex(
        vertex_id=vertex_id,
        vertex_type=GraphVertexType.RUN,
        canonical_identity=run_id,
        certainty=GraphCertainty.CONFIRMED,
        uncertainty_reason=None,
        derivation_rule=_RUN_VERTEX_DERIVATION_RULE,
        support_references=(support,),
    )


def build_runtime_job_graph(
    *,
    plan: RunPlan,
    manifest: EvidenceManifest,
    records: tuple[RuntimeRelationshipRecord, ...],
    run_plan_sha256: str,
    canonical_record_stream_sha256: str,
    graph_builder: VersionedReference,
    evidence_policy: VersionedReference,
) -> RuntimeGraphBuildResult:
    """Resolve, assess, and project one sealed set of runtime relationships."""

    assessments: list[GraphEvidenceAssessment] = []
    for record in records:
        resolved = resolve_record_evidence(record, plan, manifest)
        assessments.append(
            assess_runtime_relationship(
                record,
                resolved,
                policy=evidence_policy,
            )
        )

    projection = project_runtime_relationships(
        run_id=plan.run_id,
        graph_builder=graph_builder,
        evidence_policy=evidence_policy,
        records=records,
        assessments=tuple(assessments),
    )
    graph = JobGraph(
        run_id=plan.run_id,
        graph_builder=graph_builder,
        run_plan_sha256=run_plan_sha256,
        canonical_record_stream_sha256=canonical_record_stream_sha256,
        vertices=(
            _run_vertex(
                run_id=plan.run_id,
                run_plan_sha256=run_plan_sha256,
                graph_builder=graph_builder,
            ),
            *projection.vertices,
        ),
        edges=projection.edges,
    )
    graph_sha256 = hashlib.sha256(encode_job_graph(graph)).hexdigest()
    report = GraphBuildReport(
        run_id=plan.run_id,
        graph_builder=graph_builder,
        evidence_policy=evidence_policy,
        canonical_record_stream_sha256=canonical_record_stream_sha256,
        job_graph_sha256=graph_sha256,
        entries=projection.entries,
    )
    expected_record_ids = tuple(
        record.envelope.record_id for record in records
    )
    validate_graph_build_outputs(
        report,
        graph,
        actual_job_graph_sha256=graph_sha256,
        expected_runtime_relationship_record_ids=expected_record_ids,
    )
    return RuntimeGraphBuildResult(graph=graph, report=report)
