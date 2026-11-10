"""Offline Linux task, thread-group, ancestry, and exec normalization."""

from __future__ import annotations

import enum
import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterable

from .pilot_process_scope_normalizer import (
    PilotProcessScopeNormalization,
    ProcessScopeRole,
)
from .host_process_scope import HostProcessScopeNormalization, HostProcessScopeRole, ScopeRole
from .schemas.process_sensor_records import (
    ExecEvent,
    ForkEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    validate_process_sensor_stream,
)


class PilotTaskAncestryNormalizationError(ValueError):
    """Raised when task identity cannot be reconstructed without guessing."""


PILOT_TASK_ANCESTRY_SCHEMA_V01 = "ambit.pilot-task-ancestry/v0.1"
PILOT_TASK_ANCESTRY_SCHEMA_V02 = "ambit.pilot-task-ancestry/v0.2"
HOST_TASK_ANCESTRY_SCHEMA_V01 = "ambit.host-task-ancestry/v0.1"


class TaskClassification(str, enum.Enum):
    PROCESS_LEADER = "process-leader"
    THREAD = "thread"
    UNRESOLVED = "unresolved"


class ProcessIdentityKind(str, enum.Enum):
    VERIFIED_ANCHOR = "verified-anchor"
    FORK_BORN = "fork-born"
    UNRESOLVED_ROOT = "unresolved-root"


@dataclass(frozen=True)
class VerifiedProcessAnchor:
    pid: int
    process_start_ticks: int
    cgroup_id: int
    anchor_role: str

    def __post_init__(self) -> None:
        for field in ("pid", "process_start_ticks", "cgroup_id"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise PilotTaskAncestryNormalizationError(f"{field} must be positive")
        if not isinstance(self.anchor_role, str) or not self.anchor_role.strip():
            raise PilotTaskAncestryNormalizationError("anchor_role must be non-empty")


@dataclass(frozen=True)
class VerifiedProcessParentLink:
    child_pid: int
    parent_pid: int
    relation_role: str

    def __post_init__(self) -> None:
        for field in ("child_pid", "parent_pid"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise PilotTaskAncestryNormalizationError(f"{field} must be positive")
        if self.child_pid == self.parent_pid:
            raise PilotTaskAncestryNormalizationError("parent link cannot be self-referential")
        if not isinstance(self.relation_role, str) or not self.relation_role.strip():
            raise PilotTaskAncestryNormalizationError("relation_role must be non-empty")


@dataclass(frozen=True)
class NormalizedVerifiedProcessParentLink:
    child_process_id: str
    parent_process_id: str
    child_tgid: int
    parent_tgid: int
    relation_role: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.child_process_id, str)
            or not self.child_process_id
            or not isinstance(self.parent_process_id, str)
            or not self.parent_process_id
        ):
            raise PilotTaskAncestryNormalizationError("parent link identities are invalid")
        VerifiedProcessParentLink(
            self.child_tgid, self.parent_tgid, self.relation_role
        )


@dataclass(frozen=True)
class ExecutableObservation:
    source_sequence: int
    calling_task_pid: int
    resulting_pid: int
    observed_filename: bytes
    filename_truncated: bool
    executable_path: str | None
    scope_role: ScopeRole


@dataclass(frozen=True)
class LinuxTaskObservation:
    task_id: str
    pid: int
    tgid: int | None
    classification: TaskClassification
    process_id: str | None
    birth_sequence: int | None
    parent_pid: int | None
    first_sequence: int
    last_sequence: int
    scope_roles: tuple[ScopeRole, ...]


@dataclass(frozen=True)
class LinuxProcessObservation:
    process_id: str
    tgid: int
    identity_kind: ProcessIdentityKind
    canonical_identity: str | None
    parent_process_id: str | None
    member_task_ids: tuple[str, ...]
    executions: tuple[ExecutableObservation, ...]
    scope_roles: tuple[ScopeRole, ...]


