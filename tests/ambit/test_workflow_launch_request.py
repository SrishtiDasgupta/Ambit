from __future__ import annotations

import json
from dataclasses import replace

import pytest

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
from src.ambit.storage.jsonl_workflow_tool_journal import (
    decode_workflow_tool_journal,
    encode_workflow_tool_journal,
)
from src.ambit.lammps_workflow_scheduler_linux import (
    LammpsWorkflowSchedulerLinux,
    LammpsWorkflowSchedulerLinuxError,
)
from tests.ambit.test_lammps_workflow_harness import Backend, call, runtime_facts
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from tests.ambit.test_lammps_workflow_scheduler_linux import configuration, Gateway, facts


@pytest.mark.parametrize("nodes,tasks", [(True, 2), (1, False), (0, 2), (2, 1), (2, 3)])
def test_uniform_launch_request_rejects_invalid_or_unsupported_topology(nodes, tasks):
    with pytest.raises(ValueError, match="topology"):
        WorkflowLaunchRequest(nodes=nodes, tasks=tasks)


def test_missing_launch_is_a_retained_tool_rejection_without_backend_submission():
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    request = replace(
        call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
        launch=None,
    )
    response = harness.execute(request)
    assert response.exchange.result.reason == "launch-request-required"
    assert all(name != "submit" for name, _ in backend.calls)
    assert decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges)) == harness.exchanges


def test_journal_retains_exact_controller_selected_topology():
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    requested = WorkflowLaunchRequest(nodes=1, tasks=1)
    request = replace(
        call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
        launch=requested,
    )
    response = harness.execute(request)
    assert response.exchange.call.launch == requested
    assert backend.launches == [requested]
    restored = decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges))
    assert restored[-1].call.launch == requested


def test_backend_does_not_replace_a_valid_but_incorrect_repair(tmp_path):
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=gateway)
    runtime = facts(tmp_path)
    scheduler.prepare_run(runtime)
    requested = WorkflowLaunchRequest(nodes=1, tasks=1)
    first = scheduler.submit_attempt(runtime, recovery=False, launch=requested)
    gateway.query_states = ["FAILED"]
    scheduler.observe_attempt(runtime, attempt_id=first.attempt_id)
    scheduler.submit_attempt(runtime, recovery=True, launch=requested)
    plan = json.loads((tmp_path / "workspace/attempts/attempt-2/attempt-plan.json").read_bytes())
    assert runtime.resources.mpi_ranks == 2
    assert plan["mpi_ranks"] == 1
    assert "--ntasks=1" in plan["sbatch_argv"]
    assert "--ntasks=1" in (tmp_path / "workspace/attempts/attempt-2/attempt.sbatch").read_text()


def test_restart_requires_the_same_request_before_reusing_a_submission(tmp_path):
    config = configuration(tmp_path)
    gateway = Gateway()
    runtime = facts(tmp_path)
    scheduler = LammpsWorkflowSchedulerLinux(config, gateway=gateway)
    scheduler.prepare_run(runtime)
    request = WorkflowLaunchRequest(nodes=1, tasks=1)
    original = scheduler.submit_attempt(runtime, recovery=False, launch=request)
    restarted = LammpsWorkflowSchedulerLinux(config, gateway=gateway)
    restarted.prepare_run(runtime)
    assert restarted.submit_attempt(runtime, recovery=False, launch=request).attempt_id == original.attempt_id
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="recovered attempt disagrees"):
        restarted.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=2))
    assert len(gateway.calls) == 1


def test_requested_topology_above_envelope_does_not_submit(tmp_path):
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=gateway)
    runtime = facts(tmp_path)
    scheduler.prepare_run(runtime)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="resource envelope"):
        scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=2, tasks=4))
    assert gateway.calls == []


@pytest.mark.parametrize("nodes,tasks", [(1, 1), (5, 10), (2, 10)])
def test_runtime_envelope_failure_is_retained_without_a_backend_attempt(nodes, tasks):
    runtime = runtime_facts()
    runtime = replace(runtime, resources=replace(runtime.resources, min_nodes=2))
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime, backend=backend)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    requested = WorkflowLaunchRequest(nodes=nodes, tasks=tasks)
    response = harness.execute(replace(
        call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
        launch=requested,
    ))
    assert response.exchange.result.reason == "launch-topology-outside-runtime-envelope"
    assert response.exchange.result.outcome.value == "failed"
    assert response.exchange.result.attempt_id is None
    assert not backend.launches
    assert harness.state.bound_attempt_ids == ()
    assert response.exchange.call.launch == requested
    assert decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges)) == harness.exchanges


