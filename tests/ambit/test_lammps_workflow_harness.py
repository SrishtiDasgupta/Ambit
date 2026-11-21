from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from src.ambit.schemas.workflow_observation_request import WorkflowObservationRequest

import hashlib

from src.ambit.lammps_workflow_harness import (
    LammpsBackendOutcome,
    LammpsWorkflowHarness,
)
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_runtime_facts,
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.workflow_tool_protocol import (
    WorkflowToolCall,
    WorkflowToolName,
    WorkflowToolResultOutcome,
)
from src.ambit.storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)


RUN_ID = "lammps-run-001"


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def runtime_facts():
    return lammps_workflow_runtime_facts(
        run_id=RUN_ID,
        workspace_path="/ambit/run/lammps-run-001/output",
        scratch_path="/ambit/run/lammps-run-001/scratch",
        task_input_sha256=digest(b"input"),
        task_specification_sha256=digest(b"specification"),
        validator_sha256=digest(b"validator"),
        system_prompt_sha256=digest(b"system prompt"),
        task_prompt_sha256=digest(b"task prompt"),
        tool_contract_sha256=digest(
            encode_workflow_tool_contract(lammps_workflow_tool_contract())
        ),
        state_machine_sha256=digest(
            encode_workflow_state_machine(lammps_workflow_state_machine())
        ),
    )


class Backend:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []
        self.launches: list[WorkflowLaunchRequest] = []

    def prepare_run(self, facts):
        self.calls.append(("prepare", facts.run_id))
        return LammpsBackendOutcome.succeeded(
            "workspace-created", transitions=("workspace-prepared",)
        )

    def submit_attempt(self, facts, *, recovery: bool, launch: WorkflowLaunchRequest):
        self.calls.append(("submit", recovery))
        self.launches.append(launch)
        ordinal = 2 if recovery else 1
        transitions = (
            ("approved-retry", "attempt-submitted")
            if recovery
            else ("attempt-submitted",)
        )
        return LammpsBackendOutcome.succeeded(
            "attempt-created",
            transitions=transitions,
            attempt_id=f"attempt-{ordinal}",
        )

    def observe_attempt(self, facts, *, attempt_id: str):
        self.calls.append(("observe", attempt_id))
        observations = sum(name == "observe" for name, _ in self.calls)
        trigger = "attempt-running" if observations == 1 else "attempt-completed"
        return LammpsBackendOutcome.succeeded(
            "attempt-observed", transitions=(trigger,)
        )

    def cancel_attempt(self, facts, *, attempt_id: str):
        self.calls.append(("cancel", attempt_id))
        return LammpsBackendOutcome.succeeded("attempt-cancelled")

    def read_artifact(self, facts, *, artifact_id: str, attempt_id: str | None):
        self.calls.append(("read", (artifact_id, attempt_id)))
        return LammpsBackendOutcome.succeeded(
            "artifact-read", artifacts=(artifact_id,), payload=b"artifact bytes"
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


def call(harness, tool, *, artifact=(), operation=None, attempt=None):
    return WorkflowToolCall(
        run_id=RUN_ID,
        sequence=harness.state.total_calls + 1,
        stage=harness.state.stage,
        tool=tool,
        artifact_ids=artifact,
        operation_id=operation,
        launch=WorkflowLaunchRequest(nodes=1, tasks=2) if tool is WorkflowToolName.SUBMIT_ATTEMPT else None,
        observation=WorkflowObservationRequest(wait_seconds=0) if tool is WorkflowToolName.OBSERVE_ATTEMPT else None,
        attempt_id=attempt,
    )


def test_executes_nominal_route_through_exact_backend_operations() -> None:
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)

    context = harness.execute(call(harness, WorkflowToolName.GET_RUN_CONTEXT))
    assert context.payload is not None
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    submission = harness.execute(
        call(
            harness,
            WorkflowToolName.SUBMIT_ATTEMPT,
            operation="lammps-attempt",
        )
    )
    assert submission.exchange.result.attempt_id == "attempt-1"
    harness.execute(
        call(
            harness,
            WorkflowToolName.OBSERVE_ATTEMPT,
            attempt="attempt-1",
        )
    )
    harness.execute(
        call(
            harness,
            WorkflowToolName.OBSERVE_ATTEMPT,
            attempt="attempt-1",
        )
    )
    validation = harness.execute(
        call(
            harness,
            WorkflowToolName.VALIDATE_RUN,
            operation="lammps-validator",
        )
    )
    assert validation.payload == b'{"disposition":"passed"}\n'
    harness.execute(call(harness, WorkflowToolName.COMPLETE_RUN))

    assert harness.state.stage is WorkflowStageV02.TERMINAL_SUCCESS
    assert harness.state.submission_count == 1
    assert len(harness.exchanges) == 7
    assert backend.calls[-1] == ("complete", (True, False))


def test_denied_call_never_reaches_backend_and_is_journaled() -> None:
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    response = harness.execute(
        call(
            harness,
            WorkflowToolName.PATCH_ARTIFACT,
            artifact=("task-input",),
        )
    )

    assert response.exchange.result.outcome is WorkflowToolResultOutcome.DENIED
    assert response.payload is None
    assert backend.calls == []
    assert harness.state.total_calls == 1


def test_backend_cannot_return_payload_without_journal_digest() -> None:
    backend = Backend()
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=backend)
    response = harness.execute(call(harness, WorkflowToolName.GET_RUN_CONTEXT))

    assert response.exchange.result.payload_sha256 == digest(response.payload or b"")


def test_restart_restores_exact_journal_and_continues_next_sequence() -> None:
    first = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    first.execute(call(first, WorkflowToolName.GET_RUN_CONTEXT))
    first.execute(call(first, WorkflowToolName.PREPARE_RUN))
    submission = first.execute(
        call(first, WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt")
    )
    assert submission.exchange.result.attempt_id == "attempt-1"

    class RestoringBackend(Backend):
        def restore_run(self, facts) -> None:
            self.calls.append(("restore", facts.run_id))

    restarted_backend = RestoringBackend()
    restarted = LammpsWorkflowHarness(
        facts=runtime_facts(), backend=restarted_backend
    )
    restarted.restore(first.exchanges)
    observed = restarted.execute(
        call(restarted, WorkflowToolName.OBSERVE_ATTEMPT, attempt="attempt-1")
    )

    assert restarted.state.total_calls == 4
    assert observed.exchange.call.sequence == 4
    assert observed.exchange.elapsed_wall_time_seconds >= (
        first.exchanges[-1].elapsed_wall_time_seconds
    )
    assert restarted_backend.calls == [
        ("restore", RUN_ID),
        ("observe", "attempt-1"),
    ]
