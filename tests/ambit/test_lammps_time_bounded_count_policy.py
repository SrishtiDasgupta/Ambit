"""Explicit testing contracts stop on elapsed time, while preserving counts."""
from dataclasses import replace
import hashlib
import json

import pytest

from src.ambit.lammps_workflow_protocol import lammps_workflow_tool_contract, lammps_workflow_state_machine
from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_tool_contract, decode_workflow_tool_contract
from src.ambit.schemas.workflow_tool_protocol import (
    WorkflowToolName, WorkflowToolCall, WorkflowStageV02,
    initial_workflow_tool_runtime_state, authorize_workflow_tool_call,
)
from src.ambit.lammps_agent_controller import run_lammps_agent_controller
from src.ambit.lammps_agent_controller_package import run_lammps_agent_controller_package, verify_lammps_agent_controller_package
from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from tests.ambit.test_lammps_agent_validation_feedback import options
from tests.ambit.test_lammps_agent_reply_format_recovery import Transport
from tests.ambit.test_lammps_workflow_harness import runtime_facts
from tests.ambit.test_workflow_observation_request import Clock
from tests.ambit.test_lammps_agent_controller import ScriptedModel, action


def time_bounded_facts():
    payload = encode_workflow_tool_contract(lammps_workflow_tool_contract(version='0.13'))
    return replace(runtime_facts(), tool_contract_sha256=hashlib.sha256(payload).hexdigest())


def test_new_contract_has_no_count_limits_and_old_contract_cannot_acquire_nulls():
    old = lammps_workflow_tool_contract(version='0.11')
    new = lammps_workflow_tool_contract(version='0.13')
    assert new.schema_version == 'ambit.workflow-tool-contract/v0.2'
    assert new.action_limit is new.submission_limit is new.retry_limit is None
    assert all(rule.occurrence_limit is None for rule in new.tools)
    assert new.wall_time_limit_seconds == 1800
    assert decode_workflow_tool_contract(encode_workflow_tool_contract(new)) == new
    with pytest.raises(ValueError):replace(old, action_limit=None)
    with pytest.raises(ValueError):replace(old, tools=new.tools)


def test_counts_do_not_block_third_submission_but_stage_time_and_run_binding_still_apply():
    contract = lammps_workflow_tool_contract(version='0.13')
    state = replace(initial_workflow_tool_runtime_state('run-one', lammps_workflow_state_machine()),
        stage=WorkflowStageV02.DIAGNOSE, total_calls=200,
        tool_counts=((WorkflowToolName.SUBMIT_ATTEMPT, 2),), submission_count=2, retry_count=1,
        bound_attempt_ids=('attempt-1', 'attempt-2'))
    call = WorkflowToolCall(run_id='run-one', sequence=201, stage=state.stage,
        tool=WorkflowToolName.SUBMIT_ATTEMPT, operation_id='lammps-attempt',
        launch=WorkflowLaunchRequest(nodes=1,tasks=2))
    assert authorize_workflow_tool_call(contract=contract, state=state, call=call).reason == 'contract-match'
    assert authorize_workflow_tool_call(contract=contract, state=state, call=replace(call, run_id='other-run')).reason == 'cross-run-reference'
    expired = replace(state, elapsed_wall_time_seconds=contract.wall_time_limit_seconds)
    assert authorize_workflow_tool_call(contract=contract, state=expired, call=call).reason == 'wall-time-limit-exceeded'


def test_more_than_24_decisions_and_context_reads_continue_until_declared_time():
    args, backend = options()
    clock = Clock()
    args.update(harness=LammpsWorkflowHarness(facts=time_bounded_facts(), backend=backend, monotonic=clock.monotonic), maximum_turns=None)
    model = ScriptedModel([action(WorkflowToolName.GET_RUN_CONTEXT) for _ in range(30)])
    def after_turn(turn):
        if turn.exchange.call.sequence == 30:clock.now = 1800
    result = run_lammps_agent_controller(model=model, turn_checkpoint=after_turn, **args)
    assert len(model.requests) == result.total_calls == 30
    assert all(turn.exchange.result.outcome.value == 'succeeded' for turn in result.turns)
    assert result.reason == 'workflow-time-limit-reached'
    assert result.count_policy == 'time-bounded-v0.1' and result.decision_limit is None
    assert backend.calls == []


def test_time_expiring_after_last_tool_is_recorded_and_replayable(tmp_path, monkeypatch):
    from src.ambit import lammps_agent_controller_package as package
    clock = Clock()
    args, backend = options()
    args.update(harness=LammpsWorkflowHarness(facts=time_bounded_facts(), backend=backend, monotonic=clock.monotonic), maximum_turns=None)
    original = package._write_once
    def expire(path, payload, mode=0o400):
        original(path, payload, mode)
        if path.name == 'turn-000030.json':clock.now = 1800
    monkeypatch.setattr(package, '_write_once', expire)
    model = ScriptedModel([action(WorkflowToolName.GET_RUN_CONTEXT) for _ in range(30)])
    result = run_lammps_agent_controller_package(model=model, destination=tmp_path/'agent', **args)
    assert result.controller.total_calls == 30 and result.controller.rejections == ()
    assert result.controller.final_elapsed_wall_time_seconds == 1800
    assert result.controller.turns[-1].exchange.elapsed_wall_time_seconds == 0
    assert verify_lammps_agent_controller_package(result.destination) == result


def test_many_format_rejections_restart_without_new_call_and_replay(tmp_path, monkeypatch):
    from src.ambit import lammps_agent_controller_package as package
    clock = Clock()
    args, backend = options()
    args.update(harness=LammpsWorkflowHarness(facts=time_bounded_facts(), backend=backend, monotonic=clock.monotonic), maximum_turns=None)
    first = Transport(always=True)
    complete = first.complete
    def delayed(payload, cfg):
        result = complete(payload, cfg)
        if len(first.requests) == 30:clock.now = 1800
        return result
    first.complete = delayed
    original = package._write_once
    def interrupt(path, payload):
        original(path, payload)
        if path.name == 'rejection-000030.json':raise KeyboardInterrupt()
    monkeypatch.setattr(package, '_write_once', interrupt)
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(first), destination=tmp_path/'agent', **args)
    assert first.requests[-1]['decision_budget'] == {'limit': None, 'used': 29, 'remaining_including_this_turn': None}
    checkpoint = json.loads((tmp_path/'agent.partial/checkpoints/rejection-000030.json').read_bytes())
    assert checkpoint['schema_version'] == 'ambit.lammps-agent-rejection/v0.3'
    assert checkpoint['decision_limit'] is None
    monkeypatch.setattr(package, '_write_once', original)
    args['harness'] = LammpsWorkflowHarness(facts=time_bounded_facts(), backend=backend, monotonic=clock.monotonic)
    second = Transport(always=True)
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(second), destination=tmp_path/'agent', **args)
    assert second.requests == [] and len(result.controller.rejections) == 30
    assert result.controller.reason == 'workflow-time-limit-reached' and backend.calls == []
    assert json.loads((result.destination/'controller-result.json').read_bytes())['schema_version'] == 'ambit.lammps-agent-controller-result/v0.8'
    assert verify_lammps_agent_controller_package(result.destination) == result
