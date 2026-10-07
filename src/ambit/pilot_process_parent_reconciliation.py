"""Reconcile eBPF process spawns with verified pre-trace parent evidence."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectionEndpointBindingStatus,
)


PILOT_PROCESS_PARENT_RECONCILIATION_SCHEMA_V01 = (
    "ambit.pilot-process-parent-reconciliation/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotProcessParentReconciliationError(ValueError):
    """Raised when parent evidence cannot be reconciled without ambiguity."""


class ProcessParentSupportStatus(str, enum.Enum):
    EBPF_ONLY = "ebpf-only"
    SNAPSHOT_ONLY = "snapshot-only"
    CORROBORATED = "corroborated"


@dataclass(frozen=True)
class ReconciledProcessParentRelationship:
    parent_process_vertex_id: str
    child_process_vertex_id: str
    parent_tgid: int
    child_tgid: int
    support_status: ProcessParentSupportStatus
    endpoint_binding_status: ProjectionEndpointBindingStatus
    ebpf_source_sequences: tuple[int, ...]
    snapshot_relation_roles: tuple[str, ...]

    def __post_init__(self) -> None:
        for field in ("parent_process_vertex_id", "child_process_vertex_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value:
                raise PilotProcessParentReconciliationError(f"{field} is invalid")
        for field in ("parent_tgid", "child_tgid"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise PilotProcessParentReconciliationError(f"{field} is invalid")
        if self.parent_process_vertex_id == self.child_process_vertex_id:
            raise PilotProcessParentReconciliationError("parent relationship is cyclic")
        if not isinstance(self.support_status, ProcessParentSupportStatus):
            raise PilotProcessParentReconciliationError("support status is invalid")
        if not isinstance(
            self.endpoint_binding_status, ProjectionEndpointBindingStatus
        ) or self.endpoint_binding_status is ProjectionEndpointBindingStatus.UNRESOLVED:
            raise PilotProcessParentReconciliationError("endpoint binding is invalid")
        if (
            not isinstance(self.ebpf_source_sequences, tuple)
            or any(
                isinstance(value, bool) or not isinstance(value, int) or value < 1
                for value in self.ebpf_source_sequences
            )
            or len(self.ebpf_source_sequences) != len(set(self.ebpf_source_sequences))
        ):
            raise PilotProcessParentReconciliationError("eBPF sources are invalid")
        if tuple(sorted(self.ebpf_source_sequences)) != self.ebpf_source_sequences:
            raise PilotProcessParentReconciliationError("eBPF sources are not ordered")
        if (
            not isinstance(self.snapshot_relation_roles, tuple)
            or any(not isinstance(value, str) or not value for value in self.snapshot_relation_roles)
            or len(self.snapshot_relation_roles) != len(set(self.snapshot_relation_roles))
        ):
            raise PilotProcessParentReconciliationError("snapshot sources are invalid")
        if tuple(sorted(self.snapshot_relation_roles)) != self.snapshot_relation_roles:
            raise PilotProcessParentReconciliationError("snapshot sources are not ordered")
        expected = (
            ProcessParentSupportStatus.CORROBORATED
            if self.ebpf_source_sequences and self.snapshot_relation_roles
            else ProcessParentSupportStatus.EBPF_ONLY
            if self.ebpf_source_sequences
            else ProcessParentSupportStatus.SNAPSHOT_ONLY
            if self.snapshot_relation_roles
            else None
        )
        if self.support_status is not expected:
            raise PilotProcessParentReconciliationError(
                "support status disagrees with sources"
            )


@dataclass(frozen=True)
class UnresolvedProcessSpawnSource:
    source_sequence: int
    child_process_vertex_id: str
    child_tgid: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.source_sequence, bool)
            or not isinstance(self.source_sequence, int)
            or self.source_sequence < 1
        ):
            raise PilotProcessParentReconciliationError("source sequence is invalid")
        if not isinstance(self.child_process_vertex_id, str) or not self.child_process_vertex_id:
            raise PilotProcessParentReconciliationError("child vertex is invalid")
        if isinstance(self.child_tgid, bool) or not isinstance(self.child_tgid, int) or self.child_tgid < 1:
            raise PilotProcessParentReconciliationError("child TGID is invalid")


@dataclass(frozen=True)
class PilotProcessParentReconciliation:
    run_id: str
    boot_id: str
    source_projection_sha256: str
    relationships: tuple[ReconciledProcessParentRelationship, ...]
    unresolved_process_spawns: tuple[UnresolvedProcessSpawnSource, ...]
    source_process_spawn_count: int
    source_verified_parent_link_count: int
    schema_version: str = PILOT_PROCESS_PARENT_RECONCILIATION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_PROCESS_PARENT_RECONCILIATION_SCHEMA_V01:
            raise PilotProcessParentReconciliationError("unsupported schema")
        if not isinstance(self.run_id, str) or not self.run_id:
            raise PilotProcessParentReconciliationError("run_id is invalid")
        if not isinstance(self.boot_id, str) or not self.boot_id:
            raise PilotProcessParentReconciliationError("boot_id is invalid")
        if not _SHA256.fullmatch(self.source_projection_sha256):
            raise PilotProcessParentReconciliationError("source digest is invalid")
        if not isinstance(self.relationships, tuple) or not all(
            isinstance(item, ReconciledProcessParentRelationship)
            for item in self.relationships
        ):
            raise PilotProcessParentReconciliationError("relationships are invalid")
        if not isinstance(self.unresolved_process_spawns, tuple) or not all(
            isinstance(item, UnresolvedProcessSpawnSource)
            for item in self.unresolved_process_spawns
        ):
            raise PilotProcessParentReconciliationError("unresolved sources are invalid")
        keys = [
            (item.parent_process_vertex_id, item.child_process_vertex_id)
            for item in self.relationships
        ]
        if len(keys) != len(set(keys)):
            raise PilotProcessParentReconciliationError("duplicate logical relationship")
        if keys != sorted(keys):
            raise PilotProcessParentReconciliationError(
                "logical relationships are not ordered"
            )
        unresolved_sequences = [
            item.source_sequence for item in self.unresolved_process_spawns
        ]
        if unresolved_sequences != sorted(unresolved_sequences):
            raise PilotProcessParentReconciliationError(
                "unresolved process spawns are not ordered"
            )
        for field in (
            "source_process_spawn_count",
            "source_verified_parent_link_count",
        ):
            count = getattr(self, field)
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise PilotProcessParentReconciliationError(
                    f"{field} is invalid"
                )
        ebpf_count = sum(len(item.ebpf_source_sequences) for item in self.relationships)
        ebpf_count += len(self.unresolved_process_spawns)
        snapshot_count = sum(len(item.snapshot_relation_roles) for item in self.relationships)
        if ebpf_count != self.source_process_spawn_count:
            raise PilotProcessParentReconciliationError("eBPF source accounting disagrees")
        if snapshot_count != self.source_verified_parent_link_count:
            raise PilotProcessParentReconciliationError("snapshot source accounting disagrees")


def reconcile_pilot_process_parents(
    *,
    projection: PilotTaskProcessProjection,
    source_projection_sha256: str,
) -> PilotProcessParentReconciliation:
    """Produce one logical relationship per strong endpoint pair."""

    if not isinstance(projection, PilotTaskProcessProjection):
        raise TypeError("projection must be PilotTaskProcessProjection")
    if not isinstance(source_projection_sha256, str) or not _SHA256.fullmatch(
        source_projection_sha256
    ):
        raise PilotProcessParentReconciliationError("source digest is invalid")

    sources: dict[tuple[str, str], dict[str, object]] = {}
    unresolved = []
    for spawn in projection.process_spawns:
        if spawn.parent_process_vertex_id is None or spawn.parent_tgid is None:
            unresolved.append(UnresolvedProcessSpawnSource(
                spawn.source_sequence,
                spawn.child_process_vertex_id,
                spawn.child_tgid,
            ))
            continue
        key = (spawn.parent_process_vertex_id, spawn.child_process_vertex_id)
        entry = sources.setdefault(key, {
            "parent_tgid": spawn.parent_tgid,
            "child_tgid": spawn.child_tgid,
            "binding": spawn.endpoint_binding_status,
            "ebpf": [],
            "snapshot": [],
        })
        if (
            entry["parent_tgid"] != spawn.parent_tgid
            or entry["child_tgid"] != spawn.child_tgid
            or entry["binding"] is not spawn.endpoint_binding_status
        ):
            raise PilotProcessParentReconciliationError(
                "eBPF sources disagree for one endpoint pair"
            )
        ebpf = entry["ebpf"]
        assert isinstance(ebpf, list)
        if ebpf:
            raise PilotProcessParentReconciliationError(
                "duplicate eBPF process spawn for one endpoint pair"
            )
        ebpf.append(spawn.source_sequence)

    for parent in projection.verified_parent_links:
        key = (parent.parent_process_vertex_id, parent.child_process_vertex_id)
        entry = sources.setdefault(key, {
            "parent_tgid": parent.parent_tgid,
            "child_tgid": parent.child_tgid,
            "binding": parent.endpoint_binding_status,
            "ebpf": [],
            "snapshot": [],
        })
        if (
            entry["parent_tgid"] != parent.parent_tgid
            or entry["child_tgid"] != parent.child_tgid
            or entry["binding"] is not parent.endpoint_binding_status
        ):
            raise PilotProcessParentReconciliationError(
                "eBPF and snapshot sources disagree for one endpoint pair"
            )
        snapshot = entry["snapshot"]
        assert isinstance(snapshot, list)
        if parent.relation_role in snapshot:
            raise PilotProcessParentReconciliationError(
                "duplicate snapshot role for one endpoint pair"
            )
        snapshot.append(parent.relation_role)

    relationships = []
    for (parent_id, child_id), entry in sorted(sources.items()):
        ebpf = tuple(sorted(entry["ebpf"]))
        snapshot = tuple(sorted(entry["snapshot"]))
        support = (
            ProcessParentSupportStatus.CORROBORATED
            if ebpf and snapshot
            else ProcessParentSupportStatus.EBPF_ONLY
            if ebpf
            else ProcessParentSupportStatus.SNAPSHOT_ONLY
        )
        relationships.append(ReconciledProcessParentRelationship(
            parent_id,
            child_id,
            entry["parent_tgid"],
            entry["child_tgid"],
            support,
            entry["binding"],
            ebpf,
            snapshot,
        ))
    return PilotProcessParentReconciliation(
        projection.run_id,
        projection.boot_id,
        source_projection_sha256,
        tuple(relationships),
        tuple(sorted(unresolved, key=lambda item: item.source_sequence)),
        len(projection.process_spawns),
        len(projection.verified_parent_links),
    )
