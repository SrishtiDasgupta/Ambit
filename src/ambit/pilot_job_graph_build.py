"""Build and completely account for the first deterministic pilot job graph."""

from __future__ import annotations

import enum
import hashlib
import re
from dataclasses import dataclass

from .pilot_job_graph_input import (
    PilotGraphRelationshipAssertion,
    PilotGraphVertexAssertion,
    PilotJobGraphInput,
    validate_pilot_graph_assertions,
)
from .schemas.run_artifacts import VersionedReference
from .storage.json_pilot_job_graph_input import encode_pilot_job_graph_input


PILOT_JOB_GRAPH_SCHEMA_V01 = "ambit.pilot-job-graph/v0.1"
PILOT_JOB_GRAPH_BUILD_REPORT_SCHEMA_V01 = (
    "ambit.pilot-job-graph-build-report/v0.1"
)
PILOT_JOB_GRAPH_BUILDER_V01 = VersionedReference(
    "pilot-job-graph-builder", "0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotJobGraphBuildError(ValueError):
    """Raised when graph construction or accounting is incomplete."""


class PilotGraphBuildSourceKind(str, enum.Enum):
    VERTEX_ASSERTION = "vertex-assertion"
    RELATIONSHIP_ASSERTION = "relationship-assertion"
    DEFERRED_IDENTITY = "deferred-identity"


class PilotGraphBuildDisposition(str, enum.Enum):
    INCLUDED = "included"
    DEFERRED = "deferred"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise PilotJobGraphBuildError(f"{field} must be non-empty text")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise PilotJobGraphBuildError(f"{field} must be a SHA-256 digest")


@dataclass(frozen=True)
class PilotJobGraph:
    run_id: str
    cluster_name: str
    job_id: int
    step_id: str
    node_name: str
    graph_builder: VersionedReference
    source_graph_input_sha256: str
    vertices: tuple[PilotGraphVertexAssertion, ...]
    relationships: tuple[PilotGraphRelationshipAssertion, ...]
    schema_version: str = PILOT_JOB_GRAPH_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_JOB_GRAPH_SCHEMA_V01:
            raise PilotJobGraphBuildError("unsupported pilot graph schema")
        for field in ("run_id", "cluster_name", "step_id", "node_name"):
            _text(getattr(self, field), field)
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise PilotJobGraphBuildError("job_id must be positive")
        if not isinstance(self.graph_builder, VersionedReference):
            raise PilotJobGraphBuildError("graph_builder is invalid")
        _digest(self.source_graph_input_sha256, "source_graph_input_sha256")
        try:
            validate_pilot_graph_assertions(self.vertices, self.relationships)
        except ValueError as exc:
            raise PilotJobGraphBuildError("graph topology is invalid") from exc
        object.__setattr__(self, "vertices", tuple(sorted(self.vertices, key=lambda x: x.vertex_id)))
        object.__setattr__(
            self,
            "relationships",
            tuple(sorted(self.relationships, key=lambda x: x.relationship_id)),
        )


@dataclass(frozen=True, order=True)
class PilotGraphBuildEntry:
    source_kind: PilotGraphBuildSourceKind
    source_identity: str
    disposition: PilotGraphBuildDisposition
    graph_identity: str | None
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.source_kind, PilotGraphBuildSourceKind):
            raise PilotJobGraphBuildError("build source kind is invalid")
        if not isinstance(self.disposition, PilotGraphBuildDisposition):
            raise PilotJobGraphBuildError("build disposition is invalid")
        _text(self.source_identity, "source_identity")
        _text(self.reason, "reason")
        if self.disposition is PilotGraphBuildDisposition.INCLUDED:
            if self.source_kind is PilotGraphBuildSourceKind.DEFERRED_IDENTITY:
                raise PilotJobGraphBuildError("deferred identity cannot be included")
            _text(self.graph_identity, "graph_identity")
        elif self.graph_identity is not None:
            raise PilotJobGraphBuildError("deferred entry cannot name a graph identity")


@dataclass(frozen=True)
class PilotJobGraphBuildReport:
    run_id: str
    graph_builder: VersionedReference
    source_graph_input_sha256: str
    job_graph_sha256: str
    entries: tuple[PilotGraphBuildEntry, ...]
    schema_version: str = PILOT_JOB_GRAPH_BUILD_REPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_JOB_GRAPH_BUILD_REPORT_SCHEMA_V01:
            raise PilotJobGraphBuildError("unsupported build-report schema")
        _text(self.run_id, "run_id")
        if not isinstance(self.graph_builder, VersionedReference):
            raise PilotJobGraphBuildError("graph_builder is invalid")
        _digest(self.source_graph_input_sha256, "source_graph_input_sha256")
        _digest(self.job_graph_sha256, "job_graph_sha256")
        if not all(isinstance(x, PilotGraphBuildEntry) for x in self.entries):
            raise PilotJobGraphBuildError("build entries are invalid")
        keys = [(x.source_kind, x.source_identity) for x in self.entries]
        if len(keys) != len(set(keys)):
            raise PilotJobGraphBuildError("duplicate build-report source")
        object.__setattr__(self, "entries", tuple(sorted(self.entries)))


@dataclass(frozen=True)
class PilotJobGraphBuild:
    graph: PilotJobGraph
    report: PilotJobGraphBuildReport


