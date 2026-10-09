"""Compose the structural pilot graph with filesystem graph-v0.2 input."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .pilot_job_graph_build import PilotJobGraph
from .pilot_job_graph_input import PilotGraphVertexType
from .schemas.filesystem_operation_graph import FilesystemOperationGraphProjection
from .schemas.filesystem_process_bindings import FilesystemProcessBindingStatus
from .schemas.run_artifacts import VersionedReference


PILOT_JOB_GRAPH_SCHEMA_V02 = "ambit.pilot-job-graph/v0.2"
PILOT_JOB_GRAPH_COMPOSER_V02 = VersionedReference("pilot-job-graph-composer", "0.2")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotJobGraphV02Error(ValueError):
    """Raised when structural and operation graph evidence cannot be composed."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise PilotJobGraphV02Error(f"{field} must be SHA-256")


@dataclass(frozen=True, order=True)
class PilotProcessGraphEndpointBinding:
    projected_process_vertex_id: str
    structural_process_vertex_id: str

    def __post_init__(self) -> None:
        for field in (
            "projected_process_vertex_id",
            "structural_process_vertex_id",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise PilotJobGraphV02Error(f"{field} must be non-empty")


@dataclass(frozen=True)
class PilotJobGraphV02:
    run_id: str
    graph_composer: VersionedReference
    source_structural_graph_sha256: str
    source_filesystem_projection_sha256: str
    structural_graph: PilotJobGraph
    filesystem_projection: FilesystemOperationGraphProjection
    process_endpoint_bindings: tuple[PilotProcessGraphEndpointBinding, ...]
    schema_version: str = PILOT_JOB_GRAPH_SCHEMA_V02

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_JOB_GRAPH_SCHEMA_V02:
            raise PilotJobGraphV02Error("unsupported composed graph schema")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise PilotJobGraphV02Error("run_id must be non-empty")
        if self.graph_composer != PILOT_JOB_GRAPH_COMPOSER_V02:
            raise PilotJobGraphV02Error("graph composer identity is invalid")
        _digest(self.source_structural_graph_sha256, "source_structural_graph_sha256")
        _digest(
            self.source_filesystem_projection_sha256,
            "source_filesystem_projection_sha256",
        )
        if not isinstance(self.structural_graph, PilotJobGraph):
            raise PilotJobGraphV02Error("structural graph is invalid")
        if not isinstance(
            self.filesystem_projection, FilesystemOperationGraphProjection
        ):
            raise PilotJobGraphV02Error("filesystem projection is invalid")
        if (
            self.structural_graph.run_id != self.run_id
            or self.filesystem_projection.run_id != self.run_id
        ):
            raise PilotJobGraphV02Error("component run identities disagree")
        if not all(
            isinstance(item, PilotProcessGraphEndpointBinding)
            for item in self.process_endpoint_bindings
        ):
            raise PilotJobGraphV02Error("process endpoint bindings are invalid")
        projected = [
            item.projected_process_vertex_id
            for item in self.process_endpoint_bindings
        ]
        structural = [
            item.structural_process_vertex_id
            for item in self.process_endpoint_bindings
        ]
        if len(projected) != len(set(projected)) or len(structural) != len(
            set(structural)
        ):
            raise PilotJobGraphV02Error("process endpoint binding is duplicated")
        structural_processes = {
            item.vertex_id: item.canonical_identity
            for item in self.structural_graph.vertices
            if item.vertex_type is PilotGraphVertexType.PROCESS
        }
        observed_mapping = {
            item.projected_process_vertex_id: item.structural_process_vertex_id
            for item in self.process_endpoint_bindings
        }
        required_processes = {
            item.process_vertex_id
            for item in self.filesystem_projection.assertions
            if item.binding_status
            in (
                FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
                FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
            )
        }
        if None in required_processes or set(observed_mapping) != required_processes:
            raise PilotJobGraphV02Error(
                "process endpoint accounting is incomplete"
            )
        for projected_id, structural_id in observed_mapping.items():
            if structural_processes.get(structural_id) != projected_id:
                raise PilotJobGraphV02Error(
                    "process endpoint identity does not match structural graph"
                )
        object.__setattr__(
            self,
            "process_endpoint_bindings",
            tuple(sorted(self.process_endpoint_bindings)),
        )


def compose_pilot_job_graph_v02(
    *,
    structural_graph: PilotJobGraph,
    filesystem_projection: FilesystemOperationGraphProjection,
    source_structural_graph_sha256: str,
    source_filesystem_projection_sha256: str,
) -> PilotJobGraphV02:
    """Compose two verified graph views without changing their assertions."""

    if not isinstance(structural_graph, PilotJobGraph):
        raise TypeError("structural_graph must be PilotJobGraph")
    if not isinstance(filesystem_projection, FilesystemOperationGraphProjection):
        raise TypeError(
            "filesystem_projection must be FilesystemOperationGraphProjection"
        )
    structural_by_identity = {
        item.canonical_identity: item.vertex_id
        for item in structural_graph.vertices
        if item.vertex_type is PilotGraphVertexType.PROCESS
    }
    required_processes = sorted(
        {
            item.process_vertex_id
            for item in filesystem_projection.assertions
            if item.process_vertex_id is not None
        }
    )
    missing = [item for item in required_processes if item not in structural_by_identity]
    if missing:
        raise PilotJobGraphV02Error(
            "filesystem process endpoint is absent from structural graph"
        )
    mappings = tuple(
        PilotProcessGraphEndpointBinding(item, structural_by_identity[item])
        for item in required_processes
    )
    return PilotJobGraphV02(
        run_id=structural_graph.run_id,
        graph_composer=PILOT_JOB_GRAPH_COMPOSER_V02,
        source_structural_graph_sha256=source_structural_graph_sha256,
        source_filesystem_projection_sha256=source_filesystem_projection_sha256,
        structural_graph=structural_graph,
        filesystem_projection=filesystem_projection,
        process_endpoint_bindings=mappings,
    )
