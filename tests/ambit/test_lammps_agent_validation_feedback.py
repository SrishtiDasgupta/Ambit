from __future__ import annotations

import json

import pytest

from src.ambit.lammps_agent_controller import LammpsAgentDecisionError, run_lammps_agent_controller
from src.ambit.lammps_agent_controller_package import (
    run_lammps_agent_controller_package, verify_lammps_agent_controller_package,
)
from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from tests.ambit.test_lammps_agent_controller import SYSTEM_PROMPT, TASK_PROMPT, configuration
from tests.ambit.test_lammps_agent_model_adapter import response, canonical
from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts


class Transport:
    def __init__(self, *, always_invalid=False):
        self.requests = []
        self.always_invalid = always_invalid

    def complete(self, payload, config):
        request = json.loads(payload)
        self.requests.append(request)
        reply = json.loads(response(turn=request['turn']))
        if self.always_invalid or request['turn'] == 1:
            reply['action'].update(tool='submit_attempt', operation_id='lammps-attempt',
                                   launch={'nodes': 4, 'tasks': 2})
        return canonical(reply)


def options():
    backend = Backend()
    return dict(harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=backend),
                model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
                task_prompt=TASK_PROMPT, maximum_turns=2), backend


def test_rejection_is_feedback_and_consumes_a_turn_without_a_tool_action():
    args, backend = options()
    transport = Transport()
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    assert [r['turn'] for r in transport.requests] == [1, 2]
    feedback = transport.requests[1]['validation_feedback']
    assert transport.requests[1]['decision_budget'] == {
        'limit': 2, 'used': 1, 'remaining_including_this_turn': 1,
    }
    assert feedback[0]['action']['launch'] == {'nodes': 4, 'tasks': 2}
    assert feedback[0]['executed'] is False
    assert feedback[0]['validation_issue']['location'] == ['launch', 'tasks']
    assert 'divisible' in feedback[0]['validation_issue']['message']
    assert result.total_calls == 1
    assert len(result.rejections) == 1
    assert backend.launches == []
    assert (result.input_tokens, result.output_tokens) == (246, 34)
    assert result.reason == 'agent-turn-limit-reached'


def test_repeated_invalid_proposals_exhaust_the_same_budget_without_dispatch():
    args, backend = options()
    transport = Transport(always_invalid=True)
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    assert len(transport.requests) == 2
    assert len(result.rejections) == 2
    assert result.total_calls == 0
    assert result.reason == 'agent-turn-limit-reached'
    assert backend.launches == []


@pytest.mark.parametrize('historical', [False, True])
def test_rejections_survive_sealed_package_replay(tmp_path, historical):
    class Model(CanonicalLammpsAgentModel):
        def decide(self, request):
            try:
                return super().decide(request)
            except LammpsAgentDecisionError as error:
                if historical:
                    error.validation_issue = None
                raise

    args, backend = options()
    result = run_lammps_agent_controller_package(
        model=Model(Transport()), destination=tmp_path/'agent', **args)
    replayed = verify_lammps_agent_controller_package(result.destination)
    assert replayed == result
    assert len(replayed.controller.rejections) == 1
    feedback = replayed.controller.rejections[0].feedback()
    if historical:
        assert 'validation_issue' not in feedback
    else:
        assert feedback['validation_issue']['location'] == ['launch', 'tasks']
    assert replayed.controller.total_calls == 1
    assert backend.launches == []


