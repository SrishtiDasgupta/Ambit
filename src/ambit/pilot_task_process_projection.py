"""Auditable task/process projection before final job-graph construction."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .pilot_process_scope_normalizer import ProcessScopeRole
from .pilot_task_ancestry_normalizer import (
    PilotTaskAncestryNormalization,
    ProcessIdentityKind,
    TaskClassification,
)


PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V01 = (
    "ambit.pilot-task-process-projection/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotTaskProcessProjectionError(ValueError):
    """Raised when task/process evidence cannot be projected without guessing."""


class ProjectionIdentityBasis(str, enum.Enum):
    VERIFIED_START = "verified-start"
    FORK_BIRTH = "fork-birth"
    OBSERVED_SPAN = "observed-span"


class ProjectionDisposition(str, enum.Enum):
    CONFIRMED = "confirmed"
    PROVISIONAL = "provisional"
    UNRESOLVED = "unresolved"


class ExecutableVertexDisposition(str, enum.Enum):
    NOT_PROJECTED_INSUFFICIENT_IDENTITY = "not-projected-insufficient-identity"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise PilotTaskProcessProjectionError(f"{field} must be non-empty")


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PilotTaskProcessProjectionError(f"{field} must be positive")


def _basis_and_disposition(
    basis: ProjectionIdentityBasis, disposition: ProjectionDisposition
) -> None:
    if not isinstance(basis, ProjectionIdentityBasis):
        raise PilotTaskProcessProjectionError("identity basis is invalid")
    expected = (
        ProjectionDisposition.PROVISIONAL
        if basis is ProjectionIdentityBasis.OBSERVED_SPAN
        else ProjectionDisposition.CONFIRMED
    )
    if disposition is not expected:
        raise PilotTaskProcessProjectionError(
            "identity basis and disposition disagree"
        )


def _scope_roles(value: tuple[ProcessScopeRole, ...]) -> None:
    if (
        not isinstance(value, tuple)
        or not value
        or not all(isinstance(item, ProcessScopeRole) for item in value)
        or len(value) != len(set(value))
    ):
        raise PilotTaskProcessProjectionError("scope roles are invalid")


@dataclass(frozen=True)
class ProjectedTaskVertex:
    task_vertex_id: str
    source_task_id: str
    pid: int
    tgid: int | None
    classification: TaskClassification
    identity_basis: ProjectionIdentityBasis
    disposition: ProjectionDisposition
    reason: str
    first_sequence: int
    last_sequence: int
    scope_roles: tuple[ProcessScopeRole, ...]

    def __post_init__(self) -> None:
        _text(self.task_vertex_id, "task_vertex_id")
        _text(self.source_task_id, "source_task_id")
        _positive(self.pid, "pid")
        if self.tgid is not None:
            _positive(self.tgid, "tgid")
        if not isinstance(self.classification, TaskClassification):
            raise PilotTaskProcessProjectionError("task classification is invalid")
        if self.classification is TaskClassification.PROCESS_LEADER and self.tgid != self.pid:
            raise PilotTaskProcessProjectionError("process leader must have PID equal TGID")
        if self.classification is TaskClassification.THREAD and (
            self.tgid is None or self.tgid == self.pid
        ):
            raise PilotTaskProcessProjectionError("thread must have distinct PID and TGID")
        if self.classification is TaskClassification.UNRESOLVED and self.tgid is not None:
            raise PilotTaskProcessProjectionError("unresolved task cannot have TGID")
        _basis_and_disposition(self.identity_basis, self.disposition)
        _text(self.reason, "reason")
        _positive(self.first_sequence, "first_sequence")
        _positive(self.last_sequence, "last_sequence")
        if self.last_sequence < self.first_sequence:
            raise PilotTaskProcessProjectionError("task sequence span is reversed")
        _scope_roles(self.scope_roles)


@dataclass(frozen=True)
class ProjectedProcessVertex:
    process_vertex_id: str
    source_process_id: str
    tgid: int
    identity_basis: ProjectionIdentityBasis
    disposition: ProjectionDisposition
    reason: str
    scope_roles: tuple[ProcessScopeRole, ...]

    def __post_init__(self) -> None:
        _text(self.process_vertex_id, "process_vertex_id")
        _text(self.source_process_id, "source_process_id")
        _positive(self.tgid, "tgid")
        _basis_and_disposition(self.identity_basis, self.disposition)
        _text(self.reason, "reason")
        _scope_roles(self.scope_roles)


@dataclass(frozen=True)
class ProjectedTaskProcessMembership:
    task_vertex_id: str
    process_vertex_id: str | None
    disposition: ProjectionDisposition
    reason: str

    def __post_init__(self) -> None:
        _text(self.task_vertex_id, "task_vertex_id")
        if self.process_vertex_id is None:
            if self.disposition is not ProjectionDisposition.UNRESOLVED:
                raise PilotTaskProcessProjectionError(
                    "missing process requires unresolved membership"
                )
        else:
            _text(self.process_vertex_id, "process_vertex_id")
            if self.disposition is ProjectionDisposition.UNRESOLVED:
                raise PilotTaskProcessProjectionError(
                    "resolved membership cannot be unresolved"
                )
        _text(self.reason, "reason")


@dataclass(frozen=True)
class ProjectedTaskFork:
    source_sequence: int
    parent_pid: int
    child_pid: int
    parent_task_vertex_id: str | None
    child_task_vertex_id: str
    disposition: ProjectionDisposition
    reason: str

    def __post_init__(self) -> None:
        _positive(self.source_sequence, "source_sequence")
        _positive(self.parent_pid, "parent_pid")
        _positive(self.child_pid, "child_pid")
        _text(self.child_task_vertex_id, "child_task_vertex_id")
        if self.parent_task_vertex_id is None:
            if self.disposition is not ProjectionDisposition.UNRESOLVED:
                raise PilotTaskProcessProjectionError(
                    "missing fork parent requires unresolved disposition"
                )
        else:
            _text(self.parent_task_vertex_id, "parent_task_vertex_id")
            if self.disposition is ProjectionDisposition.UNRESOLVED:
                raise PilotTaskProcessProjectionError(
                    "resolved fork cannot be unresolved"
                )
        _text(self.reason, "reason")


@dataclass(frozen=True)
class ProjectedProcessSpawn:
    source_sequence: int
    parent_tgid: int | None
    child_tgid: int
    parent_process_vertex_id: str | None
    child_process_vertex_id: str
    disposition: ProjectionDisposition
    reason: str

    def __post_init__(self) -> None:
        _positive(self.source_sequence, "source_sequence")
        if self.parent_tgid is not None:
            _positive(self.parent_tgid, "parent_tgid")
        _positive(self.child_tgid, "child_tgid")
        _text(self.child_process_vertex_id, "child_process_vertex_id")
        if self.parent_process_vertex_id is None:
            if self.disposition is not ProjectionDisposition.UNRESOLVED:
                raise PilotTaskProcessProjectionError(
                    "missing process parent requires unresolved disposition"
                )
        else:
            _text(self.parent_process_vertex_id, "parent_process_vertex_id")
            if self.parent_tgid is None or self.disposition is ProjectionDisposition.UNRESOLVED:
                raise PilotTaskProcessProjectionError("resolved spawn is inconsistent")
        _text(self.reason, "reason")


@dataclass(frozen=True)
class ProjectedTaskExecObservation:
    source_sequence: int
    calling_task_pid: int
    resulting_pid: int
    task_vertex_id: str
    process_vertex_id: str
    observed_filename: bytes
    filename_truncated: bool
    executable_path: str | None
    disposition: ProjectionDisposition
    executable_vertex_id: None
    executable_vertex_disposition: ExecutableVertexDisposition
    reason: str
    scope_role: ProcessScopeRole

    def __post_init__(self) -> None:
        _positive(self.source_sequence, "source_sequence")
        _positive(self.calling_task_pid, "calling_task_pid")
        _positive(self.resulting_pid, "resulting_pid")
        _text(self.task_vertex_id, "task_vertex_id")
        _text(self.process_vertex_id, "process_vertex_id")
        if not isinstance(self.observed_filename, bytes):
            raise PilotTaskProcessProjectionError("observed filename must be bytes")
        if not isinstance(self.filename_truncated, bool):
            raise PilotTaskProcessProjectionError("filename_truncated must be bool")
        if self.executable_path is not None:
            _text(self.executable_path, "executable_path")
        if self.disposition not in (
            ProjectionDisposition.CONFIRMED, ProjectionDisposition.PROVISIONAL
        ):
            raise PilotTaskProcessProjectionError("exec disposition is invalid")
        if self.executable_vertex_id is not None:
            raise PilotTaskProcessProjectionError("executable vertex is unsupported")
        if (
            self.executable_vertex_disposition
            is not ExecutableVertexDisposition.NOT_PROJECTED_INSUFFICIENT_IDENTITY
        ):
            raise PilotTaskProcessProjectionError(
                "executable disposition is invalid"
            )
        _text(self.reason, "reason")
        if not isinstance(self.scope_role, ProcessScopeRole):
            raise PilotTaskProcessProjectionError("exec scope role is invalid")


@dataclass(frozen=True)
class PilotTaskProcessProjection:
    run_id: str
    boot_id: str
    source_task_ancestry_sha256: str
    task_vertices: tuple[ProjectedTaskVertex, ...]
    process_vertices: tuple[ProjectedProcessVertex, ...]
    memberships: tuple[ProjectedTaskProcessMembership, ...]
    task_forks: tuple[ProjectedTaskFork, ...]
    process_spawns: tuple[ProjectedProcessSpawn, ...]
    exec_observations: tuple[ProjectedTaskExecObservation, ...]
    strong_process_candidates: tuple[str, ...]
    schema_version: str = PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V01:
            raise PilotTaskProcessProjectionError("unsupported projection schema")
        if not isinstance(self.run_id, str) or not self.run_id:
            raise PilotTaskProcessProjectionError("run_id must be non-empty")
        if not _SHA256.fullmatch(self.source_task_ancestry_sha256):
            raise PilotTaskProcessProjectionError("source digest must be SHA-256")
        groups = (
            (self.task_vertices, ProjectedTaskVertex, "task vertices"),
            (self.process_vertices, ProjectedProcessVertex, "process vertices"),
            (self.memberships, ProjectedTaskProcessMembership, "memberships"),
            (self.task_forks, ProjectedTaskFork, "task forks"),
            (self.process_spawns, ProjectedProcessSpawn, "process spawns"),
            (self.exec_observations, ProjectedTaskExecObservation, "exec observations"),
        )
        for values, expected, name in groups:
            if not isinstance(values, tuple) or not all(
                isinstance(item, expected) for item in values
            ):
                raise PilotTaskProcessProjectionError(f"{name} are invalid")
        task_ids = [item.task_vertex_id for item in self.task_vertices]
        process_ids = [item.process_vertex_id for item in self.process_vertices]
        source_tasks = [item.source_task_id for item in self.task_vertices]
        source_processes = [item.source_process_id for item in self.process_vertices]
        for name, values in (
            ("task vertex", task_ids), ("process vertex", process_ids),
            ("source task", source_tasks), ("source process", source_processes),
        ):
            if len(values) != len(set(values)):
                raise PilotTaskProcessProjectionError(f"duplicate {name}")
        task_set, process_set = set(task_ids), set(process_ids)
        if len(self.memberships) != len(task_ids):
            raise PilotTaskProcessProjectionError("every task requires one membership")
        if {item.task_vertex_id for item in self.memberships} != task_set:
            raise PilotTaskProcessProjectionError("task membership accounting is incomplete")
        if any(
            item.process_vertex_id is not None
            and item.process_vertex_id not in process_set
            for item in self.memberships
        ):
            raise PilotTaskProcessProjectionError("membership has unknown process")
        if any(item.child_task_vertex_id not in task_set for item in self.task_forks):
            raise PilotTaskProcessProjectionError("task fork has unknown child")
        if any(
            item.parent_task_vertex_id is not None
            and item.parent_task_vertex_id not in task_set
            for item in self.task_forks
        ):
            raise PilotTaskProcessProjectionError("task fork has unknown parent")
        if any(item.child_process_vertex_id not in process_set for item in self.process_spawns):
            raise PilotTaskProcessProjectionError("process spawn has unknown child")
        if any(
            item.parent_process_vertex_id is not None
            and item.parent_process_vertex_id not in process_set
            for item in self.process_spawns
        ):
            raise PilotTaskProcessProjectionError("process spawn has unknown parent")
        if any(
            item.task_vertex_id not in task_set or item.process_vertex_id not in process_set
            for item in self.exec_observations
        ):
            raise PilotTaskProcessProjectionError("exec has unknown endpoint")
        if (
            not isinstance(self.strong_process_candidates, tuple)
            or len(self.strong_process_candidates)
            != len(set(self.strong_process_candidates))
            or not set(self.strong_process_candidates).issubset(process_set)
        ):
            raise PilotTaskProcessProjectionError("candidate process is unknown")
        confirmed_processes = {
            item.process_vertex_id for item in self.process_vertices
            if item.disposition is ProjectionDisposition.CONFIRMED
        }
        if not set(self.strong_process_candidates).issubset(confirmed_processes):
            raise PilotTaskProcessProjectionError("candidate process is provisional")


def _task_basis(task, process) -> ProjectionIdentityBasis:
    if (
        process is not None
        and task.classification is TaskClassification.PROCESS_LEADER
        and process.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
    ):
        return ProjectionIdentityBasis.VERIFIED_START
    if task.birth_sequence is not None:
        return ProjectionIdentityBasis.FORK_BIRTH
    return ProjectionIdentityBasis.OBSERVED_SPAN


def _basis_disposition(basis: ProjectionIdentityBasis) -> ProjectionDisposition:
    return (
        ProjectionDisposition.PROVISIONAL
        if basis is ProjectionIdentityBasis.OBSERVED_SPAN
        else ProjectionDisposition.CONFIRMED
    )


def _task_vertex_id(task, basis: ProjectionIdentityBasis, process, boot_id: str) -> str:
    if basis is ProjectionIdentityBasis.VERIFIED_START:
        assert process is not None and process.canonical_identity is not None
        start = process.canonical_identity.rsplit(":start:", 1)[1]
        return f"linux-task:{boot_id}:{task.pid}:start:{start}"
    if basis is ProjectionIdentityBasis.FORK_BIRTH:
        return f"linux-task:{boot_id}:{task.pid}:fork:{task.birth_sequence}"
    return (
        f"observed-linux-task:{boot_id}:{task.pid}:"
        f"{task.tgid}:span:{task.first_sequence}-{task.last_sequence}"
    )


def project_pilot_tasks_and_processes(
    *,
    ancestry: PilotTaskAncestryNormalization,
    source_task_ancestry_sha256: str,
) -> PilotTaskProcessProjection:
    """Account for every task/process fact without claiming a final job graph."""

    if not isinstance(ancestry, PilotTaskAncestryNormalization):
        raise TypeError("ancestry must be PilotTaskAncestryNormalization")
    if not isinstance(source_task_ancestry_sha256, str) or not _SHA256.fullmatch(
        source_task_ancestry_sha256
    ):
        raise PilotTaskProcessProjectionError("source digest must be SHA-256")

    processes_by_source = {item.process_id: item for item in ancestry.processes}
    tasks_by_pid = {item.pid: item for item in ancestry.tasks}
    task_vertices = []
    task_vertex_by_source = {}
    for task in ancestry.tasks:
        process = (
            processes_by_source.get(task.process_id)
            if task.process_id is not None else None
        )
        if task.process_id is not None and process is None:
            raise PilotTaskProcessProjectionError("task names an unknown thread group")
        basis = _task_basis(task, process)
        disposition = _basis_disposition(basis)
        reason = (
            "identity is bound to verified process start time"
            if basis is ProjectionIdentityBasis.VERIFIED_START
            else "identity is bound to the observed fork birth sequence"
            if basis is ProjectionIdentityBasis.FORK_BIRTH
            else "identity is an observed PID/TGID span; PID reuse cannot be excluded"
        )
        vertex = ProjectedTaskVertex(
            _task_vertex_id(task, basis, process, ancestry.boot_id),
            task.task_id, task.pid, task.tgid,
            task.classification, basis, disposition, reason, task.first_sequence,
            task.last_sequence, task.scope_roles,
        )
        task_vertices.append(vertex)
        task_vertex_by_source[task.task_id] = vertex

    process_vertices = []
    process_vertex_by_source = {}
    for process in ancestry.processes:
        if process.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR:
            basis = ProjectionIdentityBasis.VERIFIED_START
            reason = "process identity is bound to independently verified start time"
        elif process.identity_kind is ProcessIdentityKind.FORK_BORN:
            basis = ProjectionIdentityBasis.FORK_BIRTH
            reason = "process identity is bound to fork birth and later leader observation"
        else:
            basis = ProjectionIdentityBasis.OBSERVED_SPAN
            reason = "process root was observed without a reuse-safe birth anchor"
        vertex = ProjectedProcessVertex(
            process.process_id, process.process_id, process.tgid, basis,
            _basis_disposition(basis), reason, process.scope_roles,
        )
        process_vertices.append(vertex)
        process_vertex_by_source[process.process_id] = vertex

    memberships = []
    for task in ancestry.tasks:
        task_vertex = task_vertex_by_source[task.task_id]
        process_vertex = (
            process_vertex_by_source.get(task.process_id)
            if task.process_id is not None else None
        )
        if process_vertex is None:
            memberships.append(ProjectedTaskProcessMembership(
                task_vertex.task_vertex_id, None, ProjectionDisposition.UNRESOLVED,
                "task thread-group membership is not observed",
            ))
            continue
        disposition = (
            ProjectionDisposition.CONFIRMED
            if task_vertex.disposition is ProjectionDisposition.CONFIRMED
            and process_vertex.disposition is ProjectionDisposition.CONFIRMED
            else ProjectionDisposition.PROVISIONAL
        )
        reason = (
            "PID/TGID observation binds task to thread group"
            if disposition is ProjectionDisposition.CONFIRMED
            else "PID/TGID membership is observed but PID reuse cannot be excluded"
        )
        memberships.append(ProjectedTaskProcessMembership(
            task_vertex.task_vertex_id, process_vertex.process_vertex_id,
            disposition, reason,
        ))

    task_forks = []
    for child in ancestry.tasks:
        if child.birth_sequence is None or child.parent_pid is None:
            continue
        child_vertex = task_vertex_by_source[child.task_id]
        parent = tasks_by_pid.get(child.parent_pid)
        parent_vertex = (
            task_vertex_by_source[parent.task_id] if parent is not None else None
        )
        if parent_vertex is None:
            disposition = ProjectionDisposition.UNRESOLVED
            reason = "fork parent task was not observed"
        elif parent_vertex.disposition is ProjectionDisposition.PROVISIONAL:
            disposition = ProjectionDisposition.PROVISIONAL
            reason = "fork is observed but parent task identity is provisional"
        else:
            disposition = ProjectionDisposition.CONFIRMED
            reason = "fork event binds the observed parent and child tasks"
        task_forks.append(ProjectedTaskFork(
            child.birth_sequence, child.parent_pid, child.pid,
            parent_vertex.task_vertex_id if parent_vertex else None,
            child_vertex.task_vertex_id, disposition, reason,
        ))

    process_spawns = []
    for process in ancestry.processes:
        if process.parent_process_id is None:
            continue
        child_vertex = process_vertex_by_source[process.process_id]
        parent_vertex = process_vertex_by_source.get(process.parent_process_id)
        leader = tasks_by_pid[process.tgid]
        if leader.birth_sequence is None:
            raise PilotTaskProcessProjectionError("process parent lacks fork sequence")
        if parent_vertex is None:
            disposition = ProjectionDisposition.UNRESOLVED
            reason = "parent process identity is absent"
            parent_tgid = None
        else:
            parent_tgid = parent_vertex.tgid
            disposition = (
                ProjectionDisposition.CONFIRMED
                if parent_vertex.disposition is ProjectionDisposition.CONFIRMED
                and child_vertex.disposition is ProjectionDisposition.CONFIRMED
                else ProjectionDisposition.PROVISIONAL
            )
            reason = (
                "fork plus leader observation establishes process spawn"
                if disposition is ProjectionDisposition.CONFIRMED
                else "process spawn is observed but one endpoint identity is provisional"
            )
        process_spawns.append(ProjectedProcessSpawn(
            leader.birth_sequence, parent_tgid, process.tgid,
            parent_vertex.process_vertex_id if parent_vertex else None,
            child_vertex.process_vertex_id, disposition, reason,
        ))

    execs = []
    task_vertex_by_pid = {
        item.pid: item for item in task_vertices
    }
    for process in ancestry.processes:
        process_vertex = process_vertex_by_source[process.process_id]
        for execution in process.executions:
            task_vertex = task_vertex_by_pid.get(execution.calling_task_pid)
            if task_vertex is None:
                raise PilotTaskProcessProjectionError("exec calling task is absent")
            disposition = (
                ProjectionDisposition.CONFIRMED
                if task_vertex.disposition is ProjectionDisposition.CONFIRMED
                else ProjectionDisposition.PROVISIONAL
            )
            execs.append(ProjectedTaskExecObservation(
                execution.source_sequence, execution.calling_task_pid,
                execution.resulting_pid, task_vertex.task_vertex_id,
                process_vertex.process_vertex_id, execution.observed_filename,
                execution.filename_truncated, execution.executable_path,
                disposition, None,
                ExecutableVertexDisposition.NOT_PROJECTED_INSUFFICIENT_IDENTITY,
                "an observed path is not stable executable content identity",
                execution.scope_role,
            ))

    candidates = tuple(
        process_vertex_by_source[source].process_vertex_id
        for source in ancestry.graph_process_candidates
    )
    return PilotTaskProcessProjection(
        ancestry.run_id, ancestry.boot_id, source_task_ancestry_sha256,
        tuple(task_vertices), tuple(process_vertices), tuple(memberships),
        tuple(task_forks), tuple(process_spawns), tuple(execs), candidates,
    )
