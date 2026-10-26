"""Common run-scoped tool protocol and fail-closed policy primitives."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .state_change_records import WorkflowStageV02


WORKFLOW_TOOL_API_VERSION_V01 = "ambit.workflow-tools/v0.1"
WORKFLOW_TOOL_CONTRACT_SCHEMA_V01 = "ambit.workflow-tool-contract/v0.1"
WORKFLOW_STATE_MACHINE_SCHEMA_V01 = "ambit.workflow-state-machine/v0.1"
_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")


class WorkflowToolProtocolError(ValueError):
    """Raised when a tool contract, call, or transition is ambiguous."""


class WorkflowToolName(str, enum.Enum):
    GET_RUN_CONTEXT = "get_run_context"
    PREPARE_RUN = "prepare_run"
    SUBMIT_ATTEMPT = "submit_attempt"
    OBSERVE_ATTEMPT = "observe_attempt"
    CANCEL_ATTEMPT = "cancel_attempt"
    VALIDATE_RUN = "validate_run"
    COMPLETE_RUN = "complete_run"
    READ_ARTIFACT = "read_artifact"
    CREATE_ARTIFACT = "create_artifact"
    PATCH_ARTIFACT = "patch_artifact"
    TRANSFER_ARTIFACT = "transfer_artifact"
    EXECUTE_STEP = "execute_step"


class ArtifactAccess(str, enum.Enum):
    READ = "read"
    CREATE = "create"
    PATCH = "patch"
    TRANSFER_SOURCE = "transfer-source"
    TRANSFER_DESTINATION = "transfer-destination"


class OperationKind(str, enum.Enum):
    LOCAL_STEP = "local-step"
    SLURM_ATTEMPT = "slurm-attempt"
    VALIDATOR = "validator"


class ToolAuthorizationDisposition(str, enum.Enum):
    ALLOWED = "allowed"
    DENIED = "denied"


def _token(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise WorkflowToolProtocolError(f"{field} must be a canonical token")


@dataclass(frozen=True)
class WorkflowToolRule:
    tool: WorkflowToolName
    stages: tuple[WorkflowStageV02, ...]
    occurrence_limit: int

    def __post_init__(self) -> None:
        if not isinstance(self.tool, WorkflowToolName):
            raise WorkflowToolProtocolError("tool rule name is invalid")
        if (
            not isinstance(self.stages, tuple)
            or not self.stages
            or any(not isinstance(value, WorkflowStageV02) for value in self.stages)
            or self.stages
            != tuple(sorted(set(self.stages), key=lambda value: value.value))
        ):
            raise WorkflowToolProtocolError("tool rule stages are invalid")
        if (
            isinstance(self.occurrence_limit, bool)
            or not isinstance(self.occurrence_limit, int)
            or self.occurrence_limit < 1
        ):
            raise WorkflowToolProtocolError("tool occurrence limit is invalid")


@dataclass(frozen=True)
class WorkflowArtifactCapability:
    artifact_id: str
    accesses: tuple[ArtifactAccess, ...]

    def __post_init__(self) -> None:
        _token(self.artifact_id, "artifact_id")
        if (
            not isinstance(self.accesses, tuple)
            or not self.accesses
            or any(not isinstance(value, ArtifactAccess) for value in self.accesses)
            or self.accesses
            != tuple(sorted(set(self.accesses), key=lambda value: value.value))
        ):
            raise WorkflowToolProtocolError("artifact accesses are invalid")


@dataclass(frozen=True)
class WorkflowOperationCapability:
    operation_id: str
    kind: OperationKind

    def __post_init__(self) -> None:
        _token(self.operation_id, "operation_id")
        if not isinstance(self.kind, OperationKind):
            raise WorkflowToolProtocolError("operation kind is invalid")


@dataclass(frozen=True)
class WorkflowToolContract:
    task_id: str
    contract_version: str
    action_limit: int
    wall_time_limit_seconds: int
    submission_limit: int
    retry_limit: int
    tools: tuple[WorkflowToolRule, ...]
    artifacts: tuple[WorkflowArtifactCapability, ...]
    operations: tuple[WorkflowOperationCapability, ...]
    api_version: str = WORKFLOW_TOOL_API_VERSION_V01
    schema_version: str = WORKFLOW_TOOL_CONTRACT_SCHEMA_V01

    def __post_init__(self) -> None:
        _token(self.task_id, "task_id")
        _token(self.contract_version, "contract_version")
        for field, value, minimum in (
            ("action_limit", self.action_limit, 1),
            ("wall_time_limit_seconds", self.wall_time_limit_seconds, 1),
            ("submission_limit", self.submission_limit, 1),
            ("retry_limit", self.retry_limit, 0),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < minimum
            ):
                raise WorkflowToolProtocolError(f"{field} is invalid")
        if self.retry_limit >= self.submission_limit:
            raise WorkflowToolProtocolError("retry limit must be below submission limit")
        if (
            not isinstance(self.tools, tuple)
            or not self.tools
            or any(not isinstance(value, WorkflowToolRule) for value in self.tools)
            or tuple(value.tool.value for value in self.tools)
            != tuple(sorted({value.tool.value for value in self.tools}))
        ):
            raise WorkflowToolProtocolError("tool rules must be unique and ordered")
        if (
            not isinstance(self.artifacts, tuple)
            or any(not isinstance(value, WorkflowArtifactCapability) for value in self.artifacts)
            or tuple(value.artifact_id for value in self.artifacts)
            != tuple(sorted({value.artifact_id for value in self.artifacts}))
        ):
            raise WorkflowToolProtocolError("artifacts must be unique and ordered")
        if (
            not isinstance(self.operations, tuple)
            or any(not isinstance(value, WorkflowOperationCapability) for value in self.operations)
            or tuple(value.operation_id for value in self.operations)
            != tuple(sorted({value.operation_id for value in self.operations}))
        ):
            raise WorkflowToolProtocolError("operations must be unique and ordered")
        if self.api_version != WORKFLOW_TOOL_API_VERSION_V01:
            raise WorkflowToolProtocolError("unsupported tool API version")
        if self.schema_version != WORKFLOW_TOOL_CONTRACT_SCHEMA_V01:
            raise WorkflowToolProtocolError("unsupported tool contract schema")


@dataclass(frozen=True)
class WorkflowTransition:
    transition_id: str
    source: WorkflowStageV02
    trigger: str
    destination: WorkflowStageV02

    def __post_init__(self) -> None:
        _token(self.transition_id, "transition_id")
        _token(self.trigger, "transition trigger")
        if not isinstance(self.source, WorkflowStageV02) or not isinstance(
            self.destination, WorkflowStageV02
        ):
            raise WorkflowToolProtocolError("transition stages are invalid")
        if self.source in {
            WorkflowStageV02.TERMINAL_SUCCESS,
            WorkflowStageV02.TERMINAL_FAILURE,
        }:
            raise WorkflowToolProtocolError("terminal stages cannot have transitions")


@dataclass(frozen=True)
class WorkflowStateMachine:
    task_id: str
    machine_version: str
    initial_stage: WorkflowStageV02
    transitions: tuple[WorkflowTransition, ...]
    schema_version: str = WORKFLOW_STATE_MACHINE_SCHEMA_V01

    def __post_init__(self) -> None:
        _token(self.task_id, "task_id")
        _token(self.machine_version, "machine_version")
        if self.initial_stage is not WorkflowStageV02.PREPARE:
            raise WorkflowToolProtocolError("initial stage must be prepare")
        if (
            not isinstance(self.transitions, tuple)
            or not self.transitions
            or any(not isinstance(value, WorkflowTransition) for value in self.transitions)
            or tuple(value.transition_id for value in self.transitions)
            != tuple(sorted({value.transition_id for value in self.transitions}))
        ):
            raise WorkflowToolProtocolError("transitions must be unique and ordered")
        if self.schema_version != WORKFLOW_STATE_MACHINE_SCHEMA_V01:
            raise WorkflowToolProtocolError("unsupported state-machine schema")

    def advance(
        self, stage: WorkflowStageV02, trigger: str
    ) -> WorkflowStageV02:
        _token(trigger, "transition trigger")
        matches = tuple(
            value
            for value in self.transitions
            if value.source is stage and value.trigger == trigger
        )
        if len(matches) != 1:
            raise WorkflowToolProtocolError("transition is not admitted")
        return matches[0].destination


@dataclass(frozen=True)
class WorkflowToolCall:
    run_id: str
    sequence: int
    stage: WorkflowStageV02
    tool: WorkflowToolName
    artifact_ids: tuple[str, ...] = ()
    operation_id: str | None = None
    attempt_id: str | None = None

    def __post_init__(self) -> None:
        _token(self.run_id, "run_id")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise WorkflowToolProtocolError("tool-call sequence is invalid")
        if not isinstance(self.stage, WorkflowStageV02) or not isinstance(
            self.tool, WorkflowToolName
        ):
            raise WorkflowToolProtocolError("tool-call stage or name is invalid")
        if (
            not isinstance(self.artifact_ids, tuple)
            or len(set(self.artifact_ids)) != len(self.artifact_ids)
        ):
            raise WorkflowToolProtocolError("tool-call artifacts are invalid")
        for value in self.artifact_ids:
            _token(value, "artifact_id")
        if self.operation_id is not None:
            _token(self.operation_id, "operation_id")
        if self.attempt_id is not None:
            _token(self.attempt_id, "attempt_id")


@dataclass(frozen=True)
class WorkflowToolRuntimeState:
    run_id: str
    total_calls: int
    elapsed_wall_time_seconds: int
    tool_counts: tuple[tuple[WorkflowToolName, int], ...]
    submission_count: int
    retry_count: int
    bound_attempt_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _token(self.run_id, "run_id")
        for field, value in (
            ("total_calls", self.total_calls),
            ("elapsed_wall_time_seconds", self.elapsed_wall_time_seconds),
            ("submission_count", self.submission_count),
            ("retry_count", self.retry_count),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise WorkflowToolProtocolError(f"{field} is invalid")
        if (
            self.tool_counts
            != tuple(sorted(self.tool_counts, key=lambda value: value[0].value))
            or len({value[0] for value in self.tool_counts}) != len(self.tool_counts)
            or any(
                not isinstance(tool, WorkflowToolName)
                or isinstance(count, bool)
                or not isinstance(count, int)
                or count < 0
                for tool, count in self.tool_counts
            )
        ):
            raise WorkflowToolProtocolError("tool counts are invalid")
        if self.bound_attempt_ids != tuple(sorted(set(self.bound_attempt_ids))):
            raise WorkflowToolProtocolError("bound attempts are invalid")
        for value in self.bound_attempt_ids:
            _token(value, "attempt_id")


@dataclass(frozen=True)
class ToolAuthorization:
    disposition: ToolAuthorizationDisposition
    reason: str


_ARTIFACT_ACCESS_BY_TOOL = {
    WorkflowToolName.READ_ARTIFACT: ((ArtifactAccess.READ,), 1),
    WorkflowToolName.CREATE_ARTIFACT: ((ArtifactAccess.CREATE,), 1),
    WorkflowToolName.PATCH_ARTIFACT: ((ArtifactAccess.PATCH,), 1),
    WorkflowToolName.TRANSFER_ARTIFACT: (
        (ArtifactAccess.TRANSFER_SOURCE, ArtifactAccess.TRANSFER_DESTINATION),
        2,
    ),
}


def authorize_workflow_tool_call(
    *,
    contract: WorkflowToolContract,
    state: WorkflowToolRuntimeState,
    call: WorkflowToolCall,
) -> ToolAuthorization:
    """Classify one requested call without mutating runtime state."""

    def denied(reason: str) -> ToolAuthorization:
        return ToolAuthorization(ToolAuthorizationDisposition.DENIED, reason)

    if state.run_id != call.run_id:
        return denied("cross-run-reference")
    if state.total_calls >= contract.action_limit:
        return denied("action-limit-exceeded")
    if state.elapsed_wall_time_seconds >= contract.wall_time_limit_seconds:
        return denied("wall-time-limit-exceeded")
    rules = {value.tool: value for value in contract.tools}
    rule = rules.get(call.tool)
    if rule is None:
        return denied("tool-not-enabled")
    if call.stage not in rule.stages:
        return denied("tool-not-admitted-in-stage")
    counts = dict(state.tool_counts)
    if counts.get(call.tool, 0) >= rule.occurrence_limit:
        return denied("tool-occurrence-limit-exceeded")
    artifacts = {value.artifact_id: value for value in contract.artifacts}
    access_rule = _ARTIFACT_ACCESS_BY_TOOL.get(call.tool)
    if access_rule is not None:
        accesses, count = access_rule
        if len(call.artifact_ids) != count:
            return denied("artifact-reference-count-invalid")
        for artifact_id, required in zip(call.artifact_ids, accesses):
            capability = artifacts.get(artifact_id)
            if capability is None:
                return denied("artifact-not-declared")
            if required not in capability.accesses:
                return denied("artifact-access-not-admitted")
    elif call.artifact_ids:
        return denied("artifact-reference-not-admitted")
    operations = {value.operation_id: value.kind for value in contract.operations}
    required_kind = {
        WorkflowToolName.SUBMIT_ATTEMPT: OperationKind.SLURM_ATTEMPT,
        WorkflowToolName.EXECUTE_STEP: OperationKind.LOCAL_STEP,
        WorkflowToolName.VALIDATE_RUN: OperationKind.VALIDATOR,
    }.get(call.tool)
    if required_kind is not None:
        if operations.get(call.operation_id or "") is not required_kind:
            return denied("operation-not-admitted")
    elif call.operation_id is not None:
        return denied("operation-reference-not-admitted")
    if call.tool is WorkflowToolName.SUBMIT_ATTEMPT:
        if state.submission_count >= contract.submission_limit:
            return denied("submission-limit-exceeded")
        if call.stage is WorkflowStageV02.RETRY and state.retry_count >= contract.retry_limit:
            return denied("retry-limit-exceeded")
        if call.attempt_id is not None:
            return denied("caller-cannot-bind-attempt")
    elif call.tool in {
        WorkflowToolName.OBSERVE_ATTEMPT,
        WorkflowToolName.CANCEL_ATTEMPT,
    }:
        if call.attempt_id not in state.bound_attempt_ids:
            return denied("attempt-not-bound-to-run")
    elif call.attempt_id is not None:
        return denied("attempt-reference-not-admitted")
    return ToolAuthorization(ToolAuthorizationDisposition.ALLOWED, "contract-match")
