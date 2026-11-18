"""Explicit interfaces share a loop, not command/script execution permissions."""
import hashlib
import json
import pytest
from dataclasses import replace

from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.lammps_workflow_protocol import lammps_workflow_tool_contract
from src.ambit.schemas.workflow_command_request import WorkflowCommandRequest
from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest, WorkflowScriptReference
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName, WorkflowToolResultOutcome
from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_tool_contract
from tests.ambit.test_lammps_command_context import ContextBackend
from tests.ambit.test_lammps_workflow_harness import call, runtime_facts


def structured_harness(backend):
    payload = encode_workflow_tool_contract(lammps_workflow_tool_contract(version="0.10"))
    facts = replace(runtime_facts(), tool_contract_sha256=hashlib.sha256(payload).hexdigest())
    return LammpsWorkflowHarness(facts=facts, backend=backend)


def test_unknown_interface_is_refused_before_documents_or_execution():
    from tests.ambit.test_lammps_paired_diagnostic import configuration
    from src.ambit.lammps_paired_diagnostic import build_documents
    cfg = configuration()
    cfg["agent_interface"] = "guess-from-the-model-actions"
    with pytest.raises(ValueError, match="configuration"):
        build_documents(cfg)


def test_structured_condition_refuses_commands_even_with_a_worker_environment():
    backend = ContextBackend()
    harness = structured_harness(backend)
    request = replace(call(harness, WorkflowToolName.EXECUTE_COMMAND),
        command=WorkflowCommandRequest(("/bin/true",), "/work", b"", 1))
    response = harness.execute(request)
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.DENIED
    assert backend.calls == []
    context = json.loads(harness.execution_context)
    assert context["interface_condition"]["name"] == "structured-tools"
    assert context["interface_condition"]["commands_available"] is False
    assert context["command_environment"]["workspace_in_command"] == "/work"


