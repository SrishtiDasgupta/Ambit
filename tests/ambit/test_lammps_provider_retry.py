"""Provider retries preserve one decision, every attempt and the time budget."""
from __future__ import annotations

import json
import ssl
from dataclasses import replace

import pytest

from src.ambit.lammps_blablador_transport import BlabladorHttpResponse, LammpsBlabladorTransport, LammpsBlabladorTransportError
from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel, encode_lammps_agent_model_request
from tests.ambit.test_lammps_blablador_transport import model_request, configuration, provider_body


class Clock:
    def __init__(self):
        self.now = 0.0
        self.delays = []
    def __call__(self):
        return self.now
    def sleep(self, delay):
        self.delays.append(delay)
        self.now += delay


class Outcomes:
    def __init__(self, values, clock=None, seconds=0):
        self.values = list(values)
        self.calls = []
        self.clock = clock
        self.seconds = seconds
    def __call__(self, endpoint, headers, payload, timeout):
        self.calls.append((payload, timeout))
        if self.clock:
            self.clock.now += self.seconds
        value = self.values.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value


def test_timeout_then_gateway_failure_then_success_uses_one_request_and_exponential_waits():
    clock = Clock()
    post = Outcomes([TimeoutError('private network detail'), BlabladorHttpResponse(503,b'busy'),
                     BlabladorHttpResponse(200,provider_body())])
    transport = LammpsBlabladorTransport(api_key='test-only',post=post,sleeper=clock.sleep,clock=clock)
    decision = CanonicalLammpsAgentModel(transport).decide(model_request())
    assert len(post.calls)==3 and len({payload for payload,_ in post.calls})==1
    assert clock.delays==[60.0,120.0]
    failures=json.loads(decision.response_payload)['provider_failures']
    assert [f['reason_code'] for f in failures]==['provider-timeout','provider-http-error']
    assert failures[0]['http_status'] is None and failures[0]['provider_response_base64'] is None
    assert failures[0]['provider_response_sha256'] is None
    assert decision.input_tokens==70 and decision.output_tokens==40


@pytest.mark.parametrize('failure', [TimeoutError('secret'), ConnectionResetError('secret')])
def test_exhaustion_retains_all_uncertain_attempts_without_claiming_zero_requests(failure):
    clock=Clock();post=Outcomes([failure,failure,failure])
    transport=LammpsBlabladorTransport(api_key='test-only',post=post,sleeper=clock.sleep,clock=clock)
    with pytest.raises(LammpsBlabladorTransportError) as caught:
        transport.complete(encode_lammps_agent_model_request(model_request()),configuration())
    error=caught.value
    assert error.reason_code in {'provider-timeout','provider-connection-error'}
    assert len(error.provider_attempts)==3 and len(post.calls)==3
    assert [v.backoff_seconds for v in error.provider_attempts]==[60,120,0]
    assert all(v.provider_response is None and v.http_status is None for v in error.provider_attempts)
    assert all(v.provider_request==error.provider_request for v in error.provider_attempts)
    assert 'secret' not in str(error)


def test_rate_limit_can_recover_but_authentication_and_invalid_reply_are_not_retried():
    clock=Clock();post=Outcomes([BlabladorHttpResponse(429,b'busy'),BlabladorHttpResponse(200,provider_body())])
    CanonicalLammpsAgentModel(LammpsBlabladorTransport(api_key='test-only',post=post,sleeper=clock.sleep,clock=clock)).decide(model_request())
    assert len(post.calls)==2 and clock.delays==[60.0]
    for status,body in [(401,b'unauthorized'),(403,b'forbidden'),(200,b'not json')]:
        post=Outcomes([BlabladorHttpResponse(status,body)]);clock=Clock()
        with pytest.raises(LammpsBlabladorTransportError):
            LammpsBlabladorTransport(api_key='test-only',post=post,sleeper=clock.sleep,clock=clock).complete(
                encode_lammps_agent_model_request(model_request()),configuration())
        assert len(post.calls)==1 and clock.delays==[]


def test_certificate_verification_failure_is_retained_and_not_retried():
    clock=Clock();post=Outcomes([ssl.SSLCertVerificationError('private certificate detail')])
    with pytest.raises(LammpsBlabladorTransportError) as caught:
        LammpsBlabladorTransport(api_key='test-only',post=post,sleeper=clock.sleep,clock=clock).complete(
            encode_lammps_agent_model_request(model_request()),configuration())
    assert len(post.calls)==1 and clock.delays==[]
    assert caught.value.reason_code=='provider-tls-error'
    assert len(caught.value.provider_attempts)==1


def test_remaining_workflow_budget_limits_request_timeout_and_prevents_another_attempt():
    request=model_request()
    limit=json.loads(encode_lammps_agent_model_request(request))['tool_contract']['wall_time_limit_seconds']
    request=replace(request,runtime_state=replace(request.runtime_state,elapsed_wall_time_seconds=limit-3))
    clock=Clock();post=Outcomes([TimeoutError('late')],clock,seconds=3)
    with pytest.raises(LammpsBlabladorTransportError) as caught:
        LammpsBlabladorTransport(api_key='test-only',post=post,sleeper=clock.sleep,clock=clock).complete(
            encode_lammps_agent_model_request(request),configuration())
    assert post.calls[0][1]==3 and len(post.calls)==1 and clock.delays==[]
    assert len(caught.value.provider_attempts)==1
    assert caught.value.provider_attempts[0].backoff_seconds==0


