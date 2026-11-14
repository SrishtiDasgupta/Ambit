from __future__ import annotations

import pytest

from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts, call


def test_capture_failure_cannot_suppress_backend_and_is_reported() -> None:
    class Capture:
        def before_tool(self, value):
            raise OSError("capture unavailable")
        def after_tool(self, exchange, *, next_stage):
            raise AssertionError("unexpected end")
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, capture=Capture())
    response = harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    assert response.exchange.result.outcome.value == 'succeeded'
    assert backend.calls == [('prepare', runtime_facts().run_id)]
    assert len(harness.exchanges) == 1
    assert harness.observation_delivery['failures'] == 2


def test_capture_sees_attempts_and_results_including_denied_calls() -> None:
    events = []
    class Capture:
        def before_tool(self, value):
            events.append(("begin", value.tool))
        def after_tool(self, exchange, *, next_stage):
            events.append(("end", exchange.result.outcome.value))
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, capture=Capture())
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    harness.execute(call(harness, WorkflowToolName.PATCH_ARTIFACT, artifact=("task-input",)))
    assert events == [("begin", WorkflowToolName.PREPARE_RUN), ("end", "succeeded"),
                      ("begin", WorkflowToolName.PATCH_ARTIFACT), ("end", "denied")]
    assert len(backend.calls) == 1
