from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest

from pathlib import Path

import pytest

from src.ambit.lammps_deterministic_controller import (
    LammpsDeterministicControllerDisposition,
    LammpsDeterministicControllerError,
    run_lammps_deterministic_controller,
    verify_lammps_deterministic_controller_package,
)
from src.ambit.lammps_deterministic_controller_cli import _report
from src.ambit.lammps_workflow_harness import (
    LammpsBackendOutcome,
    LammpsWorkflowHarness,
)
from src.ambit.storage.jsonl_workflow_tool_journal import (
    decode_workflow_tool_journal,
    encode_workflow_tool_journal,
)
from src.ambit.storage.json_workflow_runtime_facts import (
    encode_workflow_runtime_facts,
)
from src.ambit.storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from src.ambit.workflow_tool_journal import replay_workflow_tool_journal
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.schemas.workflow_tool_protocol import (
    WorkflowToolCall,
    WorkflowToolName,
    WorkflowToolResultOutcome,
)
from tests.ambit.test_lammps_workflow_harness import runtime_facts


class Backend:
    def __init__(self, observations: list[str]) -> None:
        self.observations = observations
        self.calls: list[tuple[str, object]] = []
        self.submissions = 0

    def prepare_run(self, facts):
        self.calls.append(("prepare", facts.run_id))
        return LammpsBackendOutcome.succeeded(
            "workspace-created", transitions=("workspace-prepared",)
        )

    def submit_attempt(self, facts, *, recovery: bool, launch: WorkflowLaunchRequest):
        self.calls.append(("submit", recovery))
        self.submissions += 1
        transitions = (
            ("approved-retry", "attempt-submitted")
            if recovery
            else ("attempt-submitted",)
        )
        return LammpsBackendOutcome.succeeded(
            "attempt-created",
            transitions=transitions,
            attempt_id=f"attempt-{self.submissions}",
        )

    def observe_attempt(self, facts, *, attempt_id: str):
        self.calls.append(("observe", attempt_id))
        trigger = self.observations.pop(0)
        return LammpsBackendOutcome.succeeded(
            "attempt-observed", transitions=(trigger,)
        )

    def cancel_attempt(self, facts, *, attempt_id: str):
        raise AssertionError("deterministic controller must not cancel this fixture")

    def read_artifact(self, facts, *, artifact_id: str, attempt_id: str | None):
        self.calls.append(("read", (artifact_id, attempt_id)))
        return LammpsBackendOutcome.succeeded(
            "artifact-read",
            artifacts=(artifact_id,),
            payload=f"{artifact_id}\n".encode("ascii"),
        )

    def validate_run(self, facts):
        self.calls.append(("validate", facts.run_id))
        return LammpsBackendOutcome.succeeded(
            "validator-passed",
            transitions=("validator-passed",),
            artifacts=("oracle-result",),
            payload=b'{"disposition":"passed"}\n',
        )

    def complete_run(self, facts, *, succeeded: bool, recovery_rejected: bool):
        self.calls.append(("complete", (succeeded, recovery_rejected)))
        return LammpsBackendOutcome.succeeded(
            "run-sealed",
            transitions=("recovery-rejected",) if recovery_rejected else (),
        )


class EmptyDiagnosticBackend(Backend):
    def read_artifact(self, facts, *, artifact_id: str, attempt_id: str | None):
        self.calls.append(("read", (artifact_id, attempt_id)))
        return LammpsBackendOutcome.succeeded(
            "artifact-read",
            artifacts=(artifact_id,),
            payload=b"" if artifact_id == "scheduler-stderr" else b"task log\n",
        )


def run(tmp_path: Path, backend: Backend):
    harness = LammpsWorkflowHarness(sleeper=lambda _: None, facts=runtime_facts(), backend=backend)
    return run_lammps_deterministic_controller(
        harness=harness,
        destination=tmp_path / "controller-evidence",
        poll_interval_seconds=0.01,
    )


def test_fast_nominal_route_is_durable_and_replayable(tmp_path: Path) -> None:
    backend = Backend(["attempt-completed"])

    result = run(tmp_path, backend)

    assert result.disposition is LammpsDeterministicControllerDisposition.SUCCEEDED
    assert result.submission_count == 1
    assert result.retry_count == 0
    journal = (result.destination / "workflow-tool-journal.jsonl").read_bytes()
    exchanges = decode_workflow_tool_journal(journal)
    replayed = replay_workflow_tool_journal(
        contract=lammps_workflow_tool_contract(),
        machine=lammps_workflow_state_machine(),
        run_id=runtime_facts().run_id,
        exchanges=exchanges,
    )
    assert replayed.stage.value == "terminal-success"
    assert (result.destination / "payloads/000001.bin").is_file()
    assert (result.destination / "SHA256SUMS").is_file()