def test_minute_backoffs_include_request_time_and_keep_the_same_model_and_timeout():
    clock=Clock()
    post=Outcomes([TimeoutError('first'),BlabladorHttpResponse(502,b'busy'),
                   BlabladorHttpResponse(200,provider_body())],clock,seconds=60)
    transport=LammpsBlabladorTransport(api_key='test-only',timeout_seconds=60,
                                      post=post,sleeper=clock.sleep,clock=clock)
    decision=CanonicalLammpsAgentModel(transport).decide(model_request())
    assert clock.delays==[60.0,120.0]
    assert clock.now==360
    assert len(post.calls)==3 and len({payload for payload,_ in post.calls})==1
    assert [timeout for _,timeout in post.calls]==[60,60,60]
    request=json.loads(post.calls[0][0])
    assert request['model']==configuration().model_id
    failures=json.loads(decision.response_payload)['provider_failures']
    assert [failure['backoff_seconds'] for failure in failures]==[60,120]


def test_no_minute_wait_or_new_attempt_when_remaining_budget_cannot_fit_it():
    request=model_request()
    limit=json.loads(encode_lammps_agent_model_request(request))['tool_contract']['wall_time_limit_seconds']
    request=replace(request,runtime_state=replace(request.runtime_state,elapsed_wall_time_seconds=limit-65))
    clock=Clock();post=Outcomes([TimeoutError('first')],clock,seconds=5)
    with pytest.raises(LammpsBlabladorTransportError) as caught:
        LammpsBlabladorTransport(api_key='test-only',timeout_seconds=60,
            post=post,sleeper=clock.sleep,clock=clock).complete(
                encode_lammps_agent_model_request(request),configuration())
    assert len(post.calls)==1 and clock.delays==[] and clock.now==5
    assert caught.value.provider_attempts[0].backoff_seconds==0


def test_an_exhausted_budget_starts_no_provider_request():
    request=model_request()
    limit=json.loads(encode_lammps_agent_model_request(request))['tool_contract']['wall_time_limit_seconds']
    request=replace(request,runtime_state=replace(request.runtime_state,elapsed_wall_time_seconds=limit))
    post=Outcomes([])
    with pytest.raises(LammpsBlabladorTransportError) as caught:
        LammpsBlabladorTransport(api_key='test-only',post=post).complete(
            encode_lammps_agent_model_request(request),configuration())
    assert post.calls==[] and caught.value.reason_code=='provider-time-budget-exhausted'


def test_exhausted_timeouts_seal_and_replay_as_attempted_unknown_response_requests(tmp_path):
    from src.ambit.lammps_agent_controller_package import run_lammps_agent_controller_package, verify_lammps_agent_controller_package
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from tests.ambit.test_lammps_workflow_harness import runtime_facts, Backend
    from tests.ambit.test_lammps_agent_controller import SYSTEM_PROMPT, TASK_PROMPT
    clock=Clock();post=Outcomes([TimeoutError(),TimeoutError(),TimeoutError()])
    transport=LammpsBlabladorTransport(api_key='test-only',post=post,sleeper=clock.sleep,clock=clock)
    result=run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(),backend=Backend(),monotonic=clock),
        model=CanonicalLammpsAgentModel(transport),model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,task_prompt=TASK_PROMPT,destination=tmp_path/'timeout-evidence')
    replay=verify_lammps_agent_controller_package(result.destination)
    failure=replay.controller.model_failure
    assert failure.reason_code=='provider-timeout' and len(failure.provider_attempts)==3
    assert replay.controller.total_calls==0 and replay.controller.submission_count==0
    assert all(attempt.provider_response is None for attempt in failure.provider_attempts)
    assert [attempt.backoff_seconds for attempt in failure.provider_attempts]==[60,120,0]
    assert clock.now==180


def test_replay_rejects_a_fabricated_response_for_a_connection_timeout():
    from src.ambit.lammps_agent_controller import LammpsAgentModelFailure, LammpsAgentProviderAttempt
    from src.ambit.lammps_agent_controller_package import _model_failure_payload, _decode_model_failure, LammpsAgentControllerPackageError
    request=model_request()
    attempt=LammpsAgentProviderAttempt(1,'provider-timeout',b'{}\n',b'fake HTTP response',None,0)
    failure=LammpsAgentModelFailure(reason_code='provider-timeout',turn=1,stage=request.stage,
        provider_request=b'{}\n',provider_attempts=(attempt,))
    with pytest.raises(LammpsAgentControllerPackageError,match='attempts disagree'):
        _decode_model_failure(_model_failure_payload(failure),expected_schema='ambit.lammps-agent-model-failure/v0.3')
