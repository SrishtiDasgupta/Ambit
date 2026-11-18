from __future__ import annotations

import hashlib
import json
import signal
from dataclasses import replace
from pathlib import Path

import pytest

import src.ambit.lammps_agent_controller_package as package_module

from src.ambit.lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentControllerDisposition,
    LammpsAgentDecisionError,
    LammpsAgentProviderAttempt,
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


def legacy_facts():
    from src.ambit.lammps_workflow_protocol import lammps_workflow_tool_contract
    from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_tool_contract
    return replace(runtime_facts(), tool_contract_sha256=hashlib.sha256(
        encode_workflow_tool_contract(lammps_workflow_tool_contract(version="0.8"))).hexdigest())


def run_package(tmp_path: Path, *, legacy: bool = False):
    harness = LammpsWorkflowHarness(facts=legacy_facts() if legacy else runtime_facts(), backend=Backend())
    return run_lammps_agent_controller_package(
        harness=harness,
        model=ScriptedModel(nominal_actions()),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=tmp_path / "agent-evidence",
    )


def test_budget_expiry_replays_with_retained_model_usage_and_no_submission(tmp_path: Path) -> None:
    from tests.ambit.test_workflow_observation_request import Clock

    clock = Clock()
    backend = Backend()
    harness = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=backend, monotonic=clock.monotonic,
    )

    class SlowModel(ScriptedModel):
        def decide(self, request):
            if request.turn == 2:
                clock.now = 600
            return super().decide(request)

    result = run_lammps_agent_controller_package(
        harness=harness,
        model=SlowModel([
            action(WorkflowToolName.PREPARE_RUN),
            action(WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt"),
        ]),
        model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT, destination=tmp_path / "expired",
    )
    assert result.controller.reason == "workflow-time-limit-reached"
    assert result.controller.disposition is LammpsAgentControllerDisposition.INCOMPLETE
    assert result.controller.input_tokens == 203
    assert backend.launches == []
    assert verify_lammps_agent_controller_package(result.destination) == result


def remove_v04_checkpoints(root: Path) -> None:
    checkpoint_root = root / "checkpoints"
    for path in checkpoint_root.iterdir():
        path.unlink()
    checkpoint_root.rmdir()


def test_resealed_budget_expiry_claim_requires_recorded_expiry(tmp_path: Path) -> None:
    from tests.ambit.test_workflow_observation_request import Clock

    clock = Clock()
    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend(),
                                     monotonic=clock.monotonic),
        model=ScriptedModel([action(WorkflowToolName.PREPARE_RUN)]),
        model_configuration=configuration(), system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT, destination=tmp_path / "not-expired", maximum_turns=1,
    )
    root = result.destination
    path = root / "controller-result.json"
    value = json.loads(path.read_bytes())
    value["reason"] = "workflow-time-limit-reached"
    path.chmod(0o600)
    path.write_bytes((json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode())
    manifest = root / "SHA256SUMS"
    manifest.chmod(0o600)
    manifest.write_bytes(b"".join(
        f"{hashlib.sha256(item.read_bytes()).hexdigest()}  {item.relative_to(root).as_posix()}\n".encode()
        for item in sorted(root.rglob("*")) if item.is_file() and item != manifest
    ))
    with pytest.raises(LammpsAgentControllerPackageError, match="budget expiry"):
        verify_lammps_agent_controller_package(root)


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
        "execution-context.json",
        "agent-transcript.jsonl",
        "controller-result.json",
        "checkpoints",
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
        "checkpoints/decision-000001.json",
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
        if suffix:
            (destination / "unexpected").write_text("unsafe\n", encoding="utf-8")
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
        if suffix:
            (destination / "unexpected").unlink()
        destination.rmdir()


def test_restart_accepts_only_an_empty_private_partial_boundary(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "agent-evidence"
    partial = tmp_path / "agent-evidence.partial"
    partial.mkdir(mode=0o700)
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())

    result = run_lammps_agent_controller_package(
        harness=harness,
        model=ScriptedModel(nominal_actions()),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=destination,
    )

    assert result.destination == destination


def test_restart_retains_completed_model_turns_and_observations(
    tmp_path: Path,
) -> None:
    class InterruptingModel:
        def __init__(self) -> None:
            self.calls = 0

        def decide(self, request):
            self.calls += 1
            if self.calls == 2:
                raise KeyboardInterrupt("simulated interruption")
            return ScriptedModel([nominal_actions()[0]]).decide(request)

    destination = tmp_path / "agent-evidence"
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(
            harness=LammpsWorkflowHarness(
                facts=runtime_facts(), backend=Backend()
            ),
            model=InterruptingModel(),
            model_configuration=configuration(),
            system_prompt=SYSTEM_PROMPT,
            task_prompt=TASK_PROMPT,
            destination=destination,
        )

    resumed_model = ScriptedModel(nominal_actions()[1:])
    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend()),
        model=resumed_model,
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=destination,
    )

    assert result.controller.disposition is (
        LammpsAgentControllerDisposition.SUCCEEDED
    )
    assert result.controller.turns[0].response_payload == b"turn-1\n"
    assert resumed_model.requests[0].turn == 2
    assert len(resumed_model.requests[0].observations) == 1