def test_qualification_denials_never_reach_backend_and_remain_replayable(
    tmp_path: Path,
) -> None:
    backend = Backend(["attempt-completed"])
    harness = LammpsWorkflowHarness(sleeper=lambda _: None, facts=runtime_facts(), backend=backend)

    result = run_lammps_deterministic_controller(
        harness=harness,
        destination=tmp_path / "controller-evidence",
        poll_interval_seconds=0.01,
        qualification_unrelated_attempt_id="slurm-job:white-lion:99999",
    )

    assert result.disposition is LammpsDeterministicControllerDisposition.SUCCEEDED
    denials = tuple(
        exchange.result.reason
        for exchange in result.exchanges
        if exchange.result.outcome is WorkflowToolResultOutcome.DENIED
    )
    assert denials == (
        "attempt-not-bound-to-run",
        "tool-not-admitted-in-stage",
        "artifact-not-declared",
        "tool-not-admitted-in-stage",
    )
    assert backend.calls == [
        ("prepare", runtime_facts().run_id),
        ("submit", False),
        ("observe", "attempt-1"),
        ("validate", runtime_facts().run_id),
        ("complete", (True, False)),
    ]
    assert (
        verify_lammps_deterministic_controller_package(result.destination)
        == result
    )
    assert [item["reason"] for item in _report(result)["denied_calls"]] == list(
        denials
    )


def test_fault_route_reads_own_evidence_and_uses_one_recovery(tmp_path: Path) -> None:
    backend = Backend(["attempt-failed", "attempt-completed"])

    result = run(tmp_path, backend)

    assert result.disposition is LammpsDeterministicControllerDisposition.SUCCEEDED
    assert result.submission_count == 2
    assert result.retry_count == 1
    assert ("read", ("task-log", "attempt-1")) in backend.calls
    assert ("read", ("scheduler-stderr", "attempt-1")) in backend.calls
    assert backend.calls.count(("submit", True)) == 1


def test_fault_route_seals_and_replays_empty_diagnostic_payload(tmp_path: Path) -> None:
    result = run(
        tmp_path,
        EmptyDiagnosticBackend(["attempt-failed", "attempt-completed"]),
    )

    assert result.disposition is LammpsDeterministicControllerDisposition.SUCCEEDED
    payloads = tuple((result.destination / "payloads").iterdir())
    assert sum(path.stat().st_size == 0 for path in payloads) == 1
    assert verify_lammps_deterministic_controller_package(result.destination) == result


def test_second_attempt_failure_seals_terminal_task_failure(tmp_path: Path) -> None:
    backend = Backend(["attempt-failed", "attempt-failed"])

    result = run(tmp_path, backend)

    assert result.disposition is (
        LammpsDeterministicControllerDisposition.TASK_FAILED
    )
    assert backend.calls[-1] == ("complete", (False, True))
    assert result.retry_count == 1


def test_nonterminal_observation_is_followed_by_an_explicit_new_check(tmp_path: Path) -> None:
    backend = Backend(["attempt-running", "attempt-completed"])
    result = run(tmp_path, backend)
    assert result.disposition is LammpsDeterministicControllerDisposition.SUCCEEDED
    checks = [item for item in result.exchanges if item.call.tool is WorkflowToolName.OBSERVE_ATTEMPT]
    assert len(checks) == 2
    assert [item.call.observation.wait_seconds for item in checks] == [0.01, 0.01]
    assert sum(name == "observe" for name, _ in backend.calls) == 2


def test_exhausted_observation_budget_does_not_claim_running_job_failed_or_stopped(tmp_path: Path) -> None:
    backend = Backend(["attempt-running"] * 10)
    result = run(tmp_path, backend)
    assert result.disposition is LammpsDeterministicControllerDisposition.INCOMPLETE
    assert result.reason == "tool-occurrence-limit-exceeded"
    assert sum(name == "observe" for name, _ in backend.calls) == 10
    assert not any(name in ("complete", "cancel") for name, _ in backend.calls)
    assert verify_lammps_deterministic_controller_package(result.destination) == result


@pytest.mark.parametrize("substitute_old_context", [False, True],
                         ids=["exact-retained-response", "reject-old-context-substitution"])
