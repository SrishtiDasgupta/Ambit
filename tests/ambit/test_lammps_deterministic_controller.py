from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.lammps_deterministic_controller import (
    LammpsDeterministicControllerDisposition,
    LammpsDeterministicControllerError,
    run_lammps_deterministic_controller,
    verify_lammps_deterministic_controller_package,
)
from src.ambit.lammps_workflow_harness import (
    LammpsBackendOutcome,
    LammpsWorkflowHarness,
)
from src.ambit.storage.jsonl_workflow_tool_journal import (
    decode_workflow_tool_journal,
)
from src.ambit.workflow_tool_journal import replay_workflow_tool_journal
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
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

    def submit_attempt(self, facts, *, recovery: bool):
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
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    return run_lammps_deterministic_controller(
        harness=harness,
        destination=tmp_path / "controller-evidence",
        sleep=lambda _: None,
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


def test_poll_exhaustion_is_incomplete_without_fabricated_completion(
    tmp_path: Path,
) -> None:
    backend = Backend(["attempt-running"] * 10)

    result = run(tmp_path, backend)

    assert result.disposition is (
        LammpsDeterministicControllerDisposition.INCOMPLETE
    )
    assert result.reason == "observation-budget-exhausted"
    assert not any(name == "complete" for name, _ in backend.calls)
    assert len(
        [item for item in result.exchanges if item.call.tool.value == "observe_attempt"]
    ) == 10


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    for name in ("controller-evidence", "controller-evidence.partial"):
        destination = tmp_path / name
        destination.mkdir()
        harness = LammpsWorkflowHarness(
            facts=runtime_facts(), backend=Backend(["attempt-completed"])
        )
        with pytest.raises((FileExistsError, LammpsDeterministicControllerError)):
            run_lammps_deterministic_controller(
                harness=harness,
                destination=tmp_path / "controller-evidence",
                sleep=lambda _: None,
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