def test_scheduler_refuses_below_minimum_even_without_harness(tmp_path):
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(configuration(tmp_path), gateway=gateway)
    runtime = facts(tmp_path, nodes=2, mpi_ranks=4)
    runtime = replace(runtime, resources=replace(runtime.resources, min_nodes=2))
    scheduler.prepare_run(runtime)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="resource envelope"):
        scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=2))
    assert gateway.calls == []


def test_executor_does_not_claim_a_different_fixed_memory_setting(tmp_path):
    runtime = facts(tmp_path)
    assert LammpsWorkflowSchedulerLinux._facts_are_supported(runtime)
    changed = replace(runtime, resources=replace(runtime.resources, memory_per_node_mib=4096))
    assert not LammpsWorkflowSchedulerLinux._facts_are_supported(changed)


@pytest.mark.parametrize("nodes,tasks", [(2, 2), (2, 4), (4, 4)])
def test_native_context_does_not_force_the_maximum_or_a_successful_shape(nodes, tasks):
    runtime = runtime_facts()
    runtime = replace(runtime, resources=replace(runtime.resources, min_nodes=2))
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime, backend=backend)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    requested = WorkflowLaunchRequest(nodes=nodes, tasks=tasks)
    harness.execute(replace(
        call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
        launch=requested,
    ))
    assert backend.launches == [requested]
    assert harness.exchanges[-1].call.launch == requested


def test_model_wire_preserves_an_explicit_choice_and_rejects_missing_fields():
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel, LammpsAgentModelAdapterError
    from tests.ambit.test_lammps_agent_model_adapter import canonical, request, response, Transport

    document = json.loads(response())
    document["action"] = {
        "tool": "submit_attempt", "artifact_ids": [], "operation_id": "lammps-attempt",
        "attempt_id": None, "launch": {"nodes": 1, "tasks": 1},
        "inspection": None, "observation": None, "command": None,
    }
    decision = CanonicalLammpsAgentModel(Transport(canonical(document))).decide(request())
    assert decision.action.launch == WorkflowLaunchRequest(nodes=1, tasks=1)
    del document["action"]["launch"]
    with pytest.raises(LammpsAgentModelAdapterError, match="field set"):
        CanonicalLammpsAgentModel(Transport(canonical(document))).decide(request())


def test_checkpoint_and_transcript_bind_the_same_launch_request():
    from src.ambit.lammps_agent_controller import LammpsAgentAction, LammpsAgentDecision, LammpsAgentTurn
    from src.ambit.lammps_agent_controller_package import _decision_checkpoint_payload, _decode_decision_checkpoint
    from src.ambit.storage.jsonl_lammps_agent_transcript import (
        encode_lammps_agent_transcript, decode_lammps_agent_transcript, LammpsAgentTranscriptDecodeError,
    )

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    launch = WorkflowLaunchRequest(nodes=1, tasks=1)
    selected = LammpsAgentAction(tool=WorkflowToolName.SUBMIT_ATTEMPT, operation_id="lammps-attempt", launch=launch)
    decision = LammpsAgentDecision(action=selected, response_payload=b"controller choice\n", input_tokens=1, output_tokens=1)
    checkpoint = _decision_checkpoint_payload(2, decision)
    assert _decode_decision_checkpoint(checkpoint, sequence=2) == decision
    submitted = harness.execute(replace(call(harness, selected.tool, operation=selected.operation_id), launch=launch))
    turn = LammpsAgentTurn(decision=decision, exchange=submitted.exchange, payload=submitted.payload)
    encoded = encode_lammps_agent_transcript((turn,))
    assert decode_lammps_agent_transcript(encoded, exchanges=(turn.exchange,)) == (turn,)
    changed = replace(turn.exchange, call=replace(turn.call, launch=WorkflowLaunchRequest(nodes=1, tasks=2)))
    with pytest.raises(LammpsAgentTranscriptDecodeError, match="action disagrees"):
        decode_lammps_agent_transcript(encoded, exchanges=(changed,))


def test_launch_parameters_on_an_inspection_call_do_not_reach_backend():
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    request = replace(call(harness, WorkflowToolName.GET_RUN_CONTEXT), launch=WorkflowLaunchRequest(nodes=1, tasks=1))
    response = harness.execute(request)
    assert response.exchange.result.reason == "launch-request-not-admitted"
    assert backend.calls == []