@dataclass(frozen=True)
class PilotTaskAncestryNormalization:
    run_id: str
    boot_id: str
    sensor_instance_id: str
    process_stream_sha256: str
    tasks: tuple[LinuxTaskObservation, ...]
    processes: tuple[LinuxProcessObservation, ...]
    graph_process_candidates: tuple[str, ...]
    verified_parent_links: tuple[NormalizedVerifiedProcessParentLink, ...] = ()
    schema_version: str = PILOT_TASK_ANCESTRY_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version not in (
            PILOT_TASK_ANCESTRY_SCHEMA_V01,
            PILOT_TASK_ANCESTRY_SCHEMA_V02,
            HOST_TASK_ANCESTRY_SCHEMA_V01,
        ):
            raise PilotTaskAncestryNormalizationError("unsupported ancestry schema")
        if self.schema_version == PILOT_TASK_ANCESTRY_SCHEMA_V01 and self.verified_parent_links:
            raise PilotTaskAncestryNormalizationError(
                "v0.1 ancestry cannot contain verified parent links"
            )
        role_type = HostProcessScopeRole if self.schema_version == HOST_TASK_ANCESTRY_SCHEMA_V01 else ProcessScopeRole
        roles = [role for item in (*self.tasks, *self.processes) for role in item.scope_roles]
        roles.extend(event.scope_role for process in self.processes for event in process.executions)
        if any(not isinstance(role, role_type) for role in roles):
            raise PilotTaskAncestryNormalizationError("ancestry scope roles disagree with schema")
        if not isinstance(self.verified_parent_links, tuple) or not all(
            isinstance(item, NormalizedVerifiedProcessParentLink)
            for item in self.verified_parent_links
        ):
            raise PilotTaskAncestryNormalizationError("verified parent links are invalid")
        processes = {item.process_id: item for item in self.processes}
        seen_links: set[tuple[str, str, str]] = set()
        for link in self.verified_parent_links:
            parent = processes.get(link.parent_process_id)
            child = processes.get(link.child_process_id)
            if (
                parent is None
                or child is None
                or parent.tgid != link.parent_tgid
                or child.tgid != link.child_tgid
            ):
                raise PilotTaskAncestryNormalizationError(
                    "verified parent link disagrees with process identities"
                )
            key = (
                link.parent_process_id,
                link.child_process_id,
                link.relation_role,
            )
            if key in seen_links:
                raise PilotTaskAncestryNormalizationError(
                    "duplicate normalized verified parent link"
                )
            seen_links.add(key)


def _task_id(boot_id: str, pid: int, tgid: int | None) -> str:
    return f"linux-task:{boot_id}:{pid}:{tgid if tgid is not None else 'unresolved'}"


def _executable_path(event: ExecEvent) -> str | None:
    if event.filename_truncated:
        return None
    try:
        value = event.filename.decode("utf-8")
    except UnicodeDecodeError:
        return None
    path = PurePosixPath(value)
    if not path.is_absolute() or value != path.as_posix() or ".." in path.parts:
        return None
    return value


