"""Provider-neutral agent controller for the admitted LAMMPS tool protocol."""

from __future__ import annotations

import enum
import hashlib
import json
import re
from dataclasses import dataclass
from typing import Callable, Protocol

from .schemas.workflow_launch_request import WorkflowLaunchRequest
from .schemas.workflow_inspection_request import WorkflowInspectionRequest
from .schemas.workflow_observation_request import WorkflowObservationRequest
from .schemas.workflow_command_request import WorkflowCommandRequest
from .lammps_workflow_harness import (
    LammpsToolResponse,
    LammpsWorkflowHarness,
)
from .lammps_workflow_protocol import lammps_workflow_tool_contract
from .schemas.state_change_records import WorkflowStageV02
from .schemas.workflow_runtime_facts import WorkflowRuntimeFacts
from .schemas.workflow_tool_protocol import (
    WorkflowToolCall,
    WorkflowToolExchange,
    WorkflowToolName,
    WorkflowToolResultOutcome,
    WorkflowToolRuntimeState,
)


_PROVIDER = re.compile(r"^[a-z][a-z0-9.-]{0,63}$")
_REASON = re.compile(r"^[a-z][a-z0-9-]*$")
_MAX_PROMPT_BYTES = 1024 * 1024
_MAX_MODEL_RESPONSE_BYTES = 32 * 1024 * 1024
_MAX_FAILURE_PAYLOAD_BYTES = 8 * 1024 * 1024


class LammpsAgentControllerError(ValueError):
    """Raised when the frozen model/controller boundary is malformed."""


@dataclass(frozen=True)
class LammpsAgentProviderAttempt:
    """One failed provider exchange retained before retry or termination."""

    sequence: int
    reason_code: str
    provider_request: bytes
    provider_response: bytes | None
    http_status: int | None
    backoff_seconds: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.sequence, bool)
            or not isinstance(self.sequence, int)
            or self.sequence < 1
            or not isinstance(self.reason_code, str)
            or _REASON.fullmatch(self.reason_code) is None
            or not isinstance(self.provider_request, bytes)
            or not self.provider_request
            or len(self.provider_request) > _MAX_FAILURE_PAYLOAD_BYTES
            or (
                self.provider_response is not None
                and (
                    not isinstance(self.provider_response, bytes)
                    or len(self.provider_response) > _MAX_FAILURE_PAYLOAD_BYTES
                )
            )
            or (
                self.http_status is not None
                and (
                    isinstance(self.http_status, bool)
                    or not isinstance(self.http_status, int)
                    or self.http_status < 100
                    or self.http_status > 599
                )
            )
            or isinstance(self.backoff_seconds, bool)
            or not isinstance(self.backoff_seconds, int)
            or self.backoff_seconds < 0
            or self.backoff_seconds > 300
        ):
            raise LammpsAgentControllerError("provider attempt is invalid")


