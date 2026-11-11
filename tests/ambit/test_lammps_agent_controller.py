from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from src.ambit.schemas.workflow_observation_request import WorkflowObservationRequest

import hashlib

import pytest

from src.ambit.lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentControllerDisposition,
    LammpsAgentControllerError,
    LammpsAgentDecision,
    LammpsAgentDecisionError,
    LammpsAgentModelConfiguration,
    LammpsAgentRequest,
    run_lammps_agent_controller,
)
from src.ambit.lammps_workflow_harness import (
    LammpsBackendOutcome,
    LammpsWorkflowHarness,
)
from src.ambit.schemas.workflow_tool_protocol import (
    WorkflowToolName,
    WorkflowToolResultOutcome,
)
from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts


SYSTEM_PROMPT = b"system prompt"
TASK_PROMPT = b"task prompt"
SAMPLING = b'{"temperature":0.0}\n'


class ScriptedModel:
    def __init__(self, actions: list[LammpsAgentAction]) -> None:
        self.actions = actions
        self.requests: list[LammpsAgentRequest] = []

    def decide(self, request: LammpsAgentRequest) -> LammpsAgentDecision:
        self.requests.append(request)
        return LammpsAgentDecision(
            action=self.actions.pop(0),
            response_payload=f"turn-{request.turn}\n".encode("ascii"),
            input_tokens=100 + request.turn,
            output_tokens=10 + request.turn,
        )


def configuration() -> LammpsAgentModelConfiguration:
    return LammpsAgentModelConfiguration(
        provider="provider-a",
        model_id="model-a",
        sampling_parameters=SAMPLING,
    )


