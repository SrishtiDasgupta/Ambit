"""Condition-blind, run-scoped facts supplied to workflow controllers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from .workflow_tool_protocol import WorkflowToolContract


WORKFLOW_RUNTIME_FACTS_SCHEMA_V02 = "ambit.workflow-runtime-facts/v0.2"
_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class WorkflowRuntimeFactsError(ValueError):
    """Raised when runtime facts are ambiguous or exceed their contract."""


def _token(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise WorkflowRuntimeFactsError(f"{field} must be a canonical token")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise WorkflowRuntimeFactsError(f"{field} must be a SHA-256 digest")


def _absolute_path(value: object, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise WorkflowRuntimeFactsError(f"{field} must be a normalized absolute path")
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        raise WorkflowRuntimeFactsError(f"{field} must be a normalized absolute path")


def _inside(path: str, root: str) -> bool:
    try:
        PurePosixPath(path).relative_to(PurePosixPath(root))
    except ValueError:
        return False
    return path != root


@dataclass(frozen=True)
class WorkflowArtifactBinding:
    """One logical artifact mapped to a controller-visible canonical path."""

    artifact_id: str
    path: str
    writable: bool
    sha256: str | None

    def __post_init__(self) -> None:
        _token(self.artifact_id, "artifact_id")
        _absolute_path(self.path, "artifact path")
        if not isinstance(self.writable, bool):
            raise WorkflowRuntimeFactsError("artifact writable flag is invalid")
        if self.writable:
            if self.sha256 is not None:
                raise WorkflowRuntimeFactsError(
                    "writable artifact cannot have a preregistered digest"
                )
        else:
            _digest(self.sha256, "immutable artifact sha256")


@dataclass(frozen=True)
class WorkflowResourceEnvelope:
    """Execution limits shared by controllers, distinct from scientific permissions.

    Nodes and MPI ranks are ceilings. CPU count per task, memory per node, GPU
    count and time limit are fixed executor settings, not observed allocations.
    """

    nodes: int
    mpi_ranks: int
    cpus_per_task: int
    memory_per_node_mib: int
    time_limit_seconds: int
    gpu_count: int
    min_nodes: int = 1

    def __post_init__(self) -> None:
        for field, value, minimum in (
            ("nodes", self.nodes, 1),
            ("mpi_ranks", self.mpi_ranks, 1),
            ("cpus_per_task", self.cpus_per_task, 1),
            ("memory_per_node_mib", self.memory_per_node_mib, 1),
            ("time_limit_seconds", self.time_limit_seconds, 1),
            ("gpu_count", self.gpu_count, 0),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                raise WorkflowRuntimeFactsError(f"{field} is invalid")
        if (type(self.min_nodes) is not int or not 1 <= self.min_nodes <= self.nodes
                or self.mpi_ranks < self.min_nodes):
            raise WorkflowRuntimeFactsError("minimum node count is invalid")

    def accepts_topology(self, *, nodes: int, mpi_ranks: int) -> bool:
        """Check an explicit uniform request without making a platform claim."""
        return (
            type(nodes) is int and type(mpi_ranks) is int
            and self.min_nodes <= nodes <= self.nodes
            and nodes <= mpi_ranks <= self.mpi_ranks
            and mpi_ranks % nodes == 0
        )


@dataclass(frozen=True)
class WorkflowRuntimeFacts:
    """Immutable, profile-blind facts materialized before controller execution."""

    run_id: str
    task_id: str
    workspace_path: str
    scratch_path: str
    artifacts: tuple[WorkflowArtifactBinding, ...]
    resources: WorkflowResourceEnvelope
    validator_sha256: str
    system_prompt_sha256: str
    task_prompt_sha256: str
    tool_contract_sha256: str
    state_machine_sha256: str
    schema_version: str = WORKFLOW_RUNTIME_FACTS_SCHEMA_V02

    def __post_init__(self) -> None:
        _token(self.run_id, "run_id")
        _token(self.task_id, "task_id")
        _absolute_path(self.workspace_path, "workspace_path")
        _absolute_path(self.scratch_path, "scratch_path")
        if self.workspace_path == self.scratch_path:
            raise WorkflowRuntimeFactsError("workspace and scratch must differ")
        if _inside(self.workspace_path, self.scratch_path) or _inside(
            self.scratch_path, self.workspace_path
        ):
            raise WorkflowRuntimeFactsError(
                "workspace and scratch cannot contain one another"
            )
        if (
            not isinstance(self.artifacts, tuple)
            or any(not isinstance(item, WorkflowArtifactBinding) for item in self.artifacts)
            or tuple(item.artifact_id for item in self.artifacts)
            != tuple(sorted({item.artifact_id for item in self.artifacts}))
            or len({item.path for item in self.artifacts}) != len(self.artifacts)
        ):
            raise WorkflowRuntimeFactsError(
                "artifact bindings must have unique ordered IDs and paths"
            )
        for artifact in self.artifacts:
            if artifact.writable and not _inside(artifact.path, self.workspace_path):
                raise WorkflowRuntimeFactsError(
                    "writable artifact must be inside the run workspace"
                )
        if not isinstance(self.resources, WorkflowResourceEnvelope):
            raise WorkflowRuntimeFactsError("resource envelope is invalid")
        for field, value in (
            ("validator_sha256", self.validator_sha256),
            ("system_prompt_sha256", self.system_prompt_sha256),
            ("task_prompt_sha256", self.task_prompt_sha256),
            ("tool_contract_sha256", self.tool_contract_sha256),
            ("state_machine_sha256", self.state_machine_sha256),
        ):
            _digest(value, field)
        if self.schema_version != WORKFLOW_RUNTIME_FACTS_SCHEMA_V02:
            raise WorkflowRuntimeFactsError("unsupported runtime-facts schema")


def validate_workflow_runtime_facts(
    *,
    facts: WorkflowRuntimeFacts,
    contract: WorkflowToolContract,
    tool_contract_sha256: str,
    state_machine_sha256: str,
) -> None:
    """Bind one facts document to the exact tool contract and state machine."""

    if not isinstance(facts, WorkflowRuntimeFacts) or not isinstance(
        contract, WorkflowToolContract
    ):
        raise WorkflowRuntimeFactsError("runtime facts or contract is invalid")
    _digest(tool_contract_sha256, "expected tool contract sha256")
    _digest(state_machine_sha256, "expected state machine sha256")
    if facts.task_id != contract.task_id:
        raise WorkflowRuntimeFactsError("runtime facts task disagrees with contract")
    if facts.tool_contract_sha256 != tool_contract_sha256:
        raise WorkflowRuntimeFactsError("runtime facts contract digest disagrees")
    if facts.state_machine_sha256 != state_machine_sha256:
        raise WorkflowRuntimeFactsError("runtime facts state-machine digest disagrees")
    if tuple(item.artifact_id for item in facts.artifacts) != tuple(
        item.artifact_id for item in contract.artifacts
    ):
        raise WorkflowRuntimeFactsError("runtime facts artifact set disagrees")
