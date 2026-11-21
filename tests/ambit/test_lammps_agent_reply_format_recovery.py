"""Malformed replies consume decisions without becoming tool exchanges."""
import base64
import hashlib
import json

import pytest

from src.ambit.lammps_agent_controller import run_lammps_agent_controller
from src.ambit.lammps_agent_controller_package import (
    run_lammps_agent_controller_package, verify_lammps_agent_controller_package,
)
from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
from tests.ambit.test_lammps_agent_validation_feedback import options
from tests.ambit.test_lammps_agent_model_adapter import canonical, response


def rejected_reply(request, content):
    model = request['model_configuration']
    value = json.loads(response(turn=request['turn'], provider=model['provider'], model_id=model['model_id']))
    value.pop('action')
    value['schema_version'] = 'ambit.lammps-agent-model-reply-rejection/v0.1'
    provider_request = canonical(dict(model=model['model_id'], messages=[dict(role='system', content='format check')]))
    if model['provider'] == 'blablador':
        from src.ambit.lammps_blablador_transport import _provider_request, _sampling
        from src.ambit.lammps_agent_controller import LammpsAgentModelConfiguration
        config = LammpsAgentModelConfiguration(provider=model['provider'], model_id=model['model_id'],
            sampling_parameters=canonical(model['sampling_parameters']))
        provider_request = _provider_request(request, config, _sampling(request, config))
    value['provider_request_base64'] = base64.b64encode(provider_request).decode()
    value['provider_request_sha256'] = hashlib.sha256(provider_request).hexdigest()
    try:
        action = json.loads(content)
        code = 'non-object-action' if not isinstance(action, dict) else 'action-field-set'
    except ValueError:
        action = None
        code = 'non-json-content'
    fields = {'tool', 'artifact_ids', 'operation_id', 'attempt_id', 'command', 'launch', 'inspection', 'observation'}
    value['rejection'] = dict(code=code, missing_fields=sorted(fields-set(action)) if isinstance(action, dict) else [])
    provider = canonical(dict(model=model['model_id'], usage=dict(prompt_tokens=123, completion_tokens=17),
        choices=[dict(finish_reason='stop', message=dict(content=content))]))
    value['provider_response_base64'] = base64.b64encode(provider).decode()
    value['provider_response_sha256'] = hashlib.sha256(provider).hexdigest()
    return canonical(value)


class Transport:
    def __init__(self, content='{"command":null}', *, always=False):
        self.content, self.always, self.requests = content, always, []

    def complete(self, payload, config):
        request = json.loads(payload)
        self.requests.append(request)
        return (rejected_reply(request, self.content) if self.always or request['turn'] == 1
                else response(turn=request['turn']))


@pytest.mark.parametrize('content', ['{"command":null}', 'I will inspect the task first.', '[]'])
def test_format_rejection_is_feedback_not_an_executed_action(content):
    args, backend = options()
    transport = Transport(content)
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    assert [r['turn'] for r in transport.requests] == [1, 2]
    assert len(result.rejections) == 1 and result.total_calls == 1
    rejected = result.rejections[0]
    assert rejected.action_payload is None
    feedback = transport.requests[1]['validation_feedback'][0]
    assert feedback['executed'] is False and feedback['action'] is None
    assert feedback['reason'] == 'model-reply-format-invalid'
    assert feedback['code'] in {'non-json-content', 'non-object-action', 'action-field-set'}
    assert transport.requests[1]['decision_budget']['used'] == 1
    assert (result.input_tokens, result.output_tokens) == (246, 34)
    assert backend.calls == [] and backend.launches == []


def test_repeated_format_errors_exhaust_decisions_without_backend_calls():
    args, backend = options()
    transport = Transport(always=True)
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    assert len(transport.requests) == len(result.rejections) == 2
    assert result.total_calls == 0 and backend.calls == [] and backend.launches == []
    assert result.reason == 'agent-turn-limit-reached'


def test_slow_format_rejection_preserves_wall_time_limit():
    from tests.ambit.test_workflow_observation_request import Clock
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from tests.ambit.test_lammps_workflow_harness import runtime_facts
    clock = Clock()
    args, backend = options()
    args['harness'] = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, monotonic=clock.monotonic)
    transport = Transport(always=True)
    complete = transport.complete
    def slow(payload, config):
        clock.now = 600
        return complete(payload, config)
    transport.complete = slow
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    assert len(transport.requests) == len(result.rejections) == 1
    assert result.reason == 'workflow-time-limit-reached' and result.total_calls == 0
    assert backend.launches == []


