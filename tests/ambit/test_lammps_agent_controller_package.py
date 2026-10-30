from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentControllerDisposition,
    LammpsAgentDecisionError,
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
        "model-failure.json",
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
        "model-failure.json",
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


def test_replays_pre_failure_evidence_v01_package(tmp_path: Path) -> None:
    result = run_package(tmp_path)
    root = result.destination
    controller_path = root / "controller-result.json"
    manifest_path = root / "SHA256SUMS"
    controller_path.chmod(0o600)
    manifest_path.chmod(0o600)
    document = json.loads(controller_path.read_bytes())
    document.pop("model_failure_sha256")
    document["schema_version"] = "ambit.lammps-agent-controller-result/v0.1"
    controller_path.write_bytes(
        (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    (root / "model-failure.json").unlink()
    lines = []
    for path in sorted(root.iterdir()):
        if path.name != "SHA256SUMS":
            lines.append(
                f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
            )
    manifest_path.write_text("".join(lines), encoding="ascii")

    replayed = verify_lammps_agent_controller_package(root)

    assert replayed.controller.model_failure is None
    assert replayed.controller.disposition is (
        LammpsAgentControllerDisposition.SUCCEEDED
    )


def test_seals_and_replays_exact_failed_model_boundary(tmp_path: Path) -> None:
    class BrokenModel:
        def decide(self, request):
            raise LammpsAgentDecisionError(
                "provider-action-content-invalid",
                provider_request=b'{"request":4}\n',
                provider_response=b'{"response":4}\n',
                http_status=200,
            )

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    result = run_lammps_agent_controller_package(
        harness=harness,
        model=BrokenModel(),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=tmp_path / "failed-agent-evidence",
    )

    replayed = verify_lammps_agent_controller_package(result.destination)

    assert replayed == result
    assert replayed.controller.model_failure is not None
    assert replayed.controller.model_failure.provider_request == b'{"request":4}\n'
    assert replayed.controller.model_failure.provider_response == b'{"response":4}\n'