def test_slow_model_cannot_submit_after_budget_or_trigger_more_decisions() -> None:
    from tests.ambit.test_workflow_observation_request import Clock

    clock = Clock()
    backend = Backend()
    harness = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=backend, monotonic=clock.monotonic,
    )

    class SlowModel(ScriptedModel):
        def decide(self, request):
            if request.turn == 2:
                clock.now = 600
            return super().decide(request)

    model = SlowModel([
        action(WorkflowToolName.PREPARE_RUN),
        action(WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
    ])
    result = run_lammps_agent_controller(
        harness=harness, model=model, model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT, task_prompt=TASK_PROMPT,
    )
    assert result.disposition is LammpsAgentControllerDisposition.INCOMPLETE
    assert result.reason == "workflow-time-limit-reached"
    assert len(model.requests) == 2
    assert result.turns[-1].exchange.result.reason == "wall-time-limit-exceeded"
    assert result.submission_count == 0
    assert backend.launches == []
    assert result.input_tokens == 203
    assert result.output_tokens == 23


def test_model_configuration_accepts_exact_blablador_identity() -> None:
    value = LammpsAgentModelConfiguration(
        provider="blablador",
        model_id=(
            "02 - Qwen3.8-Flash-Next-NVFP4, general purpose large model"
        ),
        sampling_parameters=SAMPLING,
    )

    assert value.model_id.endswith("general purpose large model")


def test_model_configuration_rejects_control_or_padded_identity() -> None:
    for model_id in (" model-a", "model-a ", "model-a\nsubstitution"):
        with pytest.raises(
            LammpsAgentControllerError, match="model identity"
        ):
            LammpsAgentModelConfiguration(
                provider="blablador",
                model_id=model_id,
                sampling_parameters=SAMPLING,
            )


def action(
    tool: WorkflowToolName,
    *,
    artifacts: tuple[str, ...] = (),
    operation: str | None = None,
    attempt: str | None = None,
) -> LammpsAgentAction:
    return LammpsAgentAction(
        tool=tool,
        artifact_ids=artifacts,
        operation_id=operation,
        launch=WorkflowLaunchRequest(nodes=1, tasks=2) if tool is WorkflowToolName.SUBMIT_ATTEMPT else None,
        observation=WorkflowObservationRequest(wait_seconds=0) if tool is WorkflowToolName.OBSERVE_ATTEMPT else None,
        attempt_id=attempt,
    )


def test_nominal_agent_route_uses_trusted_runtime_identity_and_seals() -> None:
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    model = ScriptedModel(
        [
            action(WorkflowToolName.GET_RUN_CONTEXT),
            action(WorkflowToolName.PREPARE_RUN),
            action(
                WorkflowToolName.SUBMIT_ATTEMPT,
                operation="lammps-attempt",
            ),
            action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-1"),
            action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-1"),
            action(
                WorkflowToolName.VALIDATE_RUN,
                operation="lammps-validator",
            ),
            action(WorkflowToolName.COMPLETE_RUN),
        ]
    )

    result = run_lammps_agent_controller(
        harness=harness,
        model=model,
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
    )

    assert result.disposition is LammpsAgentControllerDisposition.SUCCEEDED
    assert result.total_calls == 7
    assert result.input_tokens == sum(range(101, 108))
    assert result.output_tokens == sum(range(11, 18))
    assert result.turns[-1].response_payload == b"turn-7\n"
    assert model.requests[0].observations == ()
    assert len(model.requests[-1].observations) == 6
    for sequence, request in enumerate(model.requests, 1):
        assert request.run_id == runtime_facts().run_id
        assert request.turn == sequence
        assert request.stage is request.runtime_state.stage
        assert request.system_prompt == SYSTEM_PROMPT
        assert request.task_prompt == TASK_PROMPT
        assert request.model_configuration == configuration()
    assert tuple(item.call for item in harness.exchanges) == tuple(
        item.call for item in result.turns
    )


def test_denied_agent_action_is_observed_but_never_reaches_backend() -> None:
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    model = ScriptedModel(
        [
            action(
                WorkflowToolName.PATCH_ARTIFACT,
                artifacts=("task-input",),
            ),
            action(WorkflowToolName.GET_RUN_CONTEXT),
        ]
    )

    result = run_lammps_agent_controller(
        harness=harness,
        model=model,
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        maximum_turns=2,
    )

    assert result.disposition is LammpsAgentControllerDisposition.INCOMPLETE
    assert result.reason == "agent-turn-limit-reached"
    assert result.turns[0].exchange.result.outcome is WorkflowToolResultOutcome.DENIED
    assert model.requests[1].observations[0].exchange.result.reason == "tool-not-enabled"
    assert backend.calls == []


def test_fault_route_allows_only_the_contract_bound_recovery() -> None:
    class FaultBackend(Backend):
        def observe_attempt(self, facts, *, attempt_id: str):
            self.calls.append(("observe", attempt_id))
            trigger = (
                "attempt-failed"
                if attempt_id == "attempt-1"
                else "attempt-completed"
            )
            return LammpsBackendOutcome.succeeded(
                "attempt-observed", transitions=(trigger,)
            )

    backend = FaultBackend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    model = ScriptedModel(
        [
            action(WorkflowToolName.GET_RUN_CONTEXT),
            action(WorkflowToolName.PREPARE_RUN),
            action(
                WorkflowToolName.SUBMIT_ATTEMPT,
                operation="lammps-attempt",
            ),
            action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-1"),
            action(
                WorkflowToolName.READ_ARTIFACT,
                artifacts=("task-log",),
                attempt="attempt-1",
            ),
            action(
                WorkflowToolName.READ_ARTIFACT,
                artifacts=("scheduler-stderr",),
                attempt="attempt-1",
            ),
            action(
                WorkflowToolName.SUBMIT_ATTEMPT,
                operation="lammps-attempt",
            ),
            action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-2"),
            action(
                WorkflowToolName.VALIDATE_RUN,
                operation="lammps-validator",
            ),
            action(WorkflowToolName.COMPLETE_RUN),
        ]
    )

    result = run_lammps_agent_controller(
        harness=harness,
        model=model,
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
    )

    assert result.disposition is LammpsAgentControllerDisposition.SUCCEEDED
    assert result.submission_count == 2
    assert result.retry_count == 1
    assert backend.calls.count(("submit", True)) == 1


def test_controller_refuses_prompt_or_sampling_identity_drift() -> None:
    facts = runtime_facts()
    harness = LammpsWorkflowHarness(facts=facts, backend=Backend())
    model = ScriptedModel([])

    result = run_lammps_agent_controller(
        harness=harness,
        model=model,
        model_configuration=configuration(),
        system_prompt=b"changed prompt",
        task_prompt=TASK_PROMPT,
    )

    assert result.disposition is LammpsAgentControllerDisposition.INFRASTRUCTURE_FAILED
    assert result.reason == "system-prompt-digest-disagrees"
    assert model.requests == []
    assert hashlib.sha256(configuration().sampling_parameters).hexdigest() == (
        configuration().sampling_parameters_sha256
    )


def test_model_failure_is_incomplete_without_fabricated_tool_call() -> None:
    class BrokenModel:
        def decide(self, request: LammpsAgentRequest) -> LammpsAgentDecision:
            raise RuntimeError("provider unavailable")

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    result = run_lammps_agent_controller(
        harness=harness,
        model=BrokenModel(),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
    )

    assert result.disposition is LammpsAgentControllerDisposition.INCOMPLETE
    assert result.reason == "model-decision-unavailable"
    assert result.model_failure is not None
    assert result.model_failure.reason_code == "model-decision-unclassified"
    assert result.model_failure.turn == 1
    assert result.model_failure.provider_request is None
    assert result.model_failure.provider_response is None
    assert result.turns == ()
    assert harness.exchanges == ()


def test_typed_model_failure_retains_bounded_secret_free_diagnostics() -> None:
    class BrokenModel:
        def decide(self, request: LammpsAgentRequest) -> LammpsAgentDecision:
            raise LammpsAgentDecisionError(
                "provider-action-content-invalid",
                provider_request=b'{"model":"model-a"}\n',
                provider_response=b'{"choices":[]}\n',
                http_status=200,
                input_tokens=70,
                output_tokens=40,
            )

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    result = run_lammps_agent_controller(
        harness=harness,
        model=BrokenModel(),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
    )

    assert result.disposition is LammpsAgentControllerDisposition.INCOMPLETE
    assert result.model_failure is not None
    assert result.model_failure.reason_code == "provider-action-content-invalid"
    assert result.model_failure.stage.value == "prepare"
    assert result.model_failure.provider_request == b'{"model":"model-a"}\n'
    assert result.model_failure.provider_response == b'{"choices":[]}\n'
    assert result.model_failure.http_status == 200
    assert result.model_failure.input_tokens == 70
    assert result.model_failure.output_tokens == 40
    assert result.input_tokens == 70
    assert result.output_tokens == 40