def normalize_pilot_task_ancestry(
    *,
    boot_id: str,
    records: Iterable[ProcessSensorRecord],
    scope_normalization: PilotProcessScopeNormalization | HostProcessScopeNormalization,
    verified_anchors: tuple[VerifiedProcessAnchor, ...],
    verified_parent_links: tuple[VerifiedProcessParentLink, ...] = (),
) -> PilotTaskAncestryNormalization:
    """Reconstruct only task/group facts supported by one complete clean stream."""

    try:
        if str(uuid.UUID(boot_id)) != boot_id:
            raise ValueError
    except (AttributeError, ValueError) as exc:
        raise PilotTaskAncestryNormalizationError("boot_id must be canonical") from exc
    materialized = validate_process_sensor_stream(records)
    events = tuple(item for item in materialized if isinstance(item, ProcessLifecycleEvent))
    scope_by_sequence = {item.source_sequence: item for item in scope_normalization.events}
    if len(scope_by_sequence) != len(events):
        raise PilotTaskAncestryNormalizationError("scope normalization does not account for stream")
    for item in events:
        scoped = scope_by_sequence.get(item.common.sequence)
        if scoped is None or (
            scoped.event_kind != item.event_kind
            or scoped.cgroup_id != item.common.cgroup_id
            or scoped.pid != item.common.pid
            or scoped.tgid != item.common.tgid
        ):
            raise PilotTaskAncestryNormalizationError("scope normalization disagrees with stream")

    tgid_by_pid: dict[int, int] = {}
    sequences_by_pid: dict[int, list[int]] = {}
    roles_by_pid: dict[int, set[ScopeRole]] = {}
    births: dict[int, tuple[int, int, int, ScopeRole]] = {}
    executions_by_tgid: dict[int, list[ExecutableObservation]] = {}
    host_scope = isinstance(scope_normalization, HostProcessScopeNormalization)
    for item in events:
        sequence = item.common.sequence
        role = scope_by_sequence[sequence].scope_role
        pid, tgid = item.common.pid, item.common.tgid
        previous = tgid_by_pid.get(pid)
        if previous is not None and previous != tgid:
            raise PilotTaskAncestryNormalizationError("PID reuse across TGIDs is unsupported in v0.1")
        tgid_by_pid[pid] = tgid
        sequences_by_pid.setdefault(pid, []).append(sequence)
        roles_by_pid.setdefault(pid, set()).add(role)
        if item.event_kind is ProcessEventKind.FORK:
            fork = item.event
            assert isinstance(fork, ForkEvent)
            if fork.child_pid in births:
                raise PilotTaskAncestryNormalizationError("PID reuse at fork is unsupported in v0.1")
            births[fork.child_pid] = (sequence, fork.parent_pid, tgid, role)
        elif item.event_kind is ProcessEventKind.EXEC:
            execute = item.event
            assert isinstance(execute, ExecEvent)
            if execute.old_pid != execute.pid:
                previous = tgid_by_pid.get(execute.old_pid)
                if previous is not None and previous != tgid:
                    raise PilotTaskAncestryNormalizationError("exec old_pid conflicts with TGID")
                tgid_by_pid[execute.old_pid] = tgid
                sequences_by_pid.setdefault(execute.old_pid, []).append(sequence)
                roles_by_pid.setdefault(execute.old_pid, set()).add(role)
            executions_by_tgid.setdefault(tgid, []).append(
                ExecutableObservation(sequence, execute.old_pid, execute.pid,
                                      execute.filename, execute.filename_truncated,
                                      _executable_path(execute), role)
            )

    for child, (sequence, _parent, _parent_tgid, role) in births.items():
        sequences_by_pid.setdefault(child, []).append(sequence)
        roles_by_pid.setdefault(child, set()).add(role)

    anchors: dict[int, VerifiedProcessAnchor] = {}
    for anchor in verified_anchors:
        existing = anchors.get(anchor.pid)
        if existing is None:
            anchors[anchor.pid] = anchor
        elif (
            existing.process_start_ticks != anchor.process_start_ticks
            or existing.cgroup_id != anchor.cgroup_id
        ):
            raise PilotTaskAncestryNormalizationError(
                "duplicate verified anchor identities disagree"
            )
    for pid, anchor in anchors.items():
        if tgid_by_pid.get(pid) != pid:
            raise PilotTaskAncestryNormalizationError("verified anchor is not an observed process leader")
        observed_cgroups = {
            item.common.cgroup_id for item in events if item.common.tgid == pid
        }
        if anchor.cgroup_id not in observed_cgroups:
            raise PilotTaskAncestryNormalizationError("verified anchor cgroup is not observed")

    parent_by_child: dict[int, VerifiedProcessParentLink] = {}
    for link in verified_parent_links:
        if not isinstance(link, VerifiedProcessParentLink):
            raise PilotTaskAncestryNormalizationError("verified parent link is invalid")
        if link.child_pid in parent_by_child:
            raise PilotTaskAncestryNormalizationError("duplicate verified parent link")
        if link.child_pid not in anchors or link.parent_pid not in anchors:
            raise PilotTaskAncestryNormalizationError(
                "verified parent link must name observed verified anchors"
            )
        birth = births.get(link.child_pid)
        if birth is not None and birth[1] != link.parent_pid:
            raise PilotTaskAncestryNormalizationError(
                "verified parent link disagrees with the observed fork parent"
            )
        parent_by_child[link.child_pid] = link
    for child in parent_by_child:
        seen: set[int] = set()
        cursor = child
        while cursor in parent_by_child:
            if cursor in seen:
                raise PilotTaskAncestryNormalizationError(
                    "verified parent links contain a cycle"
                )
            seen.add(cursor)
            cursor = parent_by_child[cursor].parent_pid

    process_ids: dict[int, str] = {}
    identity_kinds: dict[int, ProcessIdentityKind] = {}
    canonical: dict[int, str | None] = {}
    for tgid in sorted(set(tgid_by_pid.values())):
        if tgid in anchors:
            anchor = anchors[tgid]
            kind = ProcessIdentityKind.VERIFIED_ANCHOR
            identity = f"linux-process:{boot_id}:{tgid}:start:{anchor.process_start_ticks}"
        elif tgid in births:
            kind = ProcessIdentityKind.FORK_BORN
            source = f"birth-source:{scope_normalization.process_stream_sha256}:" if host_scope else ""
            identity = f"linux-process:{boot_id}:{tgid}:{source}fork:{births[tgid][0]}"
        else:
            kind = ProcessIdentityKind.UNRESOLVED_ROOT
            identity = None
        source = f":source:{scope_normalization.process_stream_sha256}" if host_scope else ""
        process_ids[tgid] = identity or f"observed-process:{boot_id}:{tgid}{source}"
        identity_kinds[tgid] = kind
        canonical[tgid] = identity

    tasks = []
    for pid in sorted(sequences_by_pid):
        tgid = tgid_by_pid.get(pid)
        classification = (
            TaskClassification.UNRESOLVED if tgid is None
            else TaskClassification.PROCESS_LEADER if pid == tgid
            else TaskClassification.THREAD
        )
        process_id = process_ids.get(tgid) if tgid is not None else None
        birth = births.get(pid)
        seqs = sequences_by_pid[pid]
        tasks.append(LinuxTaskObservation(
            _task_id(boot_id, pid, tgid), pid, tgid, classification, process_id,
            birth[0] if birth else None, birth[1] if birth else None,
            min(seqs), max(seqs), tuple(sorted(roles_by_pid[pid], key=lambda x: x.value)),
        ))

    tasks_by_group: dict[int, list[LinuxTaskObservation]] = {}
    for task in tasks:
        if task.tgid is not None:
            tasks_by_group.setdefault(task.tgid, []).append(task)
    processes = []
    for tgid in sorted(process_ids):
        parent_process_id = None
        birth = births.get(tgid)
        if birth is not None:
            parent_tgid = birth[2]
            parent_process_id = process_ids.get(parent_tgid)
        members = tasks_by_group.get(tgid, [])
        roles = {role for task in members for role in task.scope_roles}
        processes.append(LinuxProcessObservation(
            process_ids[tgid], tgid, identity_kinds[tgid], canonical[tgid],
            parent_process_id, tuple(task.task_id for task in members),
            tuple(executions_by_tgid.get(tgid, ())),
            tuple(sorted(roles, key=lambda x: x.value)),
        ))
    candidates = tuple(
        item.process_id for item in processes
        if item.identity_kind is not ProcessIdentityKind.UNRESOLVED_ROOT
    )
    normalized_parent_links = tuple(
        NormalizedVerifiedProcessParentLink(
            process_ids[link.child_pid],
            process_ids[link.parent_pid],
            link.child_pid,
            link.parent_pid,
            link.relation_role,
        )
        for link in sorted(
            verified_parent_links,
            key=lambda item: (item.child_pid, item.parent_pid, item.relation_role),
        )
    )
    context = materialized[0]
    return PilotTaskAncestryNormalization(
        scope_normalization.run_id, boot_id, context.sensor_instance_id,
        scope_normalization.process_stream_sha256, tuple(tasks), tuple(processes), candidates,
        normalized_parent_links,
        HOST_TASK_ANCESTRY_SCHEMA_V01 if isinstance(scope_normalization, HostProcessScopeNormalization)
        else PILOT_TASK_ANCESTRY_SCHEMA_V02 if normalized_parent_links
        else PILOT_TASK_ANCESTRY_SCHEMA_V01,
    )
