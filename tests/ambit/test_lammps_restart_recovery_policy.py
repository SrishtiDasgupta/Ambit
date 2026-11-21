"""The exploration uses a frozen fallback and the existing diagnostics."""
import json
from dataclasses import replace

import pytest

from src.ambit import lammps_paired_diagnostic as pair
from src.ambit.lammps_deterministic_controller import (
    run_lammps_deterministic_controller,
    verify_lammps_deterministic_controller_package,
)
from src.ambit.lammps_workflow_harness import LammpsBackendOutcome, LammpsWorkflowHarness
from src.ambit.lammps_workflow_protocol import lammps_workflow_tool_contract
from src.ambit.schemas.workflow_launch_request import WorkflowApplication, WorkflowFileReference, WorkflowLaunchRequest, WorkflowScriptReference
from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_tool_contract
from tests.ambit.test_lammps_workflow_scheduler_linux import digest
from tests.ambit.test_lammps_deterministic_controller import Backend
from tests.ambit.test_lammps_time_bounded_count_policy import time_bounded_facts
from tests.ambit.test_lammps_time_bounded_launch import configuration


@pytest.mark.parametrize("fallback_result", ("attempt-completed", "attempt-failed"))
@pytest.mark.parametrize("prepared", [False, True])
def test_checkpoint_policy_reads_application_log_and_uses_at_most_one_fallback(tmp_path, fallback_result, prepared):
    class ScriptBackend(Backend):
        def inspect_path(self, facts, *, inspection):
            self.calls.append(("inspect", inspection.path))
            return LammpsBackendOutcome.succeeded("path-inspected", payload=b'{}\n')

    backend = ScriptBackend(["attempt-failed", fallback_result])
    facts = time_bounded_facts()
    if prepared:
        facts = replace(facts, tool_contract_sha256=digest(
            encode_workflow_tool_contract(lammps_workflow_tool_contract(version="0.15"))))

        def launch(filename, pin):
            return WorkflowLaunchRequest(4, 8, application=WorkflowApplication(
                "/opt/ambit/lammps/bin/lmp", ("-in", "/job/" + filename),
                (WorkflowFileReference("/work/" + filename, pin*64),),
            ))

        initial, fallback = launch("continue-2500.in", "a"), launch("continue.in", "b")
    else:
        initial = WorkflowLaunchRequest(4, 8, script=WorkflowScriptReference("/work/continue-2500.sh", "a" * 64))
        fallback = WorkflowLaunchRequest(4, 8, script=WorkflowScriptReference("/work/continue.sh", "b" * 64))
    harness = LammpsWorkflowHarness(sleeper=lambda _: None, facts=facts, backend=backend)
    result = run_lammps_deterministic_controller(
        harness=harness, destination=tmp_path / "result",
        initial_launch=initial, recovery_launch=fallback,
        checkpoint_recovery=True, poll_interval_seconds=0.01,
    )
    assert result.submission_count == 2 and result.retry_count == 1
    assert backend.calls.index(("read", ("task-log", "attempt-1"))) < backend.calls.index(("submit", True))
    assert verify_lammps_deterministic_controller_package(result.destination) == result
    assert result.disposition.value == ("succeeded" if fallback_result == "attempt-completed" else "task-failed")


def test_recovery_profiles_share_inputs_and_the_agent_is_free_to_select_route():
    mounts = {}
    for role in ("deterministic", "agentic"):
        config = dict(configuration(), schema_version=pair.RESTART_RECOVERY_SCHEMA, workflow_roles=[role])
        config["sources"] = dict(config["sources"], **{
            name: {"path": f"/opt/ambit/fixtures/{name}", "sha256": "c" * 64}
            for name in (*pair.CHECKPOINT_MOUNTS, *pair.CHECKPOINT_SCRIPTS, *pair.RECOVERY_MOUNTS, "recent-script")
        })
        docs = pair.build_documents(config)
        argv = json.loads(docs[f"{role}-launch.json"])["argv"]
        command = json.loads(docs[f"{role}-command-environment.json"])
        mounts[role] = command["read_only_files"]
        if role == "deterministic":
            assert argv[argv.index("--initial-script")+1] == "/work/continue-2500.sh"
            assert argv[argv.index("--recovery-script")+1] == "/work/continue.sh"
            assert "--checkpoint-recovery" in argv
        else:
            assert "--initial-script" not in argv
            assert "--checkpoint-recovery" not in argv
    assert mounts["deterministic"] == mounts["agentic"]
    assert any(m["destination"] == "/inputs/step-2500.restart" for m in mounts["agentic"])
