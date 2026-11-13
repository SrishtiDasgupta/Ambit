from __future__ import annotations

import json
from dataclasses import replace

import pytest

from src.ambit.lammps_workflow_harness import LammpsBackendOutcome, LammpsWorkflowHarness
from src.ambit.schemas.workflow_command_request import WorkflowCommandRequest
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName, WorkflowToolResultOutcome
from src.ambit.storage.jsonl_workflow_tool_journal import decode_workflow_tool_journal, encode_workflow_tool_journal
from tests.ambit.test_lammps_workflow_harness import Backend, call, runtime_facts


class CommandBackend(Backend):
    def execute_command(self, facts, *, command):
        self.calls.append(('command', command))
        return LammpsBackendOutcome.succeeded('command-exited', payload=b'actual-result')


def test_execution_context_does_not_mislabel_extended_facts_as_the_old_schema():
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=CommandBackend())
    response = harness.execute(call(harness, WorkflowToolName.GET_RUN_CONTEXT))
    document = json.loads(response.payload)
    assert document['schema_version'] == 'ambit.workflow-execution-context/v0.1'
    assert document['runtime_facts']['run_id'] == runtime_facts().run_id
    assert document['command_environment'] is None


def test_command_is_an_explicit_choice_with_exact_journal_round_trip():
    backend = CommandBackend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    command = WorkflowCommandRequest(('/bin/sh', '/work/diagnose.sh'), '/work', b'input\x00', 1)
    request = replace(call(harness, WorkflowToolName.EXECUTE_COMMAND), command=command)
    response = harness.execute(request)
    assert backend.calls == [('command', command)]
    assert response.payload == b'actual-result'
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges)) == harness.exchanges


def test_missing_or_misplaced_command_never_reaches_backend():
    backend = CommandBackend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    missing = harness.execute(call(harness, WorkflowToolName.EXECUTE_COMMAND))
    assert missing.exchange.result.reason == 'command-request-required'
    misplaced = harness.execute(replace(call(harness, WorkflowToolName.GET_RUN_CONTEXT),
        command=WorkflowCommandRequest(('/bin/true',), '/work', b'', 1)))
    assert misplaced.exchange.result.reason == 'command-request-not-admitted'
    assert backend.calls == []


def test_command_cannot_extend_remaining_run_budget():
    backend = CommandBackend()
    clock = [0.0]
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, monotonic=lambda: clock[0])
    clock[0] = 599
    response = harness.execute(replace(call(harness, WorkflowToolName.EXECUTE_COMMAND),
        command=WorkflowCommandRequest(('/bin/true',), '/work', b'', 2)))
    assert response.exchange.result.reason == 'command-timeout-exceeds-budget'
    assert backend.calls == []


def test_wire_and_checkpoint_preserve_commands_without_inventing_defaults():
    from src.ambit.lammps_agent_controller_package import _decision_checkpoint_payload, _decode_decision_checkpoint
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
    from tests.ambit.test_lammps_agent_model_adapter import Transport, response, request, canonical
    command = WorkflowCommandRequest(('/bin/sh', '-c', 'cat > /work/run.sh'), '/work', b'printf hello\n', 5)
    document = json.loads(response())
    document['action'].update(tool='execute_command', command=command.as_document())
    decision = CanonicalLammpsAgentModel(Transport(canonical(document))).decide(request())
    assert decision.action.command == command
    payload = _decision_checkpoint_payload(sequence=1, decision=decision)
    assert _decode_decision_checkpoint(payload, sequence=1) == decision


def test_interruption_after_side_effect_never_reexecutes_pending_command(tmp_path):
    from src.ambit.lammps_agent_controller import LammpsAgentAction
    from src.ambit.lammps_agent_controller_package import (
        LammpsAgentControllerPackageError, run_lammps_agent_controller_package,
    )
    from tests.ambit.test_lammps_agent_controller import ScriptedModel, configuration, SYSTEM_PROMPT, TASK_PROMPT
    marker = tmp_path / 'execution-count'

    class InterruptedBackend(CommandBackend):
        def execute_command(self, facts, *, command):
            with marker.open('ab') as stream:
                stream.write(b'executed\n')
            raise SystemExit('simulated interruption after the native effect')

    command = WorkflowCommandRequest(('/bin/true',), '/work', b'', 1)
    destination = tmp_path / 'agent'

    def run(backend):
        return run_lammps_agent_controller_package(
            harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=backend),
            model=ScriptedModel([LammpsAgentAction(WorkflowToolName.EXECUTE_COMMAND, command=command)]),
            model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
            task_prompt=TASK_PROMPT, destination=destination,
        )

    with pytest.raises(SystemExit):
        run(InterruptedBackend())
    with pytest.raises(LammpsAgentControllerPackageError, match='command outcome is unknown'):
        run(InterruptedBackend())
    assert marker.read_bytes() == b'executed\n'
    assert not destination.exists()
    assert (tmp_path / 'agent.partial/checkpoints/decision-000001.json').is_file()
