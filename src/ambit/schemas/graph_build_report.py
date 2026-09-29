"""Complete accounting for runtime-relationship records used in graph building."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .job_graph import GraphCertainty, GraphSupportSource, JobGraph
from .run_artifacts import VersionedReference


GRAPH_BUILD_REPORT_SCHEMA_V01 = "ambit.graph-build-report/v0.1"
_RECORD_ID_RE = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_EDGE_ID_RE = re.compile(r"^edge-sha256:[0-9a-f]{64}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class GraphBuildReportValidationError(ValueError):
    """Raised when graph-build accounting violates its invariants."""


class GraphRecordDisposition(str, enum.Enum):
    INCLUDED_CONFIRMED = "included-confirmed"
    INCLUDED_UNCERTAIN = "included-uncertain"
    UNRESOLVED = "unresolved"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise GraphBuildReportValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_identity(field_name: str, value: str, pattern: re.Pattern[str]) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise GraphBuildReportValidationError(
            f"{field_name} must be a canonical {field_name.split('_')[1]} identity"
        )


def _require_sha256(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise GraphBuildReportValidationError(
            f"{field_name} must be a lowercase 64-character SHA-256 digest"
        )


@dataclass(frozen=True, order=True)
class GraphRecordDispositionEntry:
    """How one runtime-relationship record was handled by graph construction."""

    record_id: str
    disposition: GraphRecordDisposition
    graph_edge_id: str | None
    reason: str

    def __post_init__(self) -> None:
        _require_identity("record_id", self.record_id, _RECORD_ID_RE)
        if not isinstance(self.disposition, GraphRecordDisposition):
            raise GraphBuildReportValidationError(
                "disposition must be a supported GraphRecordDisposition"
            )
        _require_text("reason", self.reason)

        if self.disposition is GraphRecordDisposition.UNRESOLVED:
            if self.graph_edge_id is not None:
                raise GraphBuildReportValidationError(
                    "unresolved record forbids graph_edge_id"
                )
        else:
            if self.graph_edge_id is None:
                raise GraphBuildReportValidationError(
                    "included record requires graph_edge_id"
                )
            _require_identity("graph_edge_id", self.graph_edge_id, _EDGE_ID_RE)


@dataclass(frozen=True)
class GraphBuildReport:
    """Deterministic accounting companion to one derived job graph."""

    run_id: str
    graph_builder: VersionedReference
    evidence_policy: VersionedReference
    canonical_record_stream_sha256: str
    job_graph_sha256: str
    entries: tuple[GraphRecordDispositionEntry, ...]
    schema_version: str = GRAPH_BUILD_REPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("run_id", self.run_id)
        if not isinstance(self.graph_builder, VersionedReference):
            raise GraphBuildReportValidationError(
                "graph_builder must be a VersionedReference"
            )
        if not isinstance(self.evidence_policy, VersionedReference):
            raise GraphBuildReportValidationError(
                "evidence_policy must be a VersionedReference"
            )
        if self.schema_version != GRAPH_BUILD_REPORT_SCHEMA_V01:
            raise GraphBuildReportValidationError(
                "unsupported graph-build-report schema_version: "
                f"{self.schema_version}"
            )
        _require_sha256(
            "canonical_record_stream_sha256",
            self.canonical_record_stream_sha256,
        )
        _require_sha256("job_graph_sha256", self.job_graph_sha256)
        if not all(
            isinstance(item, GraphRecordDispositionEntry) for item in self.entries
        ):
            raise GraphBuildReportValidationError(
                "entries must be GraphRecordDispositionEntry values"
            )
        record_ids = [item.record_id for item in self.entries]
        if len(record_ids) != len(set(record_ids)):
            raise GraphBuildReportValidationError(
                "duplicate runtime-relationship record accounting"
            )
        object.__setattr__(
            self,
            "entries",
            tuple(sorted(self.entries, key=lambda item: item.record_id)),
        )


def validate_graph_build_accounting(
    report: GraphBuildReport,
    *,
    expected_runtime_relationship_record_ids: tuple[str, ...],
) -> None:
    """Require an exact disposition for every expected relationship record."""

    if not isinstance(report, GraphBuildReport):
        raise GraphBuildReportValidationError(
            "report must be a GraphBuildReport"
        )
    for record_id in expected_runtime_relationship_record_ids:
        _require_identity("record_id", record_id, _RECORD_ID_RE)
    if len(expected_runtime_relationship_record_ids) != len(
        set(expected_runtime_relationship_record_ids)
    ):
        raise GraphBuildReportValidationError(
            "expected runtime-relationship record IDs must be unique"
        )

    expected = set(expected_runtime_relationship_record_ids)
    actual = {item.record_id for item in report.entries}
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise GraphBuildReportValidationError(
            "graph-build accounting is missing record IDs: "
            + ", ".join(sorted(missing))
        )
    if unexpected:
        raise GraphBuildReportValidationError(
            "graph-build accounting has unexpected record IDs: "
            + ", ".join(sorted(unexpected))
        )


def validate_graph_build_outputs(
    report: GraphBuildReport,
    graph: JobGraph,
    *,
    actual_job_graph_sha256: str,
    expected_runtime_relationship_record_ids: tuple[str, ...],
) -> None:
    """Cross-check one report against the exact graph it accounts for."""

    if not isinstance(report, GraphBuildReport):
        raise GraphBuildReportValidationError(
            "report must be a GraphBuildReport"
        )
    if not isinstance(graph, JobGraph):
        raise GraphBuildReportValidationError("graph must be a JobGraph")
    _require_sha256("actual_job_graph_sha256", actual_job_graph_sha256)
    validate_graph_build_accounting(
        report,
        expected_runtime_relationship_record_ids=(
            expected_runtime_relationship_record_ids
        ),
    )

    if report.run_id != graph.run_id:
        raise GraphBuildReportValidationError(
            "report and graph run_id values must match"
        )
    if report.graph_builder != graph.graph_builder:
        raise GraphBuildReportValidationError(
            "report and graph graph_builder values must match"
        )
    if (
        report.canonical_record_stream_sha256
        != graph.canonical_record_stream_sha256
    ):
        raise GraphBuildReportValidationError(
            "report and graph canonical-record-stream digests must match"
        )
    if report.job_graph_sha256 != actual_job_graph_sha256:
        raise GraphBuildReportValidationError(
            "report job-graph digest does not match the actual graph"
        )

    edges = {item.edge_id: item for item in graph.edges}
    for item in report.entries:
        if item.disposition is GraphRecordDisposition.UNRESOLVED:
            continue
        edge = edges.get(item.graph_edge_id)
        if edge is None:
            raise GraphBuildReportValidationError(
                f"included record references missing graph edge: "
                f"{item.graph_edge_id}"
            )
        expected_certainty = (
            GraphCertainty.CONFIRMED
            if item.disposition is GraphRecordDisposition.INCLUDED_CONFIRMED
            else GraphCertainty.UNCERTAIN
        )
        if edge.certainty is not expected_certainty:
            raise GraphBuildReportValidationError(
                f"record disposition certainty does not match graph edge: "
                f"{item.record_id}"
            )
        supported_record_ids = {
            support.source_identity
            for support in edge.support_references
            if support.source is GraphSupportSource.CANONICAL_RECORD
        }
        if item.record_id not in supported_record_ids:
            raise GraphBuildReportValidationError(
                f"graph edge does not cite record as support: {item.record_id}"
            )