def test_restart_reuses_checkpointed_decision_without_calling_model_again(
    tmp_path: Path,
) -> None:
    class InterruptingBackend(Backend):
        def prepare_run(self, facts):
            raise KeyboardInterrupt("simulated interruption")

    destination = tmp_path / "agent-evidence"
    with pytest.raises(KeyboardInterrupt):
        run_lammps_agent_controller_package(
            harness=LammpsWorkflowHarness(
                facts=runtime_facts(), backend=InterruptingBackend()
            ),
            model=ScriptedModel(nominal_actions()),
            model_configuration=configuration(),
            system_prompt=SYSTEM_PROMPT,
            task_prompt=TASK_PROMPT,
            destination=destination,
        )

    resumed_model = ScriptedModel(nominal_actions()[2:])
    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend()),
        model=resumed_model,
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=destination,
    )

    assert result.controller.disposition is (
        LammpsAgentControllerDisposition.SUCCEEDED
    )
    assert resumed_model.requests[0].turn == 3
    assert result.controller.turns[1].call.tool is WorkflowToolName.PREPARE_RUN


def test_qualification_kill_occurs_after_durable_decision_checkpoint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    destination = tmp_path / "agent-evidence"
    observed: list[tuple[int, int]] = []

    def kill(pid: int, sig: int) -> None:
        observed.append((pid, sig))
        raise KeyboardInterrupt("simulated SIGKILL boundary")

    monkeypatch.setattr(package_module.os, "kill", kill)
    with pytest.raises(KeyboardInterrupt, match="SIGKILL"):
        run_lammps_agent_controller_package(
            harness=LammpsWorkflowHarness(
                facts=runtime_facts(), backend=Backend()
            ),
            model=ScriptedModel(nominal_actions()),
            model_configuration=configuration(),
            system_prompt=SYSTEM_PROMPT,
            task_prompt=TASK_PROMPT,
            destination=destination,
            qualification_kill_after_decision_checkpoint_sequence=1,
        )

    partial = destination.with_name(destination.name + ".partial")
    assert observed == [(package_module.os.getpid(), signal.SIGKILL)]
    assert (partial / "checkpoints/decision-000001.json").is_file()
    assert not (partial / "checkpoints/turn-000001.json").exists()

    resumed_model = ScriptedModel(nominal_actions()[1:])
    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend()),
        model=resumed_model,
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=destination,
    )

    assert result.controller.disposition is (
        LammpsAgentControllerDisposition.SUCCEEDED
    )
    assert result.controller.turns[0].decision.response_payload == b"turn-1\n"
    assert resumed_model.requests[0].turn == 2


