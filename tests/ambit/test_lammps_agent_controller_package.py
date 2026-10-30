from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentControllerDisposition,
)
from src.ambit.lammps_agent_controller_package import (
    LammpsAgentControllerPackageError,
    run_lammps_agent_controller_package,
    verify_lammps_agent_controller_package,
)
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
from tests.ambit.test_lammps_agent_controller import (
    SYSTEM_PROMPT,
    TASK_PROMPT,
    ScriptedModel,
    action,
    configuration,
)
from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts


def nominal_actions() -> list[LammpsAgentAction]:
    return [
        action(WorkflowToolName.GET_RUN_CONTEXT),
        action(WorkflowToolName.PREPARE_RUN),
        action(
            WorkflowToolName.SUBMIT_ATTEMPT,
            operation="lammps-attempt",
        ),
        action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-1"),
        action(WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-1"),
        action(
            WorkflowToolName.VALIDATE_RUN,
            operation="lammps-validator",
        ),
        action(WorkflowToolName.COMPLETE_RUN),
    ]


def run_package(tmp_path: Path):
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    return run_lammps_agent_controller_package(
        harness=harness,
        model=ScriptedModel(nominal_actions()),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=tmp_path / "agent-evidence",
    )


def test_seals_and_independently_replays_complete_agent_evidence(
    tmp_path: Path,
) -> None:
    result = run_package(tmp_path)

    assert result.controller.disposition is (
        LammpsAgentControllerDisposition.SUCCEEDED
    )
    assert result.controller.total_calls == 7
    assert verify_lammps_agent_controller_package(result.destination) == result
    assert {item.name for item in result.destination.iterdir()} == {
        "SHA256SUMS",
        "agent-transcript.jsonl",
        "controller-result.json",
        "model-configuration.json",
        "runtime-facts.json",
        "sampling-parameters.json",
        "state-machine.json",
        "system-prompt.txt",
        "task-prompt.txt",
        "tool-contract.json",
        "workflow-tool-journal.jsonl",
    }


@pytest.mark.parametrize(
    "relative",
    (
        "agent-transcript.jsonl",
        "controller-result.json",
        "model-configuration.json",
        "runtime-facts.json",
        "sampling-parameters.json",
        "system-prompt.txt",
        "workflow-tool-journal.jsonl",
    ),
)
def test_replay_rejects_every_material_identity_tampering(
    tmp_path: Path,
    relative: str,
) -> None:
    result = run_package(tmp_path)
    target = result.destination / relative
    target.chmod(0o600)
    target.write_bytes(target.read_bytes() + b"changed\n")

    with pytest.raises(LammpsAgentControllerPackageError, match="manifest"):
        verify_lammps_agent_controller_package(result.destination)


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    for suffix in ("", ".partial"):
        destination = tmp_path / f"agent-evidence{suffix}"
        destination.mkdir()
        harness = LammpsWorkflowHarness(
            facts=runtime_facts(), backend=Backend()
        )
        with pytest.raises(FileExistsError):
            run_lammps_agent_controller_package(
                harness=harness,
                model=ScriptedModel(nominal_actions()),
                model_configuration=configuration(),
                system_prompt=SYSTEM_PROMPT,
                task_prompt=TASK_PROMPT,
                destination=tmp_path / "agent-evidence",
            )
        destination.rmdir()
