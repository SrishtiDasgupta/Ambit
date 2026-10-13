"""Compose structural, filesystem, and network pilot graph projections."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .pilot_job_graph_build import PilotJobGraph
from .pilot_job_graph_input import PilotGraphVertexType
from .pilot_job_graph_v02 import PilotProcessGraphEndpointBinding
from .schemas.filesystem_operation_graph import FilesystemOperationGraphProjection
from .schemas.filesystem_process_bindings import FilesystemProcessBindingStatus
from .schemas.network_operation_graph import NetworkOperationGraphProjection
from .schemas.network_process_bindings import NetworkProcessBindingStatus
from .schemas.run_artifacts import VersionedReference


PILOT_JOB_GRAPH_SCHEMA_V03 = "ambit.pilot-job-graph/v0.3"
PILOT_JOB_GRAPH_COMPOSER_V03 = VersionedReference("pilot-job-graph-composer", "0.3")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotJobGraphV03Error(ValueError):
    """Raised when the three verified graph views cannot be composed."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise PilotJobGraphV03Error(f"{field} must be SHA-256")


def _required_processes(
    filesystem: FilesystemOperationGraphProjection,
    network: NetworkOperationGraphProjection,
) -> set[str]:
    filesystem_processes = {
        item.process_vertex_id
        for item in filesystem.assertions
        if item.binding_status
        in (
            FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
            FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
        )
    }
    network_processes = {
        item.process_vertex_id
        for item in network.assertions
        if item.binding_status
        in (
            NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
            NetworkProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
        )
    }
    if None in filesystem_processes or None in network_processes:
        raise PilotJobGraphV03Error("confirmed process endpoint is missing")
    return {item for item in filesystem_processes | network_processes if item is not None}


@dataclass(frozen=True)
class PilotJobGraphV03:
    """Lossless composition of structural and two operation graph views."""

    run_id: str
    graph_composer: VersionedReference
    source_structural_graph_sha256: str
    source_filesystem_projection_sha256: str
    source_network_projection_sha256: str
    structural_graph: PilotJobGraph
    filesystem_projection: FilesystemOperationGraphProjection
    network_projection: NetworkOperationGraphProjection
    process_endpoint_bindings: tuple[PilotProcessGraphEndpointBinding, ...]
    schema_version: str = PILOT_JOB_GRAPH_SCHEMA_V03

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_JOB_GRAPH_SCHEMA_V03:
            raise PilotJobGraphV03Error("unsupported composed graph schema")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise PilotJobGraphV03Error("run_id must be non-empty")
        if self.graph_composer != PILOT_JOB_GRAPH_COMPOSER_V03:
            raise PilotJobGraphV03Error("graph composer identity is invalid")
        _digest(self.source_structural_graph_sha256, "source_structural_graph_sha256")
        _digest(
            self.source_filesystem_projection_sha256,
            "source_filesystem_projection_sha256",
        )
        _digest(self.source_network_projection_sha256, "source_network_projection_sha256")
        if not isinstance(self.structural_graph, PilotJobGraph):
            raise PilotJobGraphV03Error("structural graph is invalid")
        if not isinstance(self.filesystem_projection, FilesystemOperationGraphProjection):
            raise PilotJobGraphV03Error("filesystem projection is invalid")
        if not isinstance(self.network_projection, NetworkOperationGraphProjection):
            raise PilotJobGraphV03Error("network projection is invalid")
        if {
            self.structural_graph.run_id,
            self.filesystem_projection.run_id,
            self.network_projection.run_id,
        } != {self.run_id}:
            raise PilotJobGraphV03Error("component run identities disagree")
        if not all(
            isinstance(item, PilotProcessGraphEndpointBinding)
            for item in self.process_endpoint_bindings
        ):
            raise PilotJobGraphV03Error("process endpoint bindings are invalid")
        projected = [
            item.projected_process_vertex_id for item in self.process_endpoint_bindings
        ]
        structural = [
            item.structural_process_vertex_id for item in self.process_endpoint_bindings
        ]
        if len(projected) != len(set(projected)) or len(structural) != len(set(structural)):
            raise PilotJobGraphV03Error("process endpoint binding is duplicated")
        structural_processes = {
            item.vertex_id: item.canonical_identity
            for item in self.structural_graph.vertices
            if item.vertex_type is PilotGraphVertexType.PROCESS
        }
        observed = {
            item.projected_process_vertex_id: item.structural_process_vertex_id
            for item in self.process_endpoint_bindings
        }
        required = _required_processes(
            self.filesystem_projection, self.network_projection
        )
        if set(observed) != required:
            raise PilotJobGraphV03Error("process endpoint accounting is incomplete")
        for projected_id, structural_id in observed.items():
            if structural_processes.get(structural_id) != projected_id:
                raise PilotJobGraphV03Error(
                    "process endpoint identity does not match structural graph"
                )
        object.__setattr__(
            self, "process_endpoint_bindings", tuple(sorted(self.process_endpoint_bindings))
        )


def compose_pilot_job_graph_v03(
    *,
    structural_graph: PilotJobGraph,
    filesystem_projection: FilesystemOperationGraphProjection,
    network_projection: NetworkOperationGraphProjection,
    source_structural_graph_sha256: str,
    source_filesystem_projection_sha256: str,
    source_network_projection_sha256: str,
) -> PilotJobGraphV03:
    """Compose verified views while retaining their original assertions."""

    if not isinstance(structural_graph, PilotJobGraph):
        raise TypeError("structural_graph must be PilotJobGraph")
    if not isinstance(filesystem_projection, FilesystemOperationGraphProjection):
        raise TypeError(
            "filesystem_projection must be FilesystemOperationGraphProjection"
        )
    if not isinstance(network_projection, NetworkOperationGraphProjection):
        raise TypeError("network_projection must be NetworkOperationGraphProjection")
    structural_by_identity = {
        item.canonical_identity: item.vertex_id
        for item in structural_graph.vertices
        if item.vertex_type is PilotGraphVertexType.PROCESS
    }
    required = sorted(_required_processes(filesystem_projection, network_projection))
    if any(item not in structural_by_identity for item in required):
        raise PilotJobGraphV03Error(
            "operation process endpoint is absent from structural graph"
        )
    mappings = tuple(
        PilotProcessGraphEndpointBinding(item, structural_by_identity[item])
        for item in required
    )
    return PilotJobGraphV03(
        run_id=structural_graph.run_id,
        graph_composer=PILOT_JOB_GRAPH_COMPOSER_V03,
        source_structural_graph_sha256=source_structural_graph_sha256,
        source_filesystem_projection_sha256=source_filesystem_projection_sha256,
        source_network_projection_sha256=source_network_projection_sha256,
        structural_graph=structural_graph,
        filesystem_projection=filesystem_projection,
        network_projection=network_projection,
        process_endpoint_bindings=mappings,
    )
