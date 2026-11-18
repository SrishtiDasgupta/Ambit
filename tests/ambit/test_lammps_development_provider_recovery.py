"""Long development recovery retains all attempts without replaying workflow work."""
import hashlib
import json
from dataclasses import replace

import pytest

from src.ambit.lammps_blablador_transport import (
    BlabladorHttpResponse, LammpsBlabladorTransport, LammpsBlabladorTransportError,
    development_provider_backoffs,
)
from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
from src.ambit.lammps_workflow_protocol import lammps_workflow_tool_contract
from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_tool_contract
from tests.ambit.test_lammps_blablador_transport import model_request, provider_body
from tests.ambit.test_lammps_provider_retry import Clock, Outcomes


def request():
    value = model_request()
    payload = encode_workflow_tool_contract(lammps_workflow_tool_contract(version="0.11"))
    return replace(value, runtime_facts=replace(value.runtime_facts,
                   tool_contract_sha256=hashlib.sha256(payload).hexdigest()))


@pytest.mark.parametrize("succeed", [True, False])
def test_thirtieth_attempt_is_reached_and_preserved_without_changing_request(succeed):
    clock = Clock()
    last = BlabladorHttpResponse(200, provider_body()) if succeed else TimeoutError()
    post = Outcomes([TimeoutError() for _ in range(29)] + [last], clock, seconds=180)
    transport = LammpsBlabladorTransport(api_key="test-only", timeout_seconds=180,
        transient_attempt_limit=30, transient_backoff_seconds=development_provider_backoffs(),
        post=post, clock=clock, sleeper=clock.sleep)
    model = CanonicalLammpsAgentModel(transport)
    if succeed:
        decision = model.decide(request())
        failures = json.loads(decision.response_payload)["provider_failures"]
        assert len(failures) == 29
        assert failures[-1]["sequence"] == 29
        assert decision.input_tokens == 70
    else:
        with pytest.raises(LammpsBlabladorTransportError) as caught:
            model.decide(request())
        assert len(caught.value.provider_attempts) == 30
        assert caught.value.provider_attempts[-1].sequence == 30
        assert caught.value.provider_attempts[-1].backoff_seconds == 0
    assert len(post.calls) == 30
    assert len({payload for payload, _ in post.calls}) == 1
    assert [timeout for _, timeout in post.calls] == [180] * 30
    assert clock.delays == [60.0, 120.0, 240.0] + [300.0] * 26
    assert clock.now == 13620


def test_development_pair_pins_long_window_for_both_roles_and_thirty_provider_attempts():
    from tests.ambit.test_lammps_paired_diagnostic import configuration
    from src.ambit.lammps_paired_diagnostic import build_documents
    from src.ambit.lammps_agent_controller_cli import parser as agent_parser
    from src.ambit.lammps_deterministic_controller_cli import parser as deterministic_parser
    cfg = configuration()
    cfg.update(agent_interface="command-capable", development_provider_recovery=True, controller_seconds=18600)
    docs = build_documents(cfg)
    for role, parser in [("agentic", agent_parser), ("deterministic", deterministic_parser)]:
        contract = json.loads(docs[role + "-tool-contract.json"])
        assert contract["wall_time_limit_seconds"] == 18000
        launch = json.loads(docs[role + "-launch.json"])
        args = parser().parse_args(launch["argv"][launch["argv"].index("run"):])
        assert args.development_diagnostic is True
        assert launch["timeout_seconds"] == 18600
        assert args.tool_contract_sha256 == hashlib.sha256(docs[role + "-tool-contract.json"]).hexdigest()
        if role == "agentic":
            assert args.http_timeout_seconds == 180


@pytest.mark.parametrize("interface,version", [("command-capable", "0.11"), ("structured-tools", "0.12")])
def test_development_does_not_change_declared_interface_capabilities(interface, version):
    from tests.ambit.test_lammps_paired_diagnostic import configuration
    from src.ambit.lammps_paired_diagnostic import build_documents
    cfg=configuration()
    cfg.update(agent_interface=interface,development_provider_recovery=True,controller_seconds=18600)
    contract=json.loads(build_documents(cfg)['agentic-tool-contract.json'])
    assert contract['contract_version']=='lammps-workflow-tools:'+version
    commands='execute_command' in {rule['tool'] for rule in contract['tools']}
    assert commands is (interface=='command-capable')
    assert contract['action_limit']==24 and contract['submission_limit']==2


def test_long_recovery_requires_explicit_interface_and_matching_controller_window():
    from tests.ambit.test_lammps_paired_diagnostic import configuration
    from src.ambit.lammps_paired_diagnostic import build_documents
    cfg=configuration();cfg['development_provider_recovery']=True
    with pytest.raises(ValueError,match='configuration'):
        build_documents(cfg)
    cfg['agent_interface']='command-capable'
    with pytest.raises(ValueError,match='configuration'):
        build_documents(cfg)


@pytest.mark.parametrize("succeed", [True, False])
def test_thirty_attempt_evidence_seals_and_replays_without_extra_actions(tmp_path, succeed):
    from src.ambit.lammps_agent_controller_package import (
        run_lammps_agent_controller_package, verify_lammps_agent_controller_package,
    )
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
    from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts
    from tests.ambit.test_lammps_agent_controller import SYSTEM_PROMPT, TASK_PROMPT
    from tests.ambit.test_lammps_blablador_transport import configuration
    payload = encode_workflow_tool_contract(lammps_workflow_tool_contract(version="0.11"))
    facts = replace(runtime_facts(), tool_contract_sha256=hashlib.sha256(payload).hexdigest())
    clock = Clock()
    last = BlabladorHttpResponse(200, provider_body()) if succeed else TimeoutError()
    post = Outcomes([TimeoutError() for _ in range(29)] + [last], clock, seconds=180)
    transport = LammpsBlabladorTransport(api_key="test-only", timeout_seconds=180,
        transient_attempt_limit=30, transient_backoff_seconds=development_provider_backoffs(),
        post=post, clock=clock, sleeper=clock.sleep)
    backend = Backend()
    package = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=facts, backend=backend, monotonic=clock),
        model=CanonicalLammpsAgentModel(transport), model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT, task_prompt=TASK_PROMPT, maximum_turns=1,
        destination=tmp_path / "thirty-attempts")
    assert verify_lammps_agent_controller_package(package.destination) == package
    assert len(post.calls) == 30
    assert package.controller.submission_count == 0
    assert backend.launches == []
    assert package.controller.total_calls == int(succeed)
    if succeed:
        wrapper = json.loads(package.controller.turns[0].response_payload)
        assert len(wrapper["provider_failures"]) == 29
    else:
        assert len(package.controller.model_failure.provider_attempts) == 30