def test_corrected_agent_can_complete_and_replay_a_full_workflow(tmp_path):
    from tests.ambit.test_lammps_agent_controller_package import nominal_actions
    from src.ambit.lammps_agent_controller import LammpsAgentControllerDisposition
    actions = nominal_actions()
    class Correcting(Transport):
        def complete(self, payload, config):
            request = json.loads(payload)
            if request['turn'] == 1:
                return super().complete(payload, config)
            self.requests.append(request)
            assert request['validation_feedback'][0]['executed'] is False
            assert request['validation_feedback'][0]['validation_issue']['location'] == ['launch', 'tasks']
            selected = actions.pop(0)
            reply = json.loads(response(turn=request['turn']))
            reply['action'].update(
                tool=selected.tool.value, artifact_ids=list(selected.artifact_ids),
                operation_id=selected.operation_id, attempt_id=selected.attempt_id,
                launch=selected.launch.as_document() if selected.launch else None,
                observation={'wait_seconds': selected.observation.wait_seconds} if selected.observation else None,
            )
            return canonical(reply)
    args, backend = options()
    args['maximum_turns'] = 8
    transport = Correcting()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(transport),
                                                destination=tmp_path/'complete', **args)
    assert result.controller.disposition is LammpsAgentControllerDisposition.SUCCEEDED
    assert result.controller.total_calls == 7
    assert result.controller.submission_count == 1
    assert len(result.controller.rejections) == 1
    assert len(transport.requests) == 8
    assert result.controller.input_tokens == 8 * 123
    assert verify_lammps_agent_controller_package(result.destination) == result


@pytest.mark.parametrize(('tool', 'field', 'value', 'location', 'rule'), [
    ('submit_attempt', 'launch', {'nodes': 4, 'tasks': 8, 'application': {
        'executable': '/example/application', 'arguments': [],
        'files': [{'path': '/work/valid.in', 'sha256': 'a' * 64},
                  {'path': 'selected.in', 'sha256': 'b' * 64}],
    }}, ['launch', 'application', 'files', 1, 'path'], '/work/'),
    ('submit_attempt', 'launch', {'nodes': 4, 'tasks': 8, 'application': {
        'executable': '/example/application', 'arguments': [],
        'files': [{'path': '/work/selected.in', 'sha256': 'wrong'}],
    }}, ['launch', 'application', 'files', 0, 'sha256'], '64 lowercase hexadecimal characters'),
    ('execute_command', 'command', {'argv': ['/bin/check'], 'cwd': '/work',
        'stdin_base64': '!', 'timeout_seconds': 10}, ['command', 'stdin_base64'], 'base64'),
    ('observe_attempt', 'observation', {'wait_seconds': 61},
        ['observation', 'wait_seconds'], '0..60'),
    ('inspect_path', 'inspection', {'scope': 'workspace', 'path': '.', 'operation': 'list', 'offset': 0},
        ['inspection', 'limit'], 'required'),
])
def test_distinct_validator_errors_reach_the_next_model_request(tool, field, value, location, rule):
    class InvalidThenContext(Transport):
        def complete(self, payload, config):
            request = json.loads(payload)
            self.requests.append(request)
            reply = json.loads(response(turn=request['turn']))
            if request['turn'] == 1:
                reply['action'].update(tool=tool, **{field: value})
            return canonical(reply)

    args, backend = options()
    transport = InvalidThenContext()
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    feedback, = transport.requests[1]['validation_feedback']
    assert feedback['validation_issue']['location'] == location
    assert rule in feedback['validation_issue']['message']
    assert 'selected.in' not in feedback['validation_issue']['message']
    assert feedback['action'][field] == value
    assert feedback['executed'] is False
    assert result.total_calls == 1 and backend.launches == []


def test_restart_after_durable_rejection_does_not_repeat_the_model_request(tmp_path, monkeypatch):
    from src.ambit import lammps_agent_controller_package as package
    args, backend = options()
    original = package._write_once
    def interrupt(path, payload):
        original(path, payload)
        if path.name == 'rejection-000001.json':
            raise KeyboardInterrupt('after durable rejection')
    monkeypatch.setattr(package, '_write_once', interrupt)
    first = Transport()
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(first),
                                            destination=tmp_path/'agent', **args)
    monkeypatch.setattr(package, '_write_once', original)
    args, _ = options()
    second = Transport()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(second),
                                                destination=tmp_path/'agent', **args)
    assert [r['turn'] for r in first.requests] == [1]
    assert [r['turn'] for r in second.requests] == [2]
    assert second.requests[0]['validation_feedback'][0]['executed'] is False
    assert len(result.controller.rejections) == 1