def build_pilot_job_graph(graph_input: PilotJobGraphInput) -> PilotJobGraphBuild:
    if not isinstance(graph_input, PilotJobGraphInput):
        raise TypeError("graph_input must be PilotJobGraphInput")
    input_sha = hashlib.sha256(encode_pilot_job_graph_input(graph_input)).hexdigest()
    graph = PilotJobGraph(
        graph_input.run_id,
        graph_input.cluster_name,
        graph_input.job_id,
        graph_input.step_id,
        graph_input.node_name,
        PILOT_JOB_GRAPH_BUILDER_V01,
        input_sha,
        graph_input.vertices,
        graph_input.relationships,
    )
    from .storage.json_pilot_job_graph import encode_pilot_job_graph

    graph_sha = hashlib.sha256(encode_pilot_job_graph(graph)).hexdigest()
    entries = [
        PilotGraphBuildEntry(
            PilotGraphBuildSourceKind.VERTEX_ASSERTION,
            item.vertex_id,
            PilotGraphBuildDisposition.INCLUDED,
            item.vertex_id,
            "copied without semantic strengthening",
        )
        for item in graph_input.vertices
    ]
    entries.extend(
        PilotGraphBuildEntry(
            PilotGraphBuildSourceKind.RELATIONSHIP_ASSERTION,
            item.relationship_id,
            PilotGraphBuildDisposition.INCLUDED,
            item.relationship_id,
            "copied without semantic strengthening",
        )
        for item in graph_input.relationships
    )
    entries.extend(
        PilotGraphBuildEntry(
            PilotGraphBuildSourceKind.DEFERRED_IDENTITY,
            f"deferred:{item.kind.value}",
            PilotGraphBuildDisposition.DEFERRED,
            None,
            item.reason,
        )
        for item in graph_input.deferred
    )
    report = PilotJobGraphBuildReport(
        graph_input.run_id,
        PILOT_JOB_GRAPH_BUILDER_V01,
        input_sha,
        graph_sha,
        tuple(entries),
    )
    validate_pilot_job_graph_build(
        graph_input=graph_input,
        graph=graph,
        report=report,
        actual_graph_sha256=graph_sha,
    )
    return PilotJobGraphBuild(graph, report)


def validate_pilot_job_graph_build(
    *,
    graph_input: PilotJobGraphInput,
    graph: PilotJobGraph,
    report: PilotJobGraphBuildReport,
    actual_graph_sha256: str,
) -> None:
    if not all((
        isinstance(graph_input, PilotJobGraphInput),
        isinstance(graph, PilotJobGraph),
        isinstance(report, PilotJobGraphBuildReport),
    )):
        raise TypeError("graph build values have invalid types")
    input_sha = hashlib.sha256(encode_pilot_job_graph_input(graph_input)).hexdigest()
    _digest(actual_graph_sha256, "actual_graph_sha256")
    if graph.run_id != graph_input.run_id or report.run_id != graph_input.run_id:
        raise PilotJobGraphBuildError("run identity disagrees")
    if (
        graph.graph_builder != PILOT_JOB_GRAPH_BUILDER_V01
        or report.graph_builder != PILOT_JOB_GRAPH_BUILDER_V01
    ):
        raise PilotJobGraphBuildError("unexpected graph builder identity")
    if graph.graph_builder != report.graph_builder:
        raise PilotJobGraphBuildError("builder identity disagrees")
    if graph.source_graph_input_sha256 != input_sha or report.source_graph_input_sha256 != input_sha:
        raise PilotJobGraphBuildError("source graph-input digest disagrees")
    if report.job_graph_sha256 != actual_graph_sha256:
        raise PilotJobGraphBuildError("job graph digest disagrees")
    if graph.vertices != graph_input.vertices or graph.relationships != graph_input.relationships:
        raise PilotJobGraphBuildError("graph does not preserve every input assertion")

    expected: dict[tuple[PilotGraphBuildSourceKind, str], tuple[PilotGraphBuildDisposition, str | None, str]] = {}
    for item in graph_input.vertices:
        expected[(PilotGraphBuildSourceKind.VERTEX_ASSERTION, item.vertex_id)] = (
            PilotGraphBuildDisposition.INCLUDED,
            item.vertex_id,
            "copied without semantic strengthening",
        )
    for item in graph_input.relationships:
        expected[(PilotGraphBuildSourceKind.RELATIONSHIP_ASSERTION, item.relationship_id)] = (
            PilotGraphBuildDisposition.INCLUDED,
            item.relationship_id,
            "copied without semantic strengthening",
        )
    for item in graph_input.deferred:
        expected[(PilotGraphBuildSourceKind.DEFERRED_IDENTITY, f"deferred:{item.kind.value}")] = (
            PilotGraphBuildDisposition.DEFERRED,
            None,
            item.reason,
        )
    observed = {
        (item.source_kind, item.source_identity): (
            item.disposition,
            item.graph_identity,
            item.reason,
        )
        for item in report.entries
    }
    if set(observed) != set(expected):
        raise PilotJobGraphBuildError("build-report accounting is not complete")
    for key, expected_value in expected.items():
        if observed[key] != expected_value:
            raise PilotJobGraphBuildError(
                f"build-report disposition or graph identity disagrees for {key[1]}"
            )