def test_permanent_provider_failure_is_not_format_feedback():
    from src.ambit.lammps_agent_controller import LammpsAgentDecisionError
    class Permanent:
        def complete(self, payload, config):
            raise LammpsAgentDecisionError('provider-http-error', http_status=401)
    args, backend = options()
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(Permanent()), **args)
    assert result.reason == 'model-decision-unavailable' and result.rejections == ()
    assert result.model_failure.http_status == 401 and result.total_calls == 0
    assert backend.launches == []


def test_backend_exception_reaches_next_decision_as_tool_failure_not_format_rejection():
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts
    class FailingBackend(Backend):
        def prepare_run(self, facts):
            raise OSError('private backend detail must not become a fabricated action')
    class Preparing(Transport):
        def complete(self, payload, config):
            request = json.loads(payload)
            self.requests.append(request)
            reply = json.loads(response(turn=request['turn']))
            reply['action']['tool'] = 'prepare_run'
            return canonical(reply)
    args, _ = options()
    backend = FailingBackend()
    args['harness'] = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    transport = Preparing()
    result = run_lammps_agent_controller(model=CanonicalLammpsAgentModel(transport), **args)
    observed = transport.requests[1]['observations'][0]['exchange']['result']
    assert observed['outcome'] == 'failed' and observed['reason'] == 'backend-operation-failed'
    assert result.rejections == () and result.total_calls == 2
    assert result.reason == 'agent-turn-limit-reached' and backend.launches == []


def test_format_rejection_seals_and_replays_with_explicit_new_schemas(tmp_path):
    args, _ = options()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(Transport()),
        destination=tmp_path/'agent', **args)
    assert verify_lammps_agent_controller_package(result.destination) == result
    checkpoint = json.loads((result.destination/'checkpoints/rejection-000001.json').read_bytes())
    assert checkpoint['schema_version'] == 'ambit.lammps-agent-rejection/v0.2'
    assert checkpoint['action_base64'] is None and checkpoint['action_sha256'] is None
    assert json.loads((result.destination/'controller-result.json').read_bytes())['schema_version'] == 'ambit.lammps-agent-controller-result/v0.7'


def test_restart_after_format_checkpoint_does_not_repeat_rejected_request(tmp_path, monkeypatch):
    from src.ambit import lammps_agent_controller_package as package
    original = package._write_once
    def interrupt(path, payload):
        original(path, payload)
        if path.name == 'rejection-000001.json':
            raise KeyboardInterrupt()
    monkeypatch.setattr(package, '_write_once', interrupt)
    first = Transport()
    args, _ = options()
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(first), destination=tmp_path/'agent', **args)
    monkeypatch.setattr(package, '_write_once', original)
    second = Transport()
    args, backend = options()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(second), destination=tmp_path/'agent', **args)
    assert [r['turn'] for r in first.requests] == [1]
    assert [r['turn'] for r in second.requests] == [2]
    assert second.requests[0]['validation_feedback'][0]['executed'] is False
    assert len(result.controller.rejections) == 1 and backend.launches == []


def test_bbd_format_checkpoint_preserves_request_time_separately_for_exact_replay(tmp_path, monkeypatch):
    from dataclasses import replace
    from src.ambit import lammps_agent_controller_package as package
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from tests.ambit.test_lammps_workflow_harness import runtime_facts
    from tests.ambit.test_workflow_observation_request import Clock
    clock = Clock()
    class Delayed(Transport):
        def complete(self, payload, config):
            request = json.loads(payload)
            self.requests.append(request)
            if request['turn'] == 2:
                clock.now = 20
                return rejected_reply(request, self.content)
            return response(turn=request['turn'], provider=config.provider, model_id=config.model_id)
    original = package._write_once
    def interrupt(path, payload):
        original(path, payload)
        if path.name == 'turn-000001.json':clock.now = 10
        if path.name == 'rejection-000001.json':raise KeyboardInterrupt()
    monkeypatch.setattr(package, '_write_once', interrupt)
    args, backend = options()
    args['maximum_turns'] = 3
    args['model_configuration'] = replace(args['model_configuration'], provider='blablador',
        sampling_parameters=canonical(dict(temperature=0, top_p=1, max_tokens=8192)))
    args['harness'] = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, monotonic=clock.monotonic)
    first = Delayed()
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(first), destination=tmp_path/'agent', **args)
    checkpoint = json.loads((tmp_path/'agent.partial/checkpoints/rejection-000001.json').read_bytes())
    assert checkpoint['request_elapsed_wall_time_seconds'] == 10
    assert checkpoint['elapsed_wall_time_seconds'] == 20
    monkeypatch.setattr(package, '_write_once', original)
    args['harness'] = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend, monotonic=clock.monotonic)
    second = Delayed()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(second), destination=tmp_path/'agent', **args)
    assert [request['turn'] for request in second.requests] == [3]
    assert result.controller.rejections[0].request_elapsed_wall_time_seconds == 10
    assert verify_lammps_agent_controller_package(result.destination) == result
    assert backend.launches == []