class LammpsAgentDecisionError(RuntimeError):
    """Typed, bounded, secret-free failure crossing the model boundary."""

    def __init__(
        self,
        reason_code: str,
        *,
        provider_request: bytes | None = None,
        provider_response: bytes | None = None,
        http_status: int | None = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        provider_attempts: tuple[LammpsAgentProviderAttempt, ...] = (),
        message: str | None = None,
    ) -> None:
        if not isinstance(reason_code, str) or _REASON.fullmatch(reason_code) is None:
            raise LammpsAgentControllerError("model failure reason is invalid")
        for field, payload in (
            ("provider request", provider_request),
            ("provider response", provider_response),
        ):
            if payload is not None and (
                not isinstance(payload, bytes)
                or len(payload) > _MAX_FAILURE_PAYLOAD_BYTES
            ):
                raise LammpsAgentControllerError(f"{field} failure payload is invalid")
        if http_status is not None and (
            isinstance(http_status, bool)
            or not isinstance(http_status, int)
            or http_status < 100
            or http_status > 599
        ):
            raise LammpsAgentControllerError("model failure HTTP status is invalid")
        for field, value in (
            ("input tokens", input_tokens),
            ("output tokens", output_tokens),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise LammpsAgentControllerError(
                    f"model failure {field} is invalid"
                )
        if (
            not isinstance(provider_attempts, tuple)
            or any(
                not isinstance(value, LammpsAgentProviderAttempt)
                for value in provider_attempts
            )
            or tuple(value.sequence for value in provider_attempts)
            != tuple(range(1, len(provider_attempts) + 1))
            or len(provider_attempts) > 5
        ):
            raise LammpsAgentControllerError(
                "model failure provider attempts are invalid"
            )
        self.reason_code = reason_code
        self.provider_request = provider_request
        self.provider_response = provider_response
        self.http_status = http_status
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.provider_attempts = provider_attempts
        super().__init__(message if message is not None else reason_code)


class LammpsAgentControllerDisposition(str, enum.Enum):
    SUCCEEDED = "succeeded"
    TASK_FAILED = "task-failed"
    INCOMPLETE = "incomplete"
    INFRASTRUCTURE_FAILED = "infrastructure-failed"


def _canonical_json(payload: bytes, field: str) -> None:
    if (
        not isinstance(payload, bytes)
        or not payload
        or len(payload) > _MAX_PROMPT_BYTES
    ):
        raise LammpsAgentControllerError(f"{field} is invalid")
    try:
        document = json.loads(payload)
        canonical = (
            json.dumps(
                document,
                allow_nan=False,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")
    except (UnicodeError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise LammpsAgentControllerError(f"{field} is invalid") from exc
    if not isinstance(document, dict) or canonical != payload:
        raise LammpsAgentControllerError(f"{field} is noncanonical")


@dataclass(frozen=True)
class LammpsAgentModelConfiguration:
    """Frozen provider/model identity and canonical sampling parameters."""

    provider: str
    model_id: str
    sampling_parameters: bytes

    def __post_init__(self) -> None:
        if (
            not isinstance(self.provider, str)
            or _PROVIDER.fullmatch(self.provider) is None
        ):
            raise LammpsAgentControllerError("model provider is invalid")
        if (
            not isinstance(self.model_id, str)
            or not self.model_id
            or len(self.model_id) > 256
            or self.model_id != self.model_id.strip()
            or not self.model_id.isprintable()
        ):
            raise LammpsAgentControllerError("model identity is invalid")
        _canonical_json(self.sampling_parameters, "sampling parameters")

    @property
    def sampling_parameters_sha256(self) -> str:
        return hashlib.sha256(self.sampling_parameters).hexdigest()


@dataclass(frozen=True)
class LammpsAgentAction:
    """Untrusted action selected by a model; runtime identity is added later."""

    tool: WorkflowToolName
    artifact_ids: tuple[str, ...] = ()
    operation_id: str | None = None
    attempt_id: str | None = None
    launch: WorkflowLaunchRequest | None = None
    inspection: WorkflowInspectionRequest | None = None
    observation: WorkflowObservationRequest | None = None
    command: WorkflowCommandRequest | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.tool, WorkflowToolName):
            raise LammpsAgentControllerError("agent action tool is invalid")
        if self.launch is not None and not isinstance(self.launch, WorkflowLaunchRequest):
            raise LammpsAgentControllerError("agent action launch is invalid")
        if self.inspection is not None and not isinstance(self.inspection, WorkflowInspectionRequest):
            raise LammpsAgentControllerError("agent action inspection is invalid")
        if self.observation is not None and not isinstance(self.observation, WorkflowObservationRequest):
            raise LammpsAgentControllerError("agent action observation is invalid")
        if self.command is not None and not isinstance(self.command, WorkflowCommandRequest):
            raise LammpsAgentControllerError("agent action command is invalid")
        if (
            not isinstance(self.artifact_ids, tuple)
            or len(set(self.artifact_ids)) != len(self.artifact_ids)
            or any(not isinstance(value, str) for value in self.artifact_ids)
        ):
            raise LammpsAgentControllerError("agent action artifacts are invalid")
        for field, value in (
            ("operation", self.operation_id),
            ("attempt", self.attempt_id),
        ):
            if value is not None and not isinstance(value, str):
                raise LammpsAgentControllerError(f"agent action {field} is invalid")


@dataclass(frozen=True)
class LammpsAgentDecision:
    """One model response and its provider-reported usage."""

    action: LammpsAgentAction
    response_payload: bytes
    input_tokens: int
    output_tokens: int

    def __post_init__(self) -> None:
        if not isinstance(self.action, LammpsAgentAction):
            raise LammpsAgentControllerError("agent decision action is invalid")
        if (
            not isinstance(self.response_payload, bytes)
            or not self.response_payload
            or len(self.response_payload) > _MAX_MODEL_RESPONSE_BYTES
        ):
            raise LammpsAgentControllerError("model response payload is invalid")
        for field, value in (
            ("input tokens", self.input_tokens),
            ("output tokens", self.output_tokens),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise LammpsAgentControllerError(f"{field} is invalid")


@dataclass(frozen=True)
class LammpsAgentObservation:
    """Trusted tool exchange and its optional run-bound result payload."""

    exchange: WorkflowToolExchange
    payload: bytes | None

    def __post_init__(self) -> None:
        if not isinstance(self.exchange, WorkflowToolExchange):
            raise LammpsAgentControllerError("agent observation exchange is invalid")
        if self.payload is not None and not isinstance(self.payload, bytes):
            raise LammpsAgentControllerError("agent observation payload is invalid")


@dataclass(frozen=True)
class LammpsAgentRequest:
    """Complete trusted context supplied for one model decision."""

    run_id: str
    turn: int
    stage: WorkflowStageV02
    runtime_state: WorkflowToolRuntimeState
    runtime_facts: WorkflowRuntimeFacts
    system_prompt: bytes
    task_prompt: bytes
    model_configuration: LammpsAgentModelConfiguration
    observations: tuple[LammpsAgentObservation, ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.turn, int)
            or isinstance(self.turn, bool)
            or self.turn < 1
            or self.run_id != self.runtime_state.run_id
            or self.run_id != self.runtime_facts.run_id
            or self.stage is not self.runtime_state.stage
        ):
            raise LammpsAgentControllerError("agent request identity is invalid")


class LammpsAgentModel(Protocol):
    """Provider adapter required by the controller core."""

    def decide(self, request: LammpsAgentRequest) -> LammpsAgentDecision: ...


@dataclass(frozen=True)
class LammpsAgentTurn:
    decision: LammpsAgentDecision
    exchange: WorkflowToolExchange
    payload: bytes | None

    @property
    def response_payload(self) -> bytes:
        """Return the exact provider response retained for this turn."""

        return self.decision.response_payload

    @property
    def call(self) -> WorkflowToolCall:
        return self.exchange.call

    def __post_init__(self) -> None:
        LammpsAgentObservation(self.exchange, self.payload)


@dataclass(frozen=True)
class LammpsAgentModelFailure:
    """One failed decision boundary without a fabricated tool exchange."""

    reason_code: str
    turn: int
    stage: WorkflowStageV02
    provider_request: bytes | None = None
    provider_response: bytes | None = None
    http_status: int | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    provider_attempts: tuple[LammpsAgentProviderAttempt, ...] = ()

    def __post_init__(self) -> None:
        LammpsAgentDecisionError(
            self.reason_code,
            provider_request=self.provider_request,
            provider_response=self.provider_response,
            http_status=self.http_status,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            provider_attempts=self.provider_attempts,
        )
        if (
            isinstance(self.turn, bool)
            or not isinstance(self.turn, int)
            or self.turn < 1
            or not isinstance(self.stage, WorkflowStageV02)
        ):
            raise LammpsAgentControllerError("model failure identity is invalid")


@dataclass(frozen=True)
class LammpsAgentControllerResult:
    run_id: str
    disposition: LammpsAgentControllerDisposition
    reason: str
    final_stage: WorkflowStageV02
    total_calls: int
    submission_count: int
    retry_count: int
    input_tokens: int
    output_tokens: int
    turns: tuple[LammpsAgentTurn, ...]
    model_failure: LammpsAgentModelFailure | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, LammpsAgentControllerDisposition):
            raise LammpsAgentControllerError("controller disposition is invalid")
        if not isinstance(self.reason, str) or _REASON.fullmatch(self.reason) is None:
            raise LammpsAgentControllerError("controller reason is invalid")
        if self.model_failure is not None and not isinstance(
            self.model_failure, LammpsAgentModelFailure
        ):
            raise LammpsAgentControllerError("model failure is invalid")


def _result(
    harness: LammpsWorkflowHarness,
    *,
    disposition: LammpsAgentControllerDisposition,
    reason: str,
    turns: list[LammpsAgentTurn],
    model_failure: LammpsAgentModelFailure | None = None,
) -> LammpsAgentControllerResult:
    state = harness.state
    return LammpsAgentControllerResult(
        run_id=state.run_id,
        disposition=disposition,
        reason=reason,
        final_stage=state.stage,
        total_calls=state.total_calls,
        submission_count=state.submission_count,
        retry_count=state.retry_count,
        input_tokens=sum(value.decision.input_tokens for value in turns)
        + (model_failure.input_tokens if model_failure is not None else 0),
        output_tokens=sum(value.decision.output_tokens for value in turns)
        + (model_failure.output_tokens if model_failure is not None else 0),
        turns=tuple(turns),
        model_failure=model_failure,
    )


def run_lammps_agent_controller(
    *,
    harness: LammpsWorkflowHarness,
    model: LammpsAgentModel,
    model_configuration: LammpsAgentModelConfiguration,
    system_prompt: bytes,
    task_prompt: bytes,
    maximum_turns: int | None = None,
    initial_turns: tuple[LammpsAgentTurn, ...] = (),
    pending_decision: LammpsAgentDecision | None = None,
    decision_checkpoint: Callable[[int, LammpsAgentDecision], None] | None = None,
    turn_checkpoint: Callable[[LammpsAgentTurn], None] | None = None,
) -> LammpsAgentControllerResult:
    """Run model-selected actions through the trusted contract-enforcing harness."""

    if not isinstance(harness, LammpsWorkflowHarness):
        raise LammpsAgentControllerError("harness is invalid")
    if not callable(getattr(model, "decide", None)):
        raise LammpsAgentControllerError("model adapter is invalid")
    if not isinstance(model_configuration, LammpsAgentModelConfiguration):
        raise LammpsAgentControllerError("model configuration is invalid")
    if (
        not isinstance(initial_turns, tuple)
        or any(not isinstance(item, LammpsAgentTurn) for item in initial_turns)
        or (
            pending_decision is not None
            and not isinstance(pending_decision, LammpsAgentDecision)
        )
        or (decision_checkpoint is not None and not callable(decision_checkpoint))
        or (turn_checkpoint is not None and not callable(turn_checkpoint))
    ):
        raise LammpsAgentControllerError("agent restart state is invalid")
    for field, payload in (
        ("system prompt", system_prompt),
        ("task prompt", task_prompt),
    ):
        if (
            not isinstance(payload, bytes)
            or not payload
            or len(payload) > _MAX_PROMPT_BYTES
        ):
            raise LammpsAgentControllerError(f"{field} is invalid")

    if tuple(item.exchange for item in initial_turns) != harness.exchanges:
        raise LammpsAgentControllerError("agent restart journal disagrees")
    turns = list(initial_turns)
    prompt_checks = (
        (
            "system-prompt-digest-disagrees",
            system_prompt,
            harness.facts.system_prompt_sha256,
        ),
        (
            "task-prompt-digest-disagrees",
            task_prompt,
            harness.facts.task_prompt_sha256,
        ),
    )
    for reason, payload, expected in prompt_checks:
        if hashlib.sha256(payload).hexdigest() != expected:
            return _result(
                harness,
                disposition=LammpsAgentControllerDisposition.INFRASTRUCTURE_FAILED,
                reason=reason,
                turns=turns,
            )

    contract = lammps_workflow_tool_contract()
    limit = contract.action_limit if maximum_turns is None else maximum_turns
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit < 1
        or limit > contract.action_limit
    ):
        raise LammpsAgentControllerError("maximum turns is invalid")

    observations = [
        LammpsAgentObservation(item.exchange, item.payload)
        for item in initial_turns
    ]
    if pending_decision is not None and pending_decision.action.tool is WorkflowToolName.EXECUTE_COMMAND:
        return _result(harness, disposition=LammpsAgentControllerDisposition.INCOMPLETE,
                       reason="command-outcome-unknown", turns=turns)
    if (
        turns
        and turns[-1].call.tool is WorkflowToolName.COMPLETE_RUN
        and turns[-1].exchange.result.outcome
        is WorkflowToolResultOutcome.SUCCEEDED
    ):
        if harness.state.stage is WorkflowStageV02.TERMINAL_SUCCESS:
            return _result(
                harness,
                disposition=LammpsAgentControllerDisposition.SUCCEEDED,
                reason="agent-succeeded",
                turns=turns,
            )
        if harness.state.stage is WorkflowStageV02.TERMINAL_FAILURE:
            return _result(
                harness,
                disposition=LammpsAgentControllerDisposition.TASK_FAILED,
                reason="agent-sealed-task-failure",
                turns=turns,
            )
    while len(turns) < limit:
        if harness.state.elapsed_wall_time_seconds >= contract.wall_time_limit_seconds:
            return _result(
                harness,
                disposition=LammpsAgentControllerDisposition.INCOMPLETE,
                reason="workflow-time-limit-reached",
                turns=turns,
            )
        request = LammpsAgentRequest(
            run_id=harness.facts.run_id,
            turn=len(turns) + 1,
            stage=harness.state.stage,
            runtime_state=harness.state,
            runtime_facts=harness.facts,
            system_prompt=system_prompt,
            task_prompt=task_prompt,
            model_configuration=model_configuration,
            observations=tuple(observations),
        )
        if pending_decision is not None:
            decision = pending_decision
            pending_decision = None
            decision_was_checkpointed = True
        else:
            decision_was_checkpointed = False
            try:
                decision = model.decide(request)
            except LammpsAgentDecisionError as exc:
                return _result(
                    harness,
                    disposition=LammpsAgentControllerDisposition.INCOMPLETE,
                    reason="model-decision-unavailable",
                    turns=turns,
                    model_failure=LammpsAgentModelFailure(
                        reason_code=exc.reason_code,
                        turn=request.turn,
                        stage=request.stage,
                        provider_request=exc.provider_request,
                        provider_response=exc.provider_response,
                        http_status=exc.http_status,
                        input_tokens=exc.input_tokens,
                        output_tokens=exc.output_tokens,
                        provider_attempts=exc.provider_attempts,
                    ),
                )
            except Exception:
                return _result(
                    harness,
                    disposition=LammpsAgentControllerDisposition.INCOMPLETE,
                    reason="model-decision-unavailable",
                    turns=turns,
                    model_failure=LammpsAgentModelFailure(
                        reason_code="model-decision-unclassified",
                        turn=request.turn,
                        stage=request.stage,
                    ),
                )
        if not isinstance(decision, LammpsAgentDecision):
            return _result(
                harness,
                disposition=LammpsAgentControllerDisposition.INCOMPLETE,
                reason="model-decision-invalid",
                turns=turns,
            )
        if decision_checkpoint is not None and not decision_was_checkpointed:
            decision_checkpoint(request.turn, decision)
        action = decision.action
        call = WorkflowToolCall(
            run_id=harness.facts.run_id,
            sequence=harness.state.total_calls + 1,
            stage=harness.state.stage,
            tool=action.tool,
            artifact_ids=action.artifact_ids,
            operation_id=action.operation_id,
            attempt_id=action.attempt_id,
            launch=action.launch,
            inspection=action.inspection,
            observation=action.observation,
            command=action.command,
        )
        response: LammpsToolResponse = harness.execute(call)
        turn = LammpsAgentTurn(decision, response.exchange, response.payload)
        if turn_checkpoint is not None:
            turn_checkpoint(turn)
        turns.append(turn)
        observations.append(
            LammpsAgentObservation(response.exchange, response.payload)
        )

        if (
            call.tool is WorkflowToolName.COMPLETE_RUN
            and response.exchange.result.outcome
            is WorkflowToolResultOutcome.SUCCEEDED
        ):
            if harness.state.stage is WorkflowStageV02.TERMINAL_SUCCESS:
                return _result(
                    harness,
                    disposition=LammpsAgentControllerDisposition.SUCCEEDED,
                    reason="agent-succeeded",
                    turns=turns,
                )
            if harness.state.stage is WorkflowStageV02.TERMINAL_FAILURE:
                return _result(
                    harness,
                    disposition=LammpsAgentControllerDisposition.TASK_FAILED,
                    reason="agent-sealed-task-failure",
                    turns=turns,
                )

    return _result(
        harness,
        disposition=LammpsAgentControllerDisposition.INCOMPLETE,
        reason="agent-turn-limit-reached",
        turns=turns,
    )