def test_structured_condition_cannot_bypass_commands_with_a_script_reference():
    backend = ContextBackend()
    harness = structured_harness(backend)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    selected = replace(call(harness, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
        launch=WorkflowLaunchRequest(1, 2, script=WorkflowScriptReference("/work/run.sh", "a" * 64)))
    response = harness.execute(selected)
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.FAILED
    assert response.exchange.result.reason == "authored-script-unavailable-in-interface"
    assert backend.launches == []
    assert harness.state.submission_count == 0
    fixed = harness.execute(replace(selected, sequence=harness.state.total_calls + 1,
                                   launch=WorkflowLaunchRequest(1, 2)))
    assert fixed.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert len(backend.launches) == 1


def test_command_condition_requires_environment_before_a_live_cli_run(tmp_path):
    from tests.ambit.test_lammps_agent_controller_cli import arguments
    from src.ambit.lammps_agent_controller_cli import main
    argv = arguments(tmp_path) + ["--interface", "command-capable"]
    assert main(argv) == 65
    assert not (tmp_path / "controller-package").exists()
    assert not (tmp_path / "workspace").exists()


def test_structured_provider_request_does_not_offer_commands_or_script_authoring():
    from tests.ambit.test_lammps_agent_model_adapter import request
    from tests.ambit.test_lammps_blablador_transport import Post, provider_body, configuration
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
    from src.ambit.lammps_blablador_transport import BlabladorHttpResponse, LammpsBlabladorTransport
    harness = structured_harness(ContextBackend())
    post = Post(BlabladorHttpResponse(status=200, body=provider_body()))
    model = CanonicalLammpsAgentModel(LammpsBlabladorTransport(api_key="test-key", post=post))
    model.decide(replace(request(), runtime_facts=harness.facts,
                         execution_context=harness.execution_context, model_configuration=configuration()))
    messages = json.loads(post.calls[0][2])["messages"]
    assert "authored-script submission are unavailable" in messages[0]["content"]
    assert "You may author/edit" not in messages[0]["content"]
    assert "To submit an authored" not in messages[0]["content"]
    assert '"name":"structured-tools"' in messages[1]["content"]


def test_structured_package_replays_rejected_script_without_claiming_a_native_launch(tmp_path):
    from src.ambit.lammps_agent_controller import LammpsAgentAction
    from src.ambit.lammps_agent_controller_package import (
        run_lammps_agent_controller_package, verify_lammps_agent_controller_package,
    )
    from tests.ambit.test_lammps_agent_controller import (
        ScriptedModel, action, configuration, SYSTEM_PROMPT, TASK_PROMPT,
    )
    backend = ContextBackend()
    harness = structured_harness(backend)
    package = run_lammps_agent_controller_package(
        harness=harness, model=ScriptedModel([
            action(WorkflowToolName.PREPARE_RUN),
            LammpsAgentAction(WorkflowToolName.SUBMIT_ATTEMPT, operation_id="lammps-attempt",
                launch=WorkflowLaunchRequest(1, 2, script=WorkflowScriptReference("/work/run.sh", "a" * 64))),
        ]), model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT, maximum_turns=2, destination=tmp_path / "structured-package")
    assert verify_lammps_agent_controller_package(package.destination) == package
    assert package.controller.submission_count == 0
    assert backend.launches == []
    assert json.loads((package.destination / "execution-context.json").read_bytes())["interface_condition"]["name"] == "structured-tools"


def test_false_interface_name_cannot_be_put_into_the_model_context():
    from tests.ambit.test_lammps_agent_model_adapter import request
    from src.ambit.lammps_agent_controller import LammpsAgentControllerError
    harness = structured_harness(ContextBackend())
    document = json.loads(harness.execution_context)
    document["interface_condition"]["name"] = "command-capable"
    payload = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(LammpsAgentControllerError, match="execution context"):
        replace(request(), runtime_facts=harness.facts, execution_context=payload)


def test_restart_rejects_a_structured_history_that_claims_script_execution():
    from src.ambit.lammps_workflow_harness import LammpsWorkflowHarnessError
    original = structured_harness(ContextBackend())
    original.execute(call(original, WorkflowToolName.PREPARE_RUN))
    response = original.execute(replace(
        call(original, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
        launch=WorkflowLaunchRequest(1, 2, script=WorkflowScriptReference("/work/run.sh", "a" * 64))))
    false_result = replace(response.exchange.result, outcome=WorkflowToolResultOutcome.SUCCEEDED,
                           reason="attempt-created", transition_triggers=("attempt-submitted",),
                           attempt_id="attempt-1")
    history = (original.exchanges[0], replace(response.exchange, result=false_result))
    backend = ContextBackend()
    restarted = structured_harness(backend)
    with pytest.raises(LammpsWorkflowHarnessError, match="cannot be restored"):
        restarted.restore(history)
    assert backend.calls == []


@pytest.mark.parametrize("interface,version", [("command-capable", "0.9"), ("structured-tools", "0.10")])
def test_explicit_pair_records_interface_and_pins_agent_contract_separately(tmp_path, interface, version):
    from tests.ambit.test_lammps_paired_diagnostic import configuration
    from src.ambit.lammps_paired_diagnostic import build_documents
    cfg = configuration()
    cfg["agent_interface"] = interface
    documents = build_documents(cfg)
    contract = documents["agentic-tool-contract.json"]
    assert json.loads(contract)["contract_version"] == "lammps-workflow-tools:" + version
    assert ("execute_command" in {r["tool"] for r in json.loads(contract)["tools"]}) is (interface == "command-capable")
    launch = json.loads(documents["agentic-launch.json"])
    argv = launch["argv"]
    assert argv[argv.index("--interface") + 1] == interface
    assert argv[argv.index("--tool-contract-sha256") + 1] == hashlib.sha256(contract).hexdigest()
    deterministic = json.loads(documents["deterministic-launch.json"])
    assert "--interface" not in deterministic["argv"]
    from src.ambit.lammps_paired_diagnostic import _write_execution_documents
    _write_execution_documents(tmp_path, documents)
    assert (tmp_path / "agentic-tool-contract.json").read_bytes() == contract
    assert (tmp_path / "agentic-tool-contract.json").stat().st_mode & 0o777 == 0o444
    with pytest.raises(FileExistsError):
        _write_execution_documents(tmp_path, documents)