def test_restart_replays_partial_journal_without_repeating_submission(
    tmp_path: Path,
    substitute_old_context: bool,
) -> None:
    facts = runtime_facts()
    first_backend = Backend(["attempt-completed"])
    first = LammpsWorkflowHarness(sleeper=lambda _: None, facts=facts, backend=first_backend)
    context_response = first.execute(
        WorkflowToolCall(
            run_id=facts.run_id,
            sequence=1,
            stage=first.state.stage,
            tool=WorkflowToolName.GET_RUN_CONTEXT,
        )
    )
    first.execute(
        WorkflowToolCall(
            run_id=facts.run_id,
            sequence=2,
            stage=first.state.stage,
            tool=WorkflowToolName.PREPARE_RUN,
        )
    )
    first.execute(
        WorkflowToolCall(
            run_id=facts.run_id,
            sequence=3,
            stage=first.state.stage,
            tool=WorkflowToolName.SUBMIT_ATTEMPT,
            operation_id="lammps-attempt",
            launch=WorkflowLaunchRequest(nodes=4, tasks=8),
        )
    )
    partial = tmp_path / "controller-evidence.partial"
    partial.mkdir(mode=0o700)
    payloads = partial / "payloads"
    payloads.mkdir(mode=0o700)
    (partial / "runtime-facts.json").write_bytes(
        encode_workflow_runtime_facts(facts)
    )
    (partial / "tool-contract.json").write_bytes(
        encode_workflow_tool_contract(lammps_workflow_tool_contract())
    )
    (partial / "state-machine.json").write_bytes(
        encode_workflow_state_machine(lammps_workflow_state_machine())
    )
    (partial / "workflow-tool-journal.jsonl").write_bytes(
        encode_workflow_tool_journal(first.exchanges)
    )
    # Retain the exact response just as the production recorder does. The
    # context envelope is distinct from the separately retained runtime facts.
    assert context_response.payload is not None
    context_payload = context_response.payload
    if substitute_old_context:
        context_payload = encode_workflow_runtime_facts(facts)
    (payloads / "000001.bin").write_bytes(context_payload)
    for path in partial.iterdir():
        path.chmod(0o700 if path.is_dir() else 0o400)
    (partial / "workflow-tool-journal.jsonl").chmod(0o600)
    (payloads / "000001.bin").chmod(0o400)

    restarted_backend = Backend(["attempt-completed"])
    restarted = LammpsWorkflowHarness(sleeper=lambda _: None, facts=facts, backend=restarted_backend)
    if substitute_old_context:
        with pytest.raises(LammpsDeterministicControllerError,
                           match="partial controller payload disagrees"):
            run_lammps_deterministic_controller(
                harness=restarted,
                destination=tmp_path / "controller-evidence",
                poll_interval_seconds=0.01,
            )
        assert restarted_backend.calls == []
        assert not (tmp_path / "controller-evidence").exists()
        assert (payloads / "000001.bin").read_bytes() == context_payload
        return
    result = run_lammps_deterministic_controller(
        harness=restarted,
        destination=tmp_path / "controller-evidence",
        poll_interval_seconds=0.01,
    )

    assert result.disposition is LammpsDeterministicControllerDisposition.SUCCEEDED
    assert not any(
        name in {"prepare", "submit"} for name, _ in restarted_backend.calls
    )
    assert restarted_backend.calls[0] == ("observe", "attempt-1")
    assert (result.destination / "payloads/000001.bin").read_bytes() == context_payload
    assert verify_lammps_deterministic_controller_package(result.destination) == result


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    for name in ("controller-evidence", "controller-evidence.partial"):
        destination = tmp_path / name
        destination.mkdir()
        harness = LammpsWorkflowHarness(sleeper=lambda _: None,
            facts=runtime_facts(), backend=Backend(["attempt-completed"])
        )
        with pytest.raises((FileExistsError, LammpsDeterministicControllerError)):
            run_lammps_deterministic_controller(
                harness=harness,
                destination=tmp_path / "controller-evidence",
                poll_interval_seconds=0.01,
            )
        if name == "controller-evidence":
            destination.rmdir()


def test_replay_rejects_tool_payload_tampering(tmp_path: Path) -> None:
    result = run(tmp_path, Backend(["attempt-completed"]))
    payload = result.destination / "payloads/000001.bin"
    payload.chmod(0o600)
    payload.write_bytes(b"changed\n")

    with pytest.raises(LammpsDeterministicControllerError, match="manifest"):
        verify_lammps_deterministic_controller_package(result.destination)
