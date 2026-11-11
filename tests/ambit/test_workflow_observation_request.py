from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.workflow_observation_request import WorkflowObservationRequest
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName, WorkflowToolResultOutcome
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.storage.jsonl_workflow_tool_journal import encode_workflow_tool_journal, decode_workflow_tool_journal
from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts, call


@pytest.mark.parametrize("seconds", [True, -1, 61, float("nan"), float("inf"), "30"])
def test_wait_request_rejects_invalid_or_unbounded_delay(seconds):
    with pytest.raises(ValueError):
        WorkflowObservationRequest(wait_seconds=seconds)


class Clock:
    def __init__(self):
        self.now = 0.0
        self.waits = []
        self.extra_delay = 0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds + self.extra_delay


def prepared(clock):
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend,
                                    monotonic=clock.monotonic, sleeper=clock.sleep)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    submitted = harness.execute(call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"))
    return harness, backend, submitted.exchange.result.attempt_id


def test_explicit_wait_and_single_query_are_retained_and_not_repeated_on_replay():
    clock = Clock()
    harness, backend, attempt = prepared(clock)
    selected = WorkflowObservationRequest(wait_seconds=12)
    requested = replace(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=attempt), observation=selected)
    observed = harness.execute(requested)
    assert clock.waits == [12]
    assert sum(name == "observe" for name, _ in backend.calls) == 1
    assert observed.exchange.elapsed_wall_time_seconds == 12
    assert observed.exchange.call.observation == selected
    assert observed.exchange.result.transition_triggers == ("attempt-running",)
    decoded = decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges))
    restarted = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend(),
                                      monotonic=clock.monotonic, sleeper=clock.sleep)
    restarted.restore(decoded)
    assert clock.waits == [12]
    assert restarted.state == harness.state


def test_missing_wait_does_not_invent_a_polling_policy():
    clock = Clock()
    harness, backend, attempt = prepared(clock)
    response = harness.execute(replace(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=attempt), observation=None))
    assert response.exchange.result.reason == "observation-request-required"
    assert clock.waits == []
    assert not any(name == "observe" for name, _ in backend.calls)


def test_wait_cannot_extend_remaining_budget_or_query_after_expiry():
    clock = Clock()
    harness, backend, attempt = prepared(clock)
    clock.now = 590
    response = harness.execute(replace(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=attempt),
                                       observation=WorkflowObservationRequest(wait_seconds=20)))
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.FAILED
    assert response.exchange.result.reason == "observation-wait-exceeds-budget"
    assert clock.waits == []
    assert not any(name == "observe" for name, _ in backend.calls)


def test_oversleep_records_expiry_without_a_late_native_query():
    clock = Clock()
    harness, backend, attempt = prepared(clock)
    clock.now = 580
    clock.extra_delay = 30
    response = harness.execute(replace(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=attempt),
                                       observation=WorkflowObservationRequest(wait_seconds=5)))
    assert response.exchange.result.reason == "observation-budget-expired-before-query"
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.FAILED
    assert not any(name == "observe" for name, _ in backend.calls)


@pytest.mark.parametrize("observe_running_first", [False, True])
def test_monitor_can_request_cancellation_without_claiming_job_has_stopped(observe_running_first):
    from src.ambit.schemas.state_change_records import WorkflowStageV02
    clock = Clock()
    harness, backend, attempt = prepared(clock)
    if observe_running_first:
        harness.execute(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=attempt))
    expected_stage = WorkflowStageV02.EXECUTE if observe_running_first else WorkflowStageV02.MONITOR
    assert harness.state.stage is expected_stage
    response = harness.execute(call(harness, WorkflowToolName.CANCEL_ATTEMPT, attempt=attempt))
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert ("cancel", attempt) in backend.calls
    assert response.exchange.result.transition_triggers == ()
    assert harness.state.stage is expected_stage


def test_diagnostic_query_preserves_stage_and_terminal_status_payload():
    from src.ambit.lammps_workflow_harness import LammpsBackendOutcome
    from src.ambit.schemas.state_change_records import WorkflowStageV02

    class FailedBackend(Backend):
        def observe_attempt(self, facts, *, attempt_id):
            return LammpsBackendOutcome.succeeded("attempt-observed", transitions=("attempt-failed",), payload=b"failed state\n")

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=FailedBackend())
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    submitted = harness.execute(call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"))
    harness.execute(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=submitted.exchange.result.attempt_id))
    result = harness.execute(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=submitted.exchange.result.attempt_id))
    assert result.payload == b"failed state\n"
    assert result.exchange.result.transition_triggers == ()
    assert harness.state.stage is WorkflowStageV02.DIAGNOSE


def test_observation_choice_survives_wire_checkpoint_and_transcript():
    import json
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
    from src.ambit.lammps_agent_controller import LammpsAgentTurn
    from src.ambit.lammps_agent_controller_package import _decision_checkpoint_payload, _decode_decision_checkpoint
    from src.ambit.storage.jsonl_lammps_agent_transcript import encode_lammps_agent_transcript, decode_lammps_agent_transcript, LammpsAgentTranscriptDecodeError
    from tests.ambit.test_lammps_agent_model_adapter import canonical, request, response, Transport

    clock = Clock()
    harness, _, attempt = prepared(clock)
    observation = WorkflowObservationRequest(wait_seconds=15)
    document = json.loads(response())
    document["action"].update(tool="observe_attempt", attempt_id=attempt, observation=observation.as_document())
    decision = CanonicalLammpsAgentModel(Transport(canonical(document))).decide(request())
    assert decision.action.observation == observation
    assert _decode_decision_checkpoint(_decision_checkpoint_payload(3, decision), sequence=3) == decision
    result = harness.execute(replace(call(harness, WorkflowToolName.OBSERVE_ATTEMPT, attempt=attempt), observation=observation))
    turn = LammpsAgentTurn(decision=decision, exchange=result.exchange, payload=result.payload)
    encoded = encode_lammps_agent_transcript((turn,))
    assert decode_lammps_agent_transcript(encoded, exchanges=(turn.exchange,)) == (turn,)
    altered = replace(turn.exchange, call=replace(turn.call, observation=WorkflowObservationRequest(wait_seconds=0)))
    with pytest.raises(LammpsAgentTranscriptDecodeError, match="action disagrees"):
        decode_lammps_agent_transcript(encoded, exchanges=(altered,))


def test_other_tools_cannot_hide_an_observation_wait():
    from src.ambit.schemas.workflow_inspection_request import WorkflowInspectionRequest
    clock = Clock()
    harness, _, _ = prepared(clock)
    response = harness.execute(replace(call(harness, WorkflowToolName.INSPECT_PATH),
        inspection=WorkflowInspectionRequest(
            scope="workspace", path=".", operation="list", offset=0, limit=1),
        observation=WorkflowObservationRequest(wait_seconds=10)))
    assert response.exchange.result.reason == "observation-request-not-admitted"
    assert clock.waits == []
