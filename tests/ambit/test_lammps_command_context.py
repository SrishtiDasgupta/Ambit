"""Context discovery and historical replay at the command-capable boundary."""

import hashlib
import json
from dataclasses import replace

import pytest

from src.ambit.lammps_agent_controller import run_lammps_agent_controller
from src.ambit.lammps_agent_model_adapter import encode_lammps_agent_model_request
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.lammps_workflow_protocol import lammps_workflow_tool_contract
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName, WorkflowToolResultOutcome
from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_tool_contract
from tests.ambit.test_lammps_agent_controller import (
    ScriptedModel, action, configuration, SYSTEM_PROMPT, TASK_PROMPT,
)
from tests.ambit.test_lammps_workflow_harness import Backend, call, runtime_facts


class ContextBackend(Backend):
    def __init__(self):
        super().__init__()
        self.context = {"workspace_in_command": "/work", "scratch_in_command": "/scratch"}

    def command_context(self):
        return self.context


def test_legacy_protocol_bytes_stay_equal_to_the_retained_prechange_source():
    payload = encode_workflow_tool_contract(lammps_workflow_tool_contract(version="0.8"))
    assert hashlib.sha256(payload).hexdigest() == "db730f03d5a7dd1391078348bf36bfbc8c1ca35958ec92e523201f10ae28f480"


@pytest.mark.parametrize("version", ["0.8", "0.9"])
def test_deterministic_package_replays_its_own_protocol_pin(tmp_path, version):
    from src.ambit.lammps_deterministic_controller import (
        run_lammps_deterministic_controller, verify_lammps_deterministic_controller_package,
    )
    payload = encode_workflow_tool_contract(lammps_workflow_tool_contract(version=version))
    facts = replace(runtime_facts(), tool_contract_sha256=hashlib.sha256(payload).hexdigest())
    destination = tmp_path / "deterministic"
    result = run_lammps_deterministic_controller(
        harness=LammpsWorkflowHarness(facts=facts, backend=Backend()),
        destination=destination, poll_interval_seconds=0)
    assert verify_lammps_deterministic_controller_package(destination) == result
    assert (destination / "tool-contract.json").read_bytes() == payload


def test_first_model_request_and_later_discovery_share_frozen_environment():
    backend = ContextBackend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    backend.context["workspace_in_command"] = "/changed-after-start"
    model = ScriptedModel([
        action(WorkflowToolName.PREPARE_RUN),
        action(WorkflowToolName.GET_RUN_CONTEXT),
    ])
    result = run_lammps_agent_controller(
        harness=harness, model=model, model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT, task_prompt=TASK_PROMPT, maximum_turns=2,
    )
    initial = json.loads(encode_lammps_agent_model_request(model.requests[0]))
    assert initial["schema_version"] == "ambit.lammps-agent-model-request/v0.7"
    assert initial["execution_context"]["command_environment"]["workspace_in_command"] == "/work"
    assert initial["observations"] == []
    later = result.turns[1]
    assert later.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert json.loads(later.payload) == initial["execution_context"]
    assert backend.calls == [("prepare", runtime_facts().run_id)]


def test_repeated_context_reads_do_not_consume_the_old_two_read_limit():
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=ContextBackend())
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    for _ in range(3):
        result = harness.execute(call(harness, WorkflowToolName.GET_RUN_CONTEXT))
        assert result.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED


def test_provider_receives_facts_from_first_request_without_an_extra_tool_call():
    from tests.ambit.test_lammps_blablador_transport import (
        Post, provider_body, configuration as provider_configuration,
    )
    from tests.ambit.test_lammps_agent_model_adapter import request
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
    from src.ambit.lammps_blablador_transport import BlabladorHttpResponse, LammpsBlabladorTransport

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=ContextBackend())
    post = Post(BlabladorHttpResponse(status=200, body=provider_body()))
    model = CanonicalLammpsAgentModel(LammpsBlabladorTransport(api_key="test-key", post=post))
    model.decide(replace(request(), model_configuration=provider_configuration(),
                         execution_context=harness.execution_context))
    outbound = json.loads(post.calls[0][2])
    user_content = outbound["messages"][1]["content"]
    assert '"workspace_in_command":"/work"' in user_content
    assert "changed-after-start" not in user_content
    assert harness.exchanges == ()


def test_foreign_run_context_cannot_be_substituted_into_a_request():
    from tests.ambit.test_lammps_agent_model_adapter import request
    from src.ambit.lammps_agent_controller import LammpsAgentControllerError

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=ContextBackend())
    document = json.loads(harness.execution_context)
    document["runtime_facts"]["run_id"] = "another-trial"
    payload = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(LammpsAgentControllerError, match="execution context"):
        replace(request(), execution_context=payload)


def test_changed_environment_refuses_partial_restart_before_another_model_decision(tmp_path):
    from src.ambit.lammps_agent_controller_package import (
        LammpsAgentControllerPackageError, run_lammps_agent_controller_package,
    )

    class InterruptedModel:
        def decide(self, request):
            raise KeyboardInterrupt("stop before an action")

    backend = ContextBackend()
    arguments = dict(model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
                     task_prompt=TASK_PROMPT, destination=tmp_path / "restart")
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(
            harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=backend),
            model=InterruptedModel(), **arguments)
    backend.context["workspace_in_command"] = "/different-environment"
    model = ScriptedModel([action(WorkflowToolName.PREPARE_RUN)])
    with pytest.raises(LammpsAgentControllerPackageError, match="partial package identity"):
        run_lammps_agent_controller_package(
            harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=backend),
            model=model, **arguments)
    assert model.requests == []
    assert backend.calls == []