def test_partial_rejection_does_not_allow_a_larger_restart_budget(tmp_path, monkeypatch):
    from src.ambit import lammps_agent_controller_package as package
    from src.ambit.lammps_agent_controller import LammpsAgentControllerError
    args, _ = options()
    original = package._write_once
    def interrupt(path, payload):
        original(path, payload)
        if path.name == 'rejection-000001.json':
            raise KeyboardInterrupt()
    monkeypatch.setattr(package, '_write_once', interrupt)
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(Transport()),
                                            destination=tmp_path/'agent', **args)
    monkeypatch.setattr(package, '_write_once', original)
    args, _ = options()
    args['maximum_turns'] = 3
    transport = Transport()
    with pytest.raises(LammpsAgentControllerError, match='restart decision budget'):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(transport),
                                            destination=tmp_path/'agent', **args)
    assert transport.requests == []


def test_foreign_response_is_not_treated_as_a_correctable_action():
    class Foreign(Transport):
        def complete(self, payload, config):
            self.requests.append(json.loads(payload))
            return response(run_id='foreign-run')
    args, backend = options()
    transport = Foreign()
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    assert len(transport.requests) == 1
    assert result.rejections == ()
    assert result.reason == 'model-decision-unavailable'
    assert backend.launches == []


def test_slow_rejected_decision_cannot_get_an_extra_request_after_deadline():
    from tests.ambit.test_workflow_observation_request import Clock
    clock = Clock()
    backend = Backend()
    transport = Transport(always_invalid=True)
    complete = transport.complete
    def slow(payload, config):
        clock.now = 600
        return complete(payload, config)
    transport.complete = slow
    result = run_lammps_agent_controller(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, monotonic=clock.monotonic),
        model=CanonicalLammpsAgentModel(transport), model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT, task_prompt=TASK_PROMPT, maximum_turns=2)
    assert len(transport.requests) == 1
    assert result.reason == 'workflow-time-limit-reached'
    assert result.total_calls == 0
    assert len(result.rejections) == 1


def test_restart_preserves_time_spent_in_rejected_model_decision(tmp_path, monkeypatch):
    from src.ambit import lammps_agent_controller_package as package
    from tests.ambit.test_workflow_observation_request import Clock
    clock = Clock()
    first = Transport()
    complete = first.complete
    def slow(payload, config):
        clock.now = 600
        return complete(payload, config)
    first.complete = slow
    original = package._write_once
    def interrupt(path, payload):
        original(path, payload)
        if path.name == 'rejection-000001.json':
            raise KeyboardInterrupt()
    monkeypatch.setattr(package, '_write_once', interrupt)
    args, _ = options()
    args['harness'] = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend(), monotonic=clock.monotonic)
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(first),
                                            destination=tmp_path/'agent', **args)
    monkeypatch.setattr(package, '_write_once', original)
    args, _ = options()
    second = Transport()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(second),
                                                destination=tmp_path/'agent', **args)
    assert second.requests == []
    assert result.controller.reason == 'workflow-time-limit-reached'
    assert len(result.controller.rejections) == 1
    assert verify_lammps_agent_controller_package(result.destination) == result


@pytest.mark.parametrize('changed_field', ['action', 'validation_issue'])
def test_resealed_rejection_cannot_change_its_recorded_action_or_issue(tmp_path, changed_field):
    import base64
    import hashlib
    from src.ambit import lammps_agent_controller_package as package
    args, _ = options()
    result = run_lammps_agent_controller_package(
        model=CanonicalLammpsAgentModel(Transport()), destination=tmp_path/'agent', **args)
    path = result.destination/'checkpoints/rejection-000001.json'
    value = json.loads(path.read_bytes())
    if changed_field == 'action':
        changed = canonical({'tool': 'prepare_run'})
        value.update(action_base64=base64.b64encode(changed).decode(),
                     action_sha256=hashlib.sha256(changed).hexdigest())
    else:
        value['validation_issue']['location'] = ['launch', 'nodes']
    path.chmod(0o600)
    path.write_bytes(canonical(value))
    path.chmod(0o400)
    manifest = result.destination/'SHA256SUMS'
    manifest.chmod(0o600)
    manifest.write_bytes(package._manifest(result.destination))
    manifest.chmod(0o400)
    with pytest.raises(package.LammpsAgentControllerPackageError, match='rejection source replay'):
        verify_lammps_agent_controller_package(result.destination)
