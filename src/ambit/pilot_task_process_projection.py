"""Auditable task/process projection before final job-graph construction."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .pilot_process_scope_normalizer import ProcessScopeRole
from .host_process_scope import HostProcessScopeRole, ScopeRole, unresolved_scope_role
from .pilot_task_ancestry_normalizer import (
    HOST_TASK_ANCESTRY_SCHEMA_V01,
    PilotTaskAncestryNormalization,
    ProcessIdentityKind,
    TaskClassification,
)


PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02 = (
    "ambit.pilot-task-process-projection/v0.2"
)
PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03 = (
    "ambit.pilot-task-process-projection/v0.3"
)
HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01 = "ambit.host-task-process-projection/v0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotTaskProcessProjectionError(ValueError):
    """Raised when task/process evidence cannot be projected without guessing."""


class ProjectionIdentityStatus(str, enum.Enum):
    VERIFIED_START = "verified-start"
    OBSERVED_BIRTH = "observed-birth"
    BIRTH_NOT_OBSERVED = "birth-not-observed"


class ProjectionObservationStatus(str, enum.Enum):
    DIRECTLY_OBSERVED = "directly-observed"
    DERIVED = "derived"
    NOT_OBSERVED = "not-observed"


class ProjectionEndpointBindingStatus(str, enum.Enum):
    CONFIRMED = "confirmed"
    PROVISIONAL = "provisional"
    UNRESOLVED = "unresolved"


class ProjectionScopeClassificationStatus(str, enum.Enum):
    VERIFIED = "verified"
    MIXED = "mixed"
    UNCLASSIFIED = "unclassified"


class ExecutableVertexDisposition(str, enum.Enum):
    NOT_PROJECTED_INSUFFICIENT_IDENTITY = "not-projected-insufficient-identity"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise PilotTaskProcessProjectionError(f"{field} must be non-empty")


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PilotTaskProcessProjectionError(f"{field} must be positive")


def _identity_status(value: ProjectionIdentityStatus) -> None:
    if not isinstance(value, ProjectionIdentityStatus):
        raise PilotTaskProcessProjectionError("identity status is invalid")


def _scope_roles(value: tuple[ScopeRole, ...]) -> None:
    if (
        not isinstance(value, tuple)
        or not value
        or not all(isinstance(item, (ProcessScopeRole, HostProcessScopeRole)) for item in value)
        or len(value) != len(set(value))
    ):
        raise PilotTaskProcessProjectionError("scope roles are invalid")


def _classification_status(
    roles: tuple[ScopeRole, ...], status: ProjectionScopeClassificationStatus
) -> None:
    if not isinstance(status, ProjectionScopeClassificationStatus):
        raise PilotTaskProcessProjectionError("classification status is invalid")
    has_unclassified = any(unresolved_scope_role(role) for role in roles)
    has_verified = any(
        not unresolved_scope_role(role) for role in roles
    )
    expected = (
        ProjectionScopeClassificationStatus.MIXED
        if has_unclassified and has_verified
        else ProjectionScopeClassificationStatus.UNCLASSIFIED
        if has_unclassified
        else ProjectionScopeClassificationStatus.VERIFIED
    )
    if status is not expected:
        raise PilotTaskProcessProjectionError(
            "scope roles and classification status disagree"
        )


@dataclass(frozen=True)
class ProjectedTaskVertex:
    task_vertex_id: str
    source_task_id: str
    pid: int
    tgid: int | None
    classification: TaskClassification
    identity_status: ProjectionIdentityStatus
    scope_classification_status: ProjectionScopeClassificationStatus
    reason: str
    first_sequence: int
    last_sequence: int
    scope_roles: tuple[ScopeRole, ...]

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
        _identity_status(self.identity_status)
        _text(self.reason, "reason")
        _positive(self.first_sequence, "first_sequence")
        _positive(self.last_sequence, "last_sequence")
        if self.last_sequence < self.first_sequence:
            raise PilotTaskProcessProjectionError("task sequence span is reversed")
        _scope_roles(self.scope_roles)
        _classification_status(self.scope_roles, self.scope_classification_status)


@dataclass(frozen=True)
class ProjectedProcessVertex:
    process_vertex_id: str
    source_process_id: str
    tgid: int
    identity_status: ProjectionIdentityStatus
    scope_classification_status: ProjectionScopeClassificationStatus
    reason: str
    scope_roles: tuple[ScopeRole, ...]

    def __post_init__(self) -> None:
        _text(self.process_vertex_id, "process_vertex_id")
        _text(self.source_process_id, "source_process_id")
        _positive(self.tgid, "tgid")
        _identity_status(self.identity_status)
        _text(self.reason, "reason")
        _scope_roles(self.scope_roles)
        _classification_status(self.scope_roles, self.scope_classification_status)


@dataclass(frozen=True)
class ProjectedTaskProcessMembership:
    task_vertex_id: str
    process_vertex_id: str | None
    observation_status: ProjectionObservationStatus
    endpoint_binding_status: ProjectionEndpointBindingStatus
    reason: str

    def __post_init__(self) -> None:
        _text(self.task_vertex_id, "task_vertex_id")
        if not isinstance(self.observation_status, ProjectionObservationStatus):
            raise PilotTaskProcessProjectionError("membership observation is invalid")
        if not isinstance(
            self.endpoint_binding_status, ProjectionEndpointBindingStatus
        ):
            raise PilotTaskProcessProjectionError("membership binding is invalid")
        if self.process_vertex_id is None:
            if (
                self.observation_status is not ProjectionObservationStatus.NOT_OBSERVED
                or self.endpoint_binding_status
                is not ProjectionEndpointBindingStatus.UNRESOLVED
            ):
                raise PilotTaskProcessProjectionError(
                    "missing process requires unresolved membership"
                )
        else:
            _text(self.process_vertex_id, "process_vertex_id")
            if (
                self.observation_status
                is not ProjectionObservationStatus.DIRECTLY_OBSERVED
                or self.endpoint_binding_status
                is ProjectionEndpointBindingStatus.UNRESOLVED
            ):
                raise PilotTaskProcessProjectionError(
                    "resolved membership must be directly observed"
                )
        _text(self.reason, "reason")


@dataclass(frozen=True)
class ProjectedTaskFork:
    source_sequence: int
    parent_pid: int
    child_pid: int
    parent_task_vertex_id: str | None
    child_task_vertex_id: str
    observation_status: ProjectionObservationStatus
    endpoint_binding_status: ProjectionEndpointBindingStatus
    reason: str

    def __post_init__(self) -> None:
        _positive(self.source_sequence, "source_sequence")
        _positive(self.parent_pid, "parent_pid")
        _positive(self.child_pid, "child_pid")
        _text(self.child_task_vertex_id, "child_task_vertex_id")
        if self.observation_status is not ProjectionObservationStatus.DIRECTLY_OBSERVED:
            raise PilotTaskProcessProjectionError("task fork must be directly observed")
        if not isinstance(
            self.endpoint_binding_status, ProjectionEndpointBindingStatus
        ):
            raise PilotTaskProcessProjectionError("task fork binding is invalid")
        if self.parent_task_vertex_id is None:
            if (
                self.endpoint_binding_status
                is not ProjectionEndpointBindingStatus.UNRESOLVED
            ):
                raise PilotTaskProcessProjectionError(
                    "missing fork parent requires unresolved disposition"
                )
        else:
            _text(self.parent_task_vertex_id, "parent_task_vertex_id")
            if (
                self.endpoint_binding_status
                is ProjectionEndpointBindingStatus.UNRESOLVED
            ):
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
    observation_status: ProjectionObservationStatus
    endpoint_binding_status: ProjectionEndpointBindingStatus
    reason: str

    def __post_init__(self) -> None:
        _positive(self.source_sequence, "source_sequence")
        if self.parent_tgid is not None:
            _positive(self.parent_tgid, "parent_tgid")
        _positive(self.child_tgid, "child_tgid")
        _text(self.child_process_vertex_id, "child_process_vertex_id")
        if self.observation_status is not ProjectionObservationStatus.DERIVED:
            raise PilotTaskProcessProjectionError("process spawn must be derived")
        if not isinstance(
            self.endpoint_binding_status, ProjectionEndpointBindingStatus
        ):
            raise PilotTaskProcessProjectionError("process spawn binding is invalid")
        if self.parent_process_vertex_id is None:
            if (
                self.endpoint_binding_status
                is not ProjectionEndpointBindingStatus.UNRESOLVED
            ):
                raise PilotTaskProcessProjectionError(
                    "missing process parent requires unresolved disposition"
                )
        else:
            _text(self.parent_process_vertex_id, "parent_process_vertex_id")
            if (
                self.parent_tgid is None
                or self.endpoint_binding_status
                is ProjectionEndpointBindingStatus.UNRESOLVED
            ):
                raise PilotTaskProcessProjectionError("resolved spawn is inconsistent")
        _text(self.reason, "reason")


@dataclass(frozen=True)
class ProjectedVerifiedProcessParentLink:
    parent_tgid: int
    child_tgid: int
    parent_process_vertex_id: str
    child_process_vertex_id: str
    relation_role: str
    observation_status: ProjectionObservationStatus
    endpoint_binding_status: ProjectionEndpointBindingStatus
    reason: str

    def __post_init__(self) -> None:
        _positive(self.parent_tgid, "parent_tgid")
        _positive(self.child_tgid, "child_tgid")
        if self.parent_tgid == self.child_tgid:
            raise PilotTaskProcessProjectionError("verified parent link cannot be self-referential")
        _text(self.parent_process_vertex_id, "parent_process_vertex_id")
        _text(self.child_process_vertex_id, "child_process_vertex_id")
        _text(self.relation_role, "relation_role")
        if self.observation_status is not ProjectionObservationStatus.DIRECTLY_OBSERVED:
            raise PilotTaskProcessProjectionError(
                "verified parent link must be directly observed"
            )
        if self.endpoint_binding_status is ProjectionEndpointBindingStatus.UNRESOLVED:
            raise PilotTaskProcessProjectionError(
                "verified parent link must have resolved endpoints"
            )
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
    observation_status: ProjectionObservationStatus
    endpoint_binding_status: ProjectionEndpointBindingStatus
    executable_vertex_id: None
    executable_vertex_disposition: ExecutableVertexDisposition
    reason: str
    scope_role: ScopeRole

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
        if self.observation_status is not ProjectionObservationStatus.DIRECTLY_OBSERVED:
            raise PilotTaskProcessProjectionError("exec must be directly observed")
        if self.endpoint_binding_status not in (
            ProjectionEndpointBindingStatus.CONFIRMED,
            ProjectionEndpointBindingStatus.PROVISIONAL,
        ):
            raise PilotTaskProcessProjectionError("exec binding is invalid")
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
        if not isinstance(self.scope_role, (ProcessScopeRole, HostProcessScopeRole)):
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
    verified_parent_links: tuple[ProjectedVerifiedProcessParentLink, ...]
    exec_observations: tuple[ProjectedTaskExecObservation, ...]
    strong_process_candidates: tuple[str, ...]
    schema_version: str = PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02

    def __post_init__(self) -> None:
        if self.schema_version not in (
            PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02,
            PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03,
            HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01,
        ):
            raise PilotTaskProcessProjectionError("unsupported projection schema")
        if (
            self.schema_version == PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02
            and self.verified_parent_links
        ):
            raise PilotTaskProcessProjectionError(
                "v0.2 projection cannot contain verified parent links"
            )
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
            (
                self.verified_parent_links,
                ProjectedVerifiedProcessParentLink,
                "verified parent links",
            ),
            (self.exec_observations, ProjectedTaskExecObservation, "exec observations"),
        )
        for values, expected, name in groups:
            if not isinstance(values, tuple) or not all(
                isinstance(item, expected) for item in values
            ):
                raise PilotTaskProcessProjectionError(f"{name} are invalid")
        role_type = HostProcessScopeRole if self.schema_version == HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01 else ProcessScopeRole
        roles = [role for item in (*self.task_vertices, *self.process_vertices) for role in item.scope_roles]
        roles.extend(item.scope_role for item in self.exec_observations)
        if any(not isinstance(role, role_type) for role in roles):
            raise PilotTaskProcessProjectionError("projection scope roles disagree with schema")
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
        tasks_by_id = {item.task_vertex_id: item for item in self.task_vertices}
        processes_by_id = {
            item.process_vertex_id: item for item in self.process_vertices
        }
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
        for item in self.memberships:
            if item.process_vertex_id is None:
                continue
            expected = _binding_status(
                tasks_by_id[item.task_vertex_id].identity_status,
                processes_by_id[item.process_vertex_id].identity_status,
            )
            if item.endpoint_binding_status is not expected:
                raise PilotTaskProcessProjectionError(
                    "membership binding disagrees with endpoint identities"
                )
        if any(item.child_task_vertex_id not in task_set for item in self.task_forks):
            raise PilotTaskProcessProjectionError("task fork has unknown child")
        if any(
            item.parent_task_vertex_id is not None
            and item.parent_task_vertex_id not in task_set
            for item in self.task_forks
        ):
            raise PilotTaskProcessProjectionError("task fork has unknown parent")
        for item in self.task_forks:
            if item.parent_task_vertex_id is None:
                continue
            expected = _binding_status(
                tasks_by_id[item.parent_task_vertex_id].identity_status,
                tasks_by_id[item.child_task_vertex_id].identity_status,
            )
            if item.endpoint_binding_status is not expected:
                raise PilotTaskProcessProjectionError(
                    "task fork binding disagrees with endpoint identities"
                )
        if any(item.child_process_vertex_id not in process_set for item in self.process_spawns):
            raise PilotTaskProcessProjectionError("process spawn has unknown child")
        if any(
            item.parent_process_vertex_id is not None
            and item.parent_process_vertex_id not in process_set
            for item in self.process_spawns
        ):
            raise PilotTaskProcessProjectionError("process spawn has unknown parent")
        for item in self.process_spawns:
            if item.parent_process_vertex_id is None:
                continue
            expected = _binding_status(
                processes_by_id[item.parent_process_vertex_id].identity_status,
                processes_by_id[item.child_process_vertex_id].identity_status,
            )
            if item.endpoint_binding_status is not expected:
                raise PilotTaskProcessProjectionError(
                    "process spawn binding disagrees with endpoint identities"
                )
        for item in self.verified_parent_links:
            if (
                item.parent_process_vertex_id not in process_set
                or item.child_process_vertex_id not in process_set
            ):
                raise PilotTaskProcessProjectionError(
                    "verified parent link has unknown endpoint"
                )
            if (
                processes_by_id[item.parent_process_vertex_id].tgid
                != item.parent_tgid
                or processes_by_id[item.child_process_vertex_id].tgid
                != item.child_tgid
            ):
                raise PilotTaskProcessProjectionError(
                    "verified parent link TGID disagrees with endpoint"
                )
            expected = _binding_status(
                processes_by_id[item.parent_process_vertex_id].identity_status,
                processes_by_id[item.child_process_vertex_id].identity_status,
            )
            if item.endpoint_binding_status is not expected:
                raise PilotTaskProcessProjectionError(
                    "verified parent link binding disagrees with endpoint identities"
                )
        if any(
            item.task_vertex_id not in task_set or item.process_vertex_id not in process_set
            for item in self.exec_observations
        ):
            raise PilotTaskProcessProjectionError("exec has unknown endpoint")
        for item in self.exec_observations:
            expected = _binding_status(
                tasks_by_id[item.task_vertex_id].identity_status,
                processes_by_id[item.process_vertex_id].identity_status,
            )
            if item.endpoint_binding_status is not expected:
                raise PilotTaskProcessProjectionError(
                    "exec binding disagrees with endpoint identities"
                )
        if (
            not isinstance(self.strong_process_candidates, tuple)
            or len(self.strong_process_candidates)
            != len(set(self.strong_process_candidates))
            or not set(self.strong_process_candidates).issubset(process_set)
        ):
            raise PilotTaskProcessProjectionError("candidate process is unknown")
        strong_processes = {
            item.process_vertex_id for item in self.process_vertices
            if item.identity_status is not ProjectionIdentityStatus.BIRTH_NOT_OBSERVED
        }
        if not set(self.strong_process_candidates).issubset(strong_processes):
            raise PilotTaskProcessProjectionError("candidate process is provisional")


def _task_identity_status(task, process) -> ProjectionIdentityStatus:
    if (
        process is not None
        and task.classification is TaskClassification.PROCESS_LEADER
        and process.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
    ):
        return ProjectionIdentityStatus.VERIFIED_START
    if task.birth_sequence is not None:
        return ProjectionIdentityStatus.OBSERVED_BIRTH
    return ProjectionIdentityStatus.BIRTH_NOT_OBSERVED


def _binding_status(*statuses: ProjectionIdentityStatus) -> ProjectionEndpointBindingStatus:
    return (
        ProjectionEndpointBindingStatus.PROVISIONAL
        if ProjectionIdentityStatus.BIRTH_NOT_OBSERVED in statuses
        else ProjectionEndpointBindingStatus.CONFIRMED
    )


def _classification_for_roles(
    roles: tuple[ScopeRole, ...],
) -> ProjectionScopeClassificationStatus:
    has_unclassified = any(unresolved_scope_role(role) for role in roles)
    has_verified = any(
        not unresolved_scope_role(role) for role in roles
    )
    if has_unclassified and has_verified:
        return ProjectionScopeClassificationStatus.MIXED
    if has_unclassified:
        return ProjectionScopeClassificationStatus.UNCLASSIFIED
    return ProjectionScopeClassificationStatus.VERIFIED


def _task_vertex_id(
    task, identity_status: ProjectionIdentityStatus, process, boot_id: str, source_namespace: str | None = None,
) -> str:
    if identity_status is ProjectionIdentityStatus.VERIFIED_START:
        assert process is not None and process.canonical_identity is not None
        start = process.canonical_identity.rsplit(":start:", 1)[1]
        return f"linux-task:{boot_id}:{task.pid}:start:{start}"
    if identity_status is ProjectionIdentityStatus.OBSERVED_BIRTH:
        source = f"birth-source:{source_namespace}:" if source_namespace is not None else ""
        return f"linux-task:{boot_id}:{task.pid}:{source}fork:{task.birth_sequence}"
    source = f"source:{source_namespace}:" if source_namespace is not None else ""
    return (
        f"observed-linux-task:{boot_id}:{task.pid}:"
        f"{task.tgid}:{source}span:{task.first_sequence}-{task.last_sequence}"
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
        identity_status = _task_identity_status(task, process)
        reason = (
            "identity is bound to verified process start time"
            if identity_status is ProjectionIdentityStatus.VERIFIED_START
            else "identity is bound to the observed fork birth sequence"
            if identity_status is ProjectionIdentityStatus.OBSERVED_BIRTH
            else "birth was not observed; identity is limited to an observed PID/TGID span"
        )
        vertex = ProjectedTaskVertex(
            _task_vertex_id(task, identity_status, process, ancestry.boot_id,
                            ancestry.process_stream_sha256 if ancestry.schema_version == HOST_TASK_ANCESTRY_SCHEMA_V01 else None),
            task.task_id, task.pid, task.tgid,
            task.classification, identity_status,
            _classification_for_roles(task.scope_roles), reason, task.first_sequence,
            task.last_sequence, task.scope_roles,
        )
        task_vertices.append(vertex)
        task_vertex_by_source[task.task_id] = vertex

    process_vertices = []
    process_vertex_by_source = {}
    for process in ancestry.processes:
        if process.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR:
            identity_status = ProjectionIdentityStatus.VERIFIED_START
            reason = "process identity is bound to independently verified start time"
        elif process.identity_kind is ProcessIdentityKind.FORK_BORN:
            identity_status = ProjectionIdentityStatus.OBSERVED_BIRTH
            reason = "process identity is bound to fork birth and later leader observation"
        else:
            identity_status = ProjectionIdentityStatus.BIRTH_NOT_OBSERVED
            reason = "process root was observed but its birth was not observed"
        vertex = ProjectedProcessVertex(
            process.process_id, process.process_id, process.tgid, identity_status,
            _classification_for_roles(process.scope_roles), reason,
            process.scope_roles,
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
                task_vertex.task_vertex_id, None,
                ProjectionObservationStatus.NOT_OBSERVED,
                ProjectionEndpointBindingStatus.UNRESOLVED,
                "task thread-group membership is not observed",
            ))
            continue
        binding = _binding_status(
            task_vertex.identity_status, process_vertex.identity_status
        )
        reason = (
            "PID/TGID membership is directly observed with strong endpoint identities"
            if binding is ProjectionEndpointBindingStatus.CONFIRMED
            else "PID/TGID membership is directly observed but an endpoint identity lacks a birth anchor"
        )
        memberships.append(ProjectedTaskProcessMembership(
            task_vertex.task_vertex_id, process_vertex.process_vertex_id,
            ProjectionObservationStatus.DIRECTLY_OBSERVED, binding, reason,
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
            binding = ProjectionEndpointBindingStatus.UNRESOLVED
            reason = "fork event is directly observed but its parent endpoint is absent"
        else:
            binding = _binding_status(
                parent_vertex.identity_status, child_vertex.identity_status
            )
            reason = (
                "fork event is directly observed with strong endpoint identities"
                if binding is ProjectionEndpointBindingStatus.CONFIRMED
                else "fork event is directly observed but an endpoint identity lacks a birth anchor"
            )
        task_forks.append(ProjectedTaskFork(
            child.birth_sequence, child.parent_pid, child.pid,
            parent_vertex.task_vertex_id if parent_vertex else None,
            child_vertex.task_vertex_id,
            ProjectionObservationStatus.DIRECTLY_OBSERVED, binding, reason,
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
            binding = ProjectionEndpointBindingStatus.UNRESOLVED
            reason = "parent process identity is absent"
            parent_tgid = None
        else:
            parent_tgid = parent_vertex.tgid
            binding = _binding_status(
                parent_vertex.identity_status, child_vertex.identity_status
            )
            reason = (
                "process spawn is derived from fork plus leader observation with strong endpoints"
                if binding is ProjectionEndpointBindingStatus.CONFIRMED
                else "process spawn is derived but an endpoint identity lacks a birth anchor"
            )
        process_spawns.append(ProjectedProcessSpawn(
            leader.birth_sequence, parent_tgid, process.tgid,
            parent_vertex.process_vertex_id if parent_vertex else None,
            child_vertex.process_vertex_id, ProjectionObservationStatus.DERIVED,
            binding, reason,
        ))

    verified_parent_links = []
    for link in ancestry.verified_parent_links:
        parent_vertex = process_vertex_by_source.get(link.parent_process_id)
        child_vertex = process_vertex_by_source.get(link.child_process_id)
        if parent_vertex is None or child_vertex is None:
            raise PilotTaskProcessProjectionError(
                "verified parent link names an unknown process"
            )
        binding = _binding_status(
            parent_vertex.identity_status, child_vertex.identity_status
        )
        verified_parent_links.append(ProjectedVerifiedProcessParentLink(
            link.parent_tgid,
            link.child_tgid,
            parent_vertex.process_vertex_id,
            child_vertex.process_vertex_id,
            link.relation_role,
            ProjectionObservationStatus.DIRECTLY_OBSERVED,
            binding,
            "immediate parent relationship is bound by stable pre-trace process evidence",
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
            binding = _binding_status(
                task_vertex.identity_status, process_vertex.identity_status
            )
            execs.append(ProjectedTaskExecObservation(
                execution.source_sequence, execution.calling_task_pid,
                execution.resulting_pid, task_vertex.task_vertex_id,
                process_vertex.process_vertex_id, execution.observed_filename,
                execution.filename_truncated, execution.executable_path,
                ProjectionObservationStatus.DIRECTLY_OBSERVED, binding, None,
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
        tuple(task_forks), tuple(process_spawns), tuple(verified_parent_links),
        tuple(execs), candidates,
        HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01 if ancestry.schema_version == HOST_TASK_ANCESTRY_SCHEMA_V01
        else PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03 if verified_parent_links
        else PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02,
    )