def test_agent_authors_failing_script_and_explicit_repair_with_real_files_and_processes(tmp_path):
    """Portable controller plumbing; the local adapter is not Slurm or isolation."""
    import subprocess

    from src.ambit.lammps_agent_controller import LammpsAgentAction, LammpsAgentControllerDisposition
    from src.ambit.lammps_agent_controller_package import (
        run_lammps_agent_controller_package, verify_lammps_agent_controller_package,
    )
    from src.ambit.lammps_workflow_harness import LammpsBackendOutcome
    from src.ambit.schemas.workflow_command_request import WorkflowCommandRequest
    from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest, WorkflowScriptReference
    from src.ambit.workflow_script_submission import snapshot_script

    work = tmp_path / "authoring"
    work.mkdir(mode=0o700)

    class LocalProcessAdapter(ContextBackend):
        def __init__(self):
            super().__init__()
            self.scripts = []
            self.returncodes = []

        def execute_command(self, facts, *, command):
            assert command.cwd == "/work"
            completed = subprocess.run(command.argv, input=command.stdin, cwd=work,
                                       capture_output=True, timeout=command.timeout_seconds, check=False)
            assert completed.returncode == 0
            return LammpsBackendOutcome.succeeded("command-exited", payload=completed.stdout)

        def submit_attempt(self, facts, *, recovery, launch):
            assert launch.script is not None  # No fixed-recipe fallback in this test.
            self.scripts.append(snapshot_script(work, launch.script))
            return super().submit_attempt(facts, recovery=recovery, launch=launch)

        def observe_attempt(self, facts, *, attempt_id):
            selected = self.scripts[int(attempt_id.rsplit("-", 1)[1]) - 1]
            completed = subprocess.run(("/bin/sh", "-s"), input=selected, cwd=work,
                                       capture_output=True, timeout=5, check=False)
            self.returncodes.append(completed.returncode)
            return LammpsBackendOutcome.succeeded(
                "attempt-observed", transitions=("attempt-failed" if completed.returncode else "attempt-completed",))

    failed, repaired = b"exit 7\n", b"exit 0\n"

    def write_script(payload):
        return LammpsAgentAction(WorkflowToolName.EXECUTE_COMMAND,
            command=WorkflowCommandRequest(("/bin/sh", "-c", "umask 077; cat > run.sh"), "/work", payload, 5))

    def submit_script(payload):
        return LammpsAgentAction(WorkflowToolName.SUBMIT_ATTEMPT, operation_id="lammps-attempt",
            launch=WorkflowLaunchRequest(1, 2, script=WorkflowScriptReference(
                path="/work/run.sh", sha256=hashlib.sha256(payload).hexdigest())))

    backend = LocalProcessAdapter()
    model = ScriptedModel([
        action(WorkflowToolName.PREPARE_RUN), write_script(failed), submit_script(failed),
        action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-1"),
        write_script(repaired), submit_script(repaired),
        action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-2"),
        action(WorkflowToolName.VALIDATE_RUN, operation="lammps-validator"),
        action(WorkflowToolName.COMPLETE_RUN),
    ])
    package = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=backend), model=model,
        model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT, destination=tmp_path / "authored-package")
    assert backend.returncodes == [7, 0]
    assert backend.scripts == [failed, repaired]
    assert package.controller.submission_count == 2
    assert package.controller.retry_count == 1
    assert package.controller.disposition is LammpsAgentControllerDisposition.SUCCEEDED
    assert verify_lammps_agent_controller_package(package.destination) == package
    assert json.loads(model.requests[0].execution_context)["command_environment"] == backend.context


@pytest.mark.parametrize("legacy", [False, True])
def test_agent_package_replays_the_selected_protocol_without_upgrading_history(tmp_path, legacy):
    from src.ambit.lammps_agent_controller_package import (
        run_lammps_agent_controller_package, verify_lammps_agent_controller_package,
    )
    contract = lammps_workflow_tool_contract(version="0.8" if legacy else "0.9")
    facts = replace(runtime_facts(), tool_contract_sha256=hashlib.sha256(
        encode_workflow_tool_contract(contract)).hexdigest())
    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=facts, backend=ContextBackend()),
        model=ScriptedModel([action(WorkflowToolName.PREPARE_RUN)]),
        model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT, maximum_turns=1, destination=tmp_path / "package",
    )
    assert verify_lammps_agent_controller_package(result.destination) == result
    assert (result.destination / "execution-context.json").exists() is (not legacy)
    assert json.loads((result.destination / "tool-contract.json").read_bytes())["contract_version"] == contract.contract_version
    if legacy:
        harness = LammpsWorkflowHarness(facts=facts, backend=ContextBackend())
        harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
        denied = harness.execute(call(harness, WorkflowToolName.GET_RUN_CONTEXT))
        assert denied.exchange.result.reason == "tool-not-admitted-in-stage"