def test_replays_pre_failure_evidence_v01_package(tmp_path: Path) -> None:
    result = run_package(tmp_path, legacy=True)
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
    remove_v04_checkpoints(root)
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
                input_tokens=70,
                output_tokens=40,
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
    assert replayed.controller.model_failure.input_tokens == 70
    assert replayed.controller.model_failure.output_tokens == 40
    assert replayed.controller.input_tokens == 70
    assert replayed.controller.output_tokens == 40


def test_seals_and_replays_every_exhausted_provider_attempt(
    tmp_path: Path,
) -> None:
    request = b'{"request":"exact"}\n'
    attempts = tuple(
        LammpsAgentProviderAttempt(
            sequence=sequence,
            reason_code="provider-http-error",
            provider_request=request,
            provider_response=f'{{"gateway":{sequence}}}'.encode(),
            http_status=status,
            backoff_seconds=backoff,
        )
        for sequence, status, backoff in (
            (1, 502, 2),
            (2, 503, 5),
            (3, 504, 0),
        )
    )

    class BrokenModel:
        def decide(self, request):
            raise LammpsAgentDecisionError(
                "provider-http-error",
                provider_request=attempts[-1].provider_request,
                provider_response=attempts[-1].provider_response,
                http_status=attempts[-1].http_status,
                provider_attempts=attempts,
            )

    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend()),
        model=BrokenModel(),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=tmp_path / "exhausted-provider-evidence",
    )

    replayed = verify_lammps_agent_controller_package(result.destination)
    failure = replayed.controller.model_failure

    assert failure is not None
    assert failure.provider_attempts == attempts
    assert json.loads(
        (result.destination / "controller-result.json").read_bytes()
    )["schema_version"] == "ambit.lammps-agent-controller-result/v0.5"


def test_replays_pre_token_accounting_failure_v02_package(tmp_path: Path) -> None:
    class BrokenModel:
        def decide(self, request):
            raise LammpsAgentDecisionError(
                "provider-action-content-invalid",
                provider_request=b'{"request":4}\n',
                provider_response=b'{"response":4}\n',
                http_status=200,
                input_tokens=70,
                output_tokens=40,
            )

    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=legacy_facts(), backend=Backend()),
        model=BrokenModel(),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=tmp_path / "v02-failed-agent-evidence",
    )
    root = result.destination
    remove_v04_checkpoints(root)
    controller_path = root / "controller-result.json"
    failure_path = root / "model-failure.json"
    manifest_path = root / "SHA256SUMS"
    for path in (controller_path, failure_path, manifest_path):
        path.chmod(0o600)
    controller = json.loads(controller_path.read_bytes())
    controller["schema_version"] = "ambit.lammps-agent-controller-result/v0.2"
    controller["input_tokens"] = 0
    controller["output_tokens"] = 0
    controller_path.write_bytes(
        (json.dumps(controller, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    failure = json.loads(failure_path.read_bytes())
    failure["schema_version"] = "ambit.lammps-agent-model-failure/v0.1"
    failure["failure"].pop("input_tokens")
    failure["failure"].pop("output_tokens")
    failure["failure"].pop("provider_attempts")
    failure_path.write_bytes(
        (json.dumps(failure, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    controller["model_failure_sha256"] = hashlib.sha256(
        failure_path.read_bytes()
    ).hexdigest()
    controller_path.write_bytes(
        (json.dumps(controller, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    manifest_path.write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
            for path in sorted(root.iterdir())
            if path.name != "SHA256SUMS"
        ),
        encoding="ascii",
    )

    replayed = verify_lammps_agent_controller_package(root)

    assert replayed.controller.input_tokens == 0
    assert replayed.controller.output_tokens == 0
    assert replayed.controller.model_failure is not None
    assert replayed.controller.model_failure.input_tokens == 0
    assert replayed.controller.model_failure.output_tokens == 0