def test_format_restart_after_submission_never_repeats_the_job(tmp_path, monkeypatch):
    from src.ambit import lammps_agent_controller_package as package
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from tests.ambit.test_lammps_workflow_harness import runtime_facts
    class AfterSubmission(Transport):
        def complete(self, payload, config):
            request = json.loads(payload)
            self.requests.append(request)
            if request['turn'] == 3:
                return rejected_reply(request, self.content)
            reply = json.loads(response(turn=request['turn']))
            if request['turn'] <= 2:
                reply['action'].update(tool='prepare_run' if request['turn'] == 1 else 'submit_attempt',
                    operation_id=None if request['turn'] == 1 else 'lammps-attempt',
                    launch=None if request['turn'] == 1 else {'nodes': 1, 'tasks': 2})
            return canonical(reply)
    original = package._write_once
    def interrupt(path, payload):
        original(path, payload)
        if path.name == 'rejection-000001.json':raise KeyboardInterrupt()
    monkeypatch.setattr(package, '_write_once', interrupt)
    args, backend = options()
    args['maximum_turns'] = 4
    first = AfterSubmission()
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(first), destination=tmp_path/'agent', **args)
    assert len(backend.launches) == 1
    monkeypatch.setattr(package, '_write_once', original)
    args['harness'] = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    second = AfterSubmission()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(second), destination=tmp_path/'agent', **args)
    assert [r['turn'] for r in second.requests] == [4]
    assert result.controller.submission_count == len(backend.launches) == 1
    assert verify_lammps_agent_controller_package(result.destination) == result


def test_resealed_format_checkpoint_cannot_change_provider_content(tmp_path):
    from src.ambit import lammps_agent_controller_package as package
    args, _ = options()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(Transport()), destination=tmp_path/'agent', **args)
    path = result.destination/'checkpoints/rejection-000001.json'
    record = json.loads(path.read_bytes())
    envelope = json.loads(base64.b64decode(record['response_base64']))
    envelope['provider_response_base64'] = base64.b64encode(b'{}\n').decode()
    envelope['provider_response_sha256'] = hashlib.sha256(b'{}\n').hexdigest()
    payload = canonical(envelope)
    record.update(response_base64=base64.b64encode(payload).decode(), response_sha256=hashlib.sha256(payload).hexdigest())
    path.chmod(0o600); path.write_bytes(canonical(record)); path.chmod(0o400)
    manifest = result.destination/'SHA256SUMS'
    manifest.chmod(0o600); manifest.write_bytes(package._manifest(result.destination)); manifest.chmod(0o400)
    with pytest.raises(package.LammpsAgentControllerPackageError):
        verify_lammps_agent_controller_package(result.destination)


@pytest.mark.parametrize('schema,action', [
    ('ambit.lammps-agent-rejection/v0.1', None),
    ('ambit.lammps-agent-rejection/v0.3', None),
    ('ambit.lammps-agent-rejection/v0.2', {'tool': 'prepare_run'}),
])
def test_format_checkpoint_schema_and_null_action_cannot_be_relabelled(tmp_path, schema, action):
    from src.ambit import lammps_agent_controller_package as package
    args, _ = options()
    result = run_lammps_agent_controller_package(model=CanonicalLammpsAgentModel(Transport()), destination=tmp_path/'agent', **args)
    path = result.destination/'checkpoints/rejection-000001.json'
    record = json.loads(path.read_bytes())
    record['schema_version'] = schema
    if action is not None:
        payload = canonical(action)
        record.update(action_base64=base64.b64encode(payload).decode(), action_sha256=hashlib.sha256(payload).hexdigest())
    path.chmod(0o600); path.write_bytes(canonical(record)); path.chmod(0o400)
    manifest = result.destination/'SHA256SUMS'
    manifest.chmod(0o600); manifest.write_bytes(package._manifest(result.destination)); manifest.chmod(0o400)
    with pytest.raises(package.LammpsAgentControllerPackageError):
        verify_lammps_agent_controller_package(result.destination)
