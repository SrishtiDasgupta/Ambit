"""Common run-scoped tool protocol and fail-closed policy primitives."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, replace

from .state_change_records import WorkflowStageV02
from .workflow_launch_request import WorkflowLaunchRequest
from .workflow_inspection_request import WorkflowInspectionRequest
from .workflow_observation_request import WorkflowObservationRequest
from .workflow_command_request import WorkflowCommandRequest


WORKFLOW_TOOL_API_VERSION_V05 = "ambit.workflow-tools/v0.5"
WORKFLOW_TOOL_CONTRACT_SCHEMA_V01 = "ambit.workflow-tool-contract/v0.1"
WORKFLOW_TOOL_CONTRACT_SCHEMA_V02 = "ambit.workflow-tool-contract/v0.2"
WORKFLOW_STATE_MACHINE_SCHEMA_V01 = "ambit.workflow-state-machine/v0.1"
_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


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
    INSPECT_PATH = "inspect_path"
    EXECUTE_COMMAND = "execute_command"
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


class WorkflowToolResultOutcome(str, enum.Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    DENIED = "denied"


def is_workflow_token(value: object) -> bool:
    """Return whether a value is a canonical tool identifier."""
    return isinstance(value, str) and _TOKEN.fullmatch(value) is not None


def _token(value: object, field: str) -> None:
    if not is_workflow_token(value):
        raise WorkflowToolProtocolError(f"{field} must be a canonical token")


@dataclass(frozen=True)
class WorkflowToolRule:
    tool: WorkflowToolName
    stages: tuple[WorkflowStageV02, ...]
    occurrence_limit: int | None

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
        if self.occurrence_limit is not None and (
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
    action_limit: int | None
    wall_time_limit_seconds: int
    submission_limit: int | None
    retry_limit: int | None
    tools: tuple[WorkflowToolRule, ...]
    artifacts: tuple[WorkflowArtifactCapability, ...]
    operations: tuple[WorkflowOperationCapability, ...]
    api_version: str = WORKFLOW_TOOL_API_VERSION_V05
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
            if value is None and field != 'wall_time_limit_seconds' and self.schema_version == WORKFLOW_TOOL_CONTRACT_SCHEMA_V02:
                continue
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < minimum
            ):
                raise WorkflowToolProtocolError(f"{field} is invalid")
        if self.retry_limit is not None and self.submission_limit is not None and self.retry_limit >= self.submission_limit:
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
        if self.api_version != WORKFLOW_TOOL_API_VERSION_V05:
            raise WorkflowToolProtocolError("unsupported tool API version")
        if self.schema_version not in {WORKFLOW_TOOL_CONTRACT_SCHEMA_V01, WORKFLOW_TOOL_CONTRACT_SCHEMA_V02}:
            raise WorkflowToolProtocolError("unsupported tool contract schema")
        if self.schema_version == WORKFLOW_TOOL_CONTRACT_SCHEMA_V01 and any(rule.occurrence_limit is None for rule in self.tools):
            raise WorkflowToolProtocolError('historical tool rules require finite occurrence limits')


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
    launch: WorkflowLaunchRequest | None = None
    inspection: WorkflowInspectionRequest | None = None
    observation: WorkflowObservationRequest | None = None
    command: WorkflowCommandRequest | None = None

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
        if self.launch is not None and not isinstance(self.launch, WorkflowLaunchRequest):
            raise WorkflowToolProtocolError("tool-call launch is invalid")
        if self.inspection is not None and not isinstance(self.inspection, WorkflowInspectionRequest):
            raise WorkflowToolProtocolError("tool-call inspection is invalid")
        if self.observation is not None and not isinstance(self.observation, WorkflowObservationRequest):
            raise WorkflowToolProtocolError("tool-call observation is invalid")
        if self.command is not None and not isinstance(self.command, WorkflowCommandRequest):
            raise WorkflowToolProtocolError("tool-call command is invalid")


@dataclass(frozen=True)
class WorkflowToolRuntimeState:
    run_id: str
    stage: WorkflowStageV02
    total_calls: int
    elapsed_wall_time_seconds: int
    tool_counts: tuple[tuple[WorkflowToolName, int], ...]
    submission_count: int
    retry_count: int
    bound_attempt_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _token(self.run_id, "run_id")
        if not isinstance(self.stage, WorkflowStageV02):
            raise WorkflowToolProtocolError("runtime stage is invalid")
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


@dataclass(frozen=True)
class WorkflowToolResult:
    """One harness-produced result paired exactly with a requested tool call."""

    run_id: str
    sequence: int
    tool: WorkflowToolName
    authorization: ToolAuthorizationDisposition
    outcome: WorkflowToolResultOutcome
    reason: str
    transition_triggers: tuple[str, ...] = ()
    attempt_id: str | None = None
    artifact_ids: tuple[str, ...] = ()
    payload_sha256: str | None = None

    def __post_init__(self) -> None:
        _token(self.run_id, "run_id")
        if (
            isinstance(self.sequence, bool)
            or not isinstance(self.sequence, int)
            or self.sequence < 1
        ):
            raise WorkflowToolProtocolError("tool-result sequence is invalid")
        if not isinstance(self.tool, WorkflowToolName):
            raise WorkflowToolProtocolError("tool-result name is invalid")
        if not isinstance(self.authorization, ToolAuthorizationDisposition) or not isinstance(
            self.outcome, WorkflowToolResultOutcome
        ):
            raise WorkflowToolProtocolError("tool-result disposition is invalid")
        _token(self.reason, "tool-result reason")
        if (
            not isinstance(self.transition_triggers, tuple)
            or len(set(self.transition_triggers)) != len(self.transition_triggers)
        ):
            raise WorkflowToolProtocolError("tool-result transitions are invalid")
        for value in self.transition_triggers:
            _token(value, "transition trigger")
        if self.attempt_id is not None:
            _token(self.attempt_id, "attempt_id")
        if (
            not isinstance(self.artifact_ids, tuple)
            or self.artifact_ids != tuple(sorted(set(self.artifact_ids)))
        ):
            raise WorkflowToolProtocolError("tool-result artifacts are invalid")
        for value in self.artifact_ids:
            _token(value, "artifact_id")
        if self.payload_sha256 is not None and _SHA256.fullmatch(
            self.payload_sha256
        ) is None:
            raise WorkflowToolProtocolError("tool-result payload digest is invalid")
        denied = self.authorization is ToolAuthorizationDisposition.DENIED
        if denied != (self.outcome is WorkflowToolResultOutcome.DENIED):
            raise WorkflowToolProtocolError(
                "denied authorization and outcome must agree"
            )
        if denied and (
            self.transition_triggers
            or self.attempt_id is not None
            or self.artifact_ids
            or self.payload_sha256 is not None
        ):
            raise WorkflowToolProtocolError("denied result cannot report effects")


@dataclass(frozen=True)
class WorkflowToolExchange:
    """One call/result pair with distinct authorization and completion times."""

    call: WorkflowToolCall
    result: WorkflowToolResult
    elapsed_wall_time_seconds: int
    authorization_elapsed_wall_time_seconds: int

    def __post_init__(self) -> None:
        if not isinstance(self.call, WorkflowToolCall) or not isinstance(
            self.result, WorkflowToolResult
        ):
            raise WorkflowToolProtocolError("tool exchange endpoints are invalid")
        if (
            self.call.run_id != self.result.run_id
            or self.call.sequence != self.result.sequence
            or self.call.tool is not self.result.tool
        ):
            raise WorkflowToolProtocolError("tool exchange endpoints disagree")
        if (
            isinstance(self.elapsed_wall_time_seconds, bool)
            or not isinstance(self.elapsed_wall_time_seconds, int)
            or self.elapsed_wall_time_seconds < 0
        ):
            raise WorkflowToolProtocolError("exchange elapsed wall time is invalid")
        if (
            type(self.authorization_elapsed_wall_time_seconds) is not int
            or not (
                0 <= self.authorization_elapsed_wall_time_seconds
                <= self.elapsed_wall_time_seconds
            )
        ):
            raise WorkflowToolProtocolError(
                "exchange authorization elapsed wall time is invalid"
            )


WORKFLOW_ARTIFACT_ACCESS_BY_TOOL = {
    WorkflowToolName.READ_ARTIFACT: ((ArtifactAccess.READ,), 1),
    WorkflowToolName.CREATE_ARTIFACT: ((ArtifactAccess.CREATE,), 1),
    WorkflowToolName.PATCH_ARTIFACT: ((ArtifactAccess.PATCH,), 1),
    WorkflowToolName.TRANSFER_ARTIFACT: (
        (ArtifactAccess.TRANSFER_SOURCE, ArtifactAccess.TRANSFER_DESTINATION),
        2,
    ),
}
WORKFLOW_OPERATION_KIND_BY_TOOL = {
    WorkflowToolName.SUBMIT_ATTEMPT: OperationKind.SLURM_ATTEMPT,
    WorkflowToolName.EXECUTE_STEP: OperationKind.LOCAL_STEP,
    WorkflowToolName.VALIDATE_RUN: OperationKind.VALIDATOR,
}
WORKFLOW_ATTEMPT_REQUIRED_TOOLS = frozenset({WorkflowToolName.OBSERVE_ATTEMPT, WorkflowToolName.CANCEL_ATTEMPT})
WORKFLOW_ATTEMPT_OPTIONAL_TOOLS = frozenset({WorkflowToolName.READ_ARTIFACT})
WORKFLOW_PAYLOAD_FIELDS = (
    (WorkflowToolName.SUBMIT_ATTEMPT, "launch", "launch-request"),
    (WorkflowToolName.INSPECT_PATH, "inspection", "inspection-request"),
    (WorkflowToolName.OBSERVE_ATTEMPT, "observation", "observation-request"),
    (WorkflowToolName.EXECUTE_COMMAND, "command", "command-request"),
)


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
    if call.sequence != state.total_calls + 1:
        return denied("call-sequence-disagrees")
    if call.stage is not state.stage:
        return denied("stage-disagrees-with-runtime")
    if contract.action_limit is not None and state.total_calls >= contract.action_limit:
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
    if rule.occurrence_limit is not None and counts.get(call.tool, 0) >= rule.occurrence_limit:
        return denied("tool-occurrence-limit-exceeded")
    artifacts = {value.artifact_id: value for value in contract.artifacts}
    access_rule = WORKFLOW_ARTIFACT_ACCESS_BY_TOOL.get(call.tool)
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
    required_kind = WORKFLOW_OPERATION_KIND_BY_TOOL.get(call.tool)
    if required_kind is not None:
        if operations.get(call.operation_id or "") is not required_kind:
            return denied("operation-not-admitted")
    elif call.operation_id is not None:
        return denied("operation-reference-not-admitted")
    if call.tool is WorkflowToolName.SUBMIT_ATTEMPT:
        if contract.submission_limit is not None and state.submission_count >= contract.submission_limit:
            return denied("submission-limit-exceeded")
        if call.stage is WorkflowStageV02.DIAGNOSE and contract.retry_limit is not None and state.retry_count >= contract.retry_limit:
            return denied("retry-limit-exceeded")
        if call.attempt_id is not None:
            return denied("caller-cannot-bind-attempt")
    elif call.tool in WORKFLOW_ATTEMPT_REQUIRED_TOOLS:
        if call.attempt_id not in state.bound_attempt_ids:
            return denied("attempt-not-bound-to-run")
    elif call.tool in WORKFLOW_ATTEMPT_OPTIONAL_TOOLS:
        if (
            call.attempt_id is not None
            and call.attempt_id not in state.bound_attempt_ids
        ):
            return denied("attempt-not-bound-to-run")
    elif call.attempt_id is not None:
        return denied("attempt-reference-not-admitted")
    for owner, field, reason in WORKFLOW_PAYLOAD_FIELDS:
        present = getattr(call, field) is not None
        if call.tool is owner and not present:
            return denied(reason + "-required")
        if call.tool is not owner and present:
            return denied(reason + "-not-admitted")
    return ToolAuthorization(ToolAuthorizationDisposition.ALLOWED, "contract-match")


def initial_workflow_tool_runtime_state(
    run_id: str, machine: WorkflowStateMachine
) -> WorkflowToolRuntimeState:
    """Create the only valid empty runtime state for a workflow machine."""

    if not isinstance(machine, WorkflowStateMachine):
        raise WorkflowToolProtocolError("state machine is invalid")
    return WorkflowToolRuntimeState(
        run_id=run_id,
        stage=machine.initial_stage,
        total_calls=0,
        elapsed_wall_time_seconds=0,
        tool_counts=(),
        submission_count=0,
        retry_count=0,
        bound_attempt_ids=(),
    )


_SUCCESS_TRANSITIONS = {
    (WorkflowToolName.PREPARE_RUN, WorkflowStageV02.PREPARE): (
        ("workspace-prepared",),
    ),
    (WorkflowToolName.SUBMIT_ATTEMPT, WorkflowStageV02.SUBMIT_OR_LAUNCH): (
        ("attempt-submitted",),
    ),
    (WorkflowToolName.SUBMIT_ATTEMPT, WorkflowStageV02.DIAGNOSE): (
        ("approved-retry", "attempt-submitted"),
    ),
    (WorkflowToolName.COMPLETE_RUN, WorkflowStageV02.DIAGNOSE): (
        ("recovery-rejected",),
    ),
    (WorkflowToolName.OBSERVE_ATTEMPT, WorkflowStageV02.MONITOR): (
        ("attempt-running",),
        ("attempt-completed",),
        ("attempt-failed",),
    ),
    (WorkflowToolName.OBSERVE_ATTEMPT, WorkflowStageV02.EXECUTE): (
        ("attempt-running",),
        ("attempt-completed",),
        ("attempt-failed",),
    ),
    (WorkflowToolName.VALIDATE_RUN, WorkflowStageV02.COLLECT_AND_VALIDATE): (
        ("validator-passed",),
        ("validator-failed",),
    ),
}


def record_workflow_tool_result(
    *,
    contract: WorkflowToolContract,
    machine: WorkflowStateMachine,
    state: WorkflowToolRuntimeState,
    call: WorkflowToolCall,
    result: WorkflowToolResult,
    elapsed_wall_time_seconds: int,
    authorization_elapsed_wall_time_seconds: int,
) -> WorkflowToolRuntimeState:
    """Validate one complete exchange and return its replayed runtime state."""

    if machine.task_id != contract.task_id:
        raise WorkflowToolProtocolError("state machine task disagrees with contract")
    if (
        result.run_id != call.run_id
        or result.sequence != call.sequence
        or result.tool is not call.tool
    ):
        raise WorkflowToolProtocolError("tool result does not match its call")
    if (
        isinstance(elapsed_wall_time_seconds, bool)
        or not isinstance(elapsed_wall_time_seconds, int)
        or elapsed_wall_time_seconds < state.elapsed_wall_time_seconds
    ):
        raise WorkflowToolProtocolError("elapsed wall time is invalid")
    if (
        type(authorization_elapsed_wall_time_seconds) is not int
        or not (
            state.elapsed_wall_time_seconds <= authorization_elapsed_wall_time_seconds
            <= elapsed_wall_time_seconds
        )
    ):
        raise WorkflowToolProtocolError("authorization elapsed wall time is invalid")

    authorization = authorize_workflow_tool_call(
        contract=contract,
        state=replace(
            state, elapsed_wall_time_seconds=authorization_elapsed_wall_time_seconds,
        ),
        call=call,
    )
    if result.authorization is not authorization.disposition:
        raise WorkflowToolProtocolError("tool result authorization disagrees")
    if authorization.disposition is ToolAuthorizationDisposition.DENIED:
        if result.reason != authorization.reason:
            raise WorkflowToolProtocolError("denial reason disagrees")
    elif result.outcome is WorkflowToolResultOutcome.DENIED:
        raise WorkflowToolProtocolError("allowed call cannot have denied outcome")

    stage = state.stage
    if result.outcome is WorkflowToolResultOutcome.SUCCEEDED:
        admitted = _SUCCESS_TRANSITIONS.get((call.tool, state.stage), ((),))
        if result.transition_triggers not in admitted:
            raise WorkflowToolProtocolError("tool-result transition sequence is invalid")
        for trigger in result.transition_triggers:
            stage = machine.advance(stage, trigger)
    elif result.transition_triggers:
        raise WorkflowToolProtocolError("failed tool result cannot transition")

    if call.tool is WorkflowToolName.SUBMIT_ATTEMPT and result.outcome is WorkflowToolResultOutcome.SUCCEEDED:
        if result.attempt_id is None or result.attempt_id in state.bound_attempt_ids:
            raise WorkflowToolProtocolError("submitted attempt identity is invalid")
    elif result.attempt_id is not None:
        raise WorkflowToolProtocolError("only submission can bind an attempt")

    declared_artifacts = {item.artifact_id for item in contract.artifacts}
    if any(value not in declared_artifacts for value in result.artifact_ids):
        raise WorkflowToolProtocolError("tool result returned an undeclared artifact")

    counts = dict(state.tool_counts)
    counts[call.tool] = counts.get(call.tool, 0) + 1
    submitted = (
        call.tool is WorkflowToolName.SUBMIT_ATTEMPT
        and result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    )
    attempts = state.bound_attempt_ids
    if submitted and result.attempt_id is not None:
        attempts = tuple(sorted((*attempts, result.attempt_id)))
    return WorkflowToolRuntimeState(
        run_id=state.run_id,
        stage=stage,
        total_calls=state.total_calls + 1,
        elapsed_wall_time_seconds=elapsed_wall_time_seconds,
        tool_counts=tuple(sorted(counts.items(), key=lambda value: value[0].value)),
        submission_count=state.submission_count + int(submitted),
        retry_count=state.retry_count
        + int(submitted and call.stage is WorkflowStageV02.DIAGNOSE),
        bound_attempt_ids=attempts,
    )
