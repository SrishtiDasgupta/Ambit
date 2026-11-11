from __future__ import annotations

from dataclasses import replace
import json

import pytest

from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine, lammps_workflow_tool_contract,
)
from src.ambit.schemas.workflow_tool_protocol import (
    WorkflowToolName, WorkflowToolProtocolError, WorkflowToolResultOutcome,
)
from src.ambit.storage.jsonl_workflow_tool_journal import (
    WorkflowToolJournalDecodeError, decode_workflow_tool_journal,
    encode_workflow_tool_journal,
)
from src.ambit.workflow_tool_journal import replay_workflow_tool_journal
from tests.ambit.test_lammps_workflow_harness import Backend, call, runtime_facts
from tests.ambit.test_workflow_observation_request import Clock


def replay(exchanges):
    return replay_workflow_tool_journal(
        contract=lammps_workflow_tool_contract(),
        machine=lammps_workflow_state_machine(),
        run_id=runtime_facts().run_id, exchanges=exchanges,
    )


@pytest.mark.parametrize("elapsed", [600, 601])
def test_idle_or_model_time_before_submission_counts_against_budget(elapsed):
    clock = Clock()
    backend = Backend()
    harness = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=backend, monotonic=clock.monotonic,
    )
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    clock.now = elapsed
    response = harness.execute(call(
        harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt",
    ))
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.DENIED
    assert response.exchange.result.reason == "wall-time-limit-exceeded"
    assert response.exchange.authorization_elapsed_wall_time_seconds == elapsed
    assert backend.launches == []
    assert harness.state.submission_count == 0
    decoded = decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges))
    assert replay(decoded) == harness.state
    # Moving authorization before the deadline cannot explain the same denial.
    changed = (*decoded[:-1], replace(decoded[-1], authorization_elapsed_wall_time_seconds=599))
    with pytest.raises(WorkflowToolProtocolError, match="authorization disagrees"):
        replay(changed)


def test_capture_delay_counts_before_authorization():
    clock = Clock()

    class Capture:
        def before_tool(self, requested):
            clock.now = 600

        def after_tool(self, exchange, *, next_stage):
            self.exchange = exchange

    backend = Backend()
    harness = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=backend, monotonic=clock.monotonic,
        capture=Capture(),
    )
    result = harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    assert result.exchange.result.reason == "wall-time-limit-exceeded"
    assert backend.calls == []
    assert replay(harness.exchanges) == harness.state


def test_action_started_in_budget_can_finish_later_without_rewriting_outcome():
    clock = Clock()

    class SlowBackend(Backend):
        def prepare_run(self, facts):
            clock.now = 601
            return super().prepare_run(facts)

    harness = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=SlowBackend(), monotonic=clock.monotonic,
    )
    clock.now = 599
    result = harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    assert result.exchange.authorization_elapsed_wall_time_seconds == 599
    assert result.exchange.elapsed_wall_time_seconds == 601
    assert result.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert replay(harness.exchanges) == harness.state


def test_replay_rejects_authorization_before_previous_completion_and_missing_time():
    clock = Clock()
    harness = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=Backend(), monotonic=clock.monotonic,
    )
    clock.now = 10
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    clock.now = 11
    harness.execute(call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"))
    first, second = harness.exchanges
    with pytest.raises(WorkflowToolProtocolError, match="authorization elapsed"):
        replay((first, replace(second, authorization_elapsed_wall_time_seconds=9)))
    for invalid in (True, -1, 12):
        with pytest.raises(WorkflowToolProtocolError, match="authorization elapsed"):
            replace(second, authorization_elapsed_wall_time_seconds=invalid)
    document = json.loads(encode_workflow_tool_journal((first,)))
    del document["authorization_elapsed_wall_time_seconds"]
    payload = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(WorkflowToolJournalDecodeError, match="field set"):
        decode_workflow_tool_journal(payload)


def test_restore_keeps_elapsed_budget_before_new_submission():
    clock = Clock()
    original = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=Backend(), monotonic=clock.monotonic,
    )
    clock.now = 599
    original.execute(call(original, WorkflowToolName.PREPARE_RUN))
    clock.now = 1000
    backend = Backend()
    restored = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=backend, monotonic=clock.monotonic,
    )
    restored.restore(original.exchanges)
    clock.now = 1001
    result = restored.execute(call(restored, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"))
    assert result.exchange.authorization_elapsed_wall_time_seconds == 600
    assert result.exchange.result.reason == "wall-time-limit-exceeded"
    assert backend.launches == []
    assert replay(restored.exchanges) == restored.state
