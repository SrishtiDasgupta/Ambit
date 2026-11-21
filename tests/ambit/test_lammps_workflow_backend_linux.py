from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from src.ambit.schemas.workflow_observation_request import WorkflowObservationRequest

import hashlib
from pathlib import Path

import pytest

from src.ambit.lammps_task_oracle import LammpsOracleDisposition
from src.ambit.lammps_workflow_backend_linux import (
    LammpsWorkflowBackendLinux,
    LammpsWorkflowBackendLinuxConfiguration,
    LammpsWorkflowBackendLinuxError,
)
from src.ambit.lammps_workflow_harness import LammpsBackendOutcome
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_runtime_facts,
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.storage.json_lammps_task_oracle import (
    decode_lammps_task_oracle_result,
    encode_lammps_task_specification,
)
from src.ambit.storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from src.ambit.schemas.workflow_tool_protocol import (
    WorkflowToolCall,
    WorkflowToolName,
)
from tests.ambit.test_lammps_task_oracle import (
    FINAL_DATA,
    INPUT,
    RESTART,
    log,
    restart_log,
    specification,
)


ATTEMPT_ID = "slurm-job:white-lion:14154"


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


class Scheduler:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.attempt = root / "workspace/attempts/attempt-1"
        self.calls: list[tuple[str, object]] = []

    def prepare_run(self, facts):
        self.calls.append(("prepare", facts.run_id))
        Path(facts.workspace_path).mkdir(mode=0o700)
        Path(facts.scratch_path).mkdir(mode=0o700)
        self.attempt.mkdir(mode=0o700, parents=True)
        return LammpsBackendOutcome.succeeded(
            "workspace-created", transitions=("workspace-prepared",)
        )

    def restore_run(self, facts) -> None:
        self.calls.append(("restore", facts.run_id))

    def submit_attempt(self, facts, *, recovery: bool, launch: WorkflowLaunchRequest,
                       request_sequence: int | None = None):
        self.calls.append(("submit", recovery))
        return LammpsBackendOutcome.succeeded(
            "attempt-created",
            transitions=("attempt-submitted",),
            attempt_id=ATTEMPT_ID,
        )

    def observe_attempt(self, facts, *, attempt_id: str):
        self.calls.append(("observe", attempt_id))
        return LammpsBackendOutcome.succeeded(
            "attempt-observed", transitions=("attempt-completed",)
        )

    def cancel_attempt(self, facts, *, attempt_id: str):
        self.calls.append(("cancel", attempt_id))
        return LammpsBackendOutcome.succeeded("attempt-cancelled")

    def attempt_directory(self, facts, *, attempt_id: str):
        if attempt_id != ATTEMPT_ID:
            raise LammpsWorkflowBackendLinuxError("attempt is not bound")
        return self.attempt


def sources(tmp_path: Path):
    task_input = tmp_path / "input.lammps"
    task_input.write_bytes(INPUT)
    specification_path = tmp_path / "task-specification.json"
    specification_payload = encode_lammps_task_specification(specification())
    specification_path.write_bytes(specification_payload)
    validator = Path("src/ambit/lammps_task_oracle.py").resolve()
    return task_input, specification_path, specification_payload, validator


def runtime_facts(tmp_path: Path, specification_payload: bytes, validator: Path):
    return lammps_workflow_runtime_facts(
        run_id="lammps-run-001",
        workspace_path=str(tmp_path / "workspace"),
        scratch_path=str(tmp_path / "scratch"),
        task_input_sha256=digest(INPUT),
        task_specification_sha256=digest(specification_payload),
        validator_sha256=digest(validator.read_bytes()),
        system_prompt_sha256=digest(b"system prompt\n"),
        task_prompt_sha256=digest(b"task prompt\n"),
        tool_contract_sha256=digest(
            encode_workflow_tool_contract(lammps_workflow_tool_contract())
        ),
        state_machine_sha256=digest(
            encode_workflow_state_machine(lammps_workflow_state_machine())
        ),
    )


def backend(tmp_path: Path, *, prepare: bool = True):
    task_input, spec, spec_payload, validator = sources(tmp_path)
    scheduler = Scheduler(tmp_path)
    value = LammpsWorkflowBackendLinux(
        scheduler=scheduler,
        configuration=LammpsWorkflowBackendLinuxConfiguration(
            task_input_path=task_input,
            task_input_sha256=digest(INPUT),
            task_specification_path=spec,
            task_specification_sha256=digest(spec_payload),
            validator_path=validator,
            validator_sha256=digest(validator.read_bytes()),
        ),
    )
    facts = runtime_facts(tmp_path, spec_payload, validator)
    if prepare:
        value.prepare_run(facts)
    return value, scheduler, facts


def populate_success(attempt: Path) -> None:
    payloads = {
        "log.lammps": log(),
        "final.data": FINAL_DATA,
        "final.restart": RESTART,
        "restart-validation.log": restart_log(),
        "restart-validation.stderr": b"",
        "task.stderr": b"",
        "batch.stdout": b"batch output\n",
        "batch.stderr": b"",
        "execution.returncode": b"0\n",
        "restart-validation.returncode": b"0\n",
    }
    for name, payload in payloads.items():
        (attempt / name).write_bytes(payload)


def test_restart_restores_prepared_backend_before_pending_submission(
    tmp_path: Path,
) -> None:
    first_backend, _, facts = backend(tmp_path, prepare=False)
    first = LammpsWorkflowHarness(facts=facts, backend=first_backend)
    first.execute(
        WorkflowToolCall(
            run_id=facts.run_id,
            sequence=1,
            stage=first.state.stage,
            tool=WorkflowToolName.PREPARE_RUN,
        )
    )

    restarted_backend, scheduler, restarted_facts = backend(
        tmp_path, prepare=False
    )
    restarted = LammpsWorkflowHarness(
        facts=restarted_facts, backend=restarted_backend
    )
    restarted.restore(first.exchanges)
    result = restarted.execute(
        WorkflowToolCall(
            run_id=restarted_facts.run_id,
            sequence=2,
            stage=restarted.state.stage,
            tool=WorkflowToolName.SUBMIT_ATTEMPT,
            operation_id="lammps-attempt",
            launch=WorkflowLaunchRequest(nodes=1, tasks=2),
        )
    )

    assert result.exchange.result.attempt_id == ATTEMPT_ID
    assert scheduler.calls == [
        ("restore", facts.run_id),
        ("submit", False),
    ]


def test_reads_only_declared_attempt_scoped_artifacts(tmp_path: Path) -> None:
    value, scheduler, facts = backend(tmp_path)
    populate_success(scheduler.attempt)

    result = value.read_artifact(
        facts, artifact_id="task-log", attempt_id=ATTEMPT_ID
    )
    assert result.payload == log()
    assert result.artifacts == ("task-log",)
    with pytest.raises(LammpsWorkflowBackendLinuxError, match="attempt"):
        value.read_artifact(facts, artifact_id="task-log", attempt_id=None)
    with pytest.raises(LammpsWorkflowBackendLinuxError, match="artifact"):
        value.read_artifact(
            facts, artifact_id="undeclared", attempt_id=ATTEMPT_ID
        )


def test_validates_and_atomically_publishes_selected_outputs(tmp_path: Path) -> None:
    value, scheduler, facts = backend(tmp_path)
    value.submit_attempt(facts, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=2))
    populate_success(scheduler.attempt)
    value.observe_attempt(facts, attempt_id=ATTEMPT_ID)

    result = value.validate_run(facts)

    assert result.transitions == ("validator-passed",)
    assert result.payload is not None
    oracle = decode_lammps_task_oracle_result(result.payload)
    assert oracle.disposition is LammpsOracleDisposition.PASSED
    selected = tmp_path / "workspace/selected"
    assert (selected / "final.data").read_bytes() == FINAL_DATA
    assert (selected / "final.restart").read_bytes() == RESTART
    assert (selected / "oracle-result.json").read_bytes() == result.payload
    assert (selected / "SHA256SUMS").is_file()
    assert not (tmp_path / "workspace/selected.partial").exists()


def test_validation_failure_remains_distinct_from_backend_failure(
    tmp_path: Path,
) -> None:
    value, scheduler, facts = backend(tmp_path)
    value.submit_attempt(facts, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=2))
    populate_success(scheduler.attempt)
    (scheduler.attempt / "log.lammps").write_bytes(log(final_step=1900))
    value.observe_attempt(facts, attempt_id=ATTEMPT_ID)

    result = value.validate_run(facts)

    assert result.transitions == ("validator-failed",)
    assert result.payload is not None
    oracle = decode_lammps_task_oracle_result(result.payload)
    assert oracle.disposition is LammpsOracleDisposition.INCOMPLETE


def test_successful_completion_requires_passed_oracle_and_seals_once(
    tmp_path: Path,
) -> None:
    value, scheduler, facts = backend(tmp_path)
    value.submit_attempt(facts, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=2))
    populate_success(scheduler.attempt)
    value.observe_attempt(facts, attempt_id=ATTEMPT_ID)
    value.validate_run(facts)

    result = value.complete_run(
        facts, succeeded=True, recovery_rejected=False
    )

    assert result.reason == "run-sealed"
    assert (tmp_path / "workspace/completion.json").is_file()
    with pytest.raises(FileExistsError):
        value.complete_run(facts, succeeded=True, recovery_rejected=False)


def test_completion_rejects_selected_artifact_tampering(tmp_path: Path) -> None:
    value, scheduler, facts = backend(tmp_path)
    value.submit_attempt(facts, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=2))
    populate_success(scheduler.attempt)
    value.observe_attempt(facts, attempt_id=ATTEMPT_ID)
    value.validate_run(facts)
    (tmp_path / "workspace/selected/final.data").write_bytes(b"changed\n")

    with pytest.raises(LammpsWorkflowBackendLinuxError, match="manifest"):
        value.complete_run(facts, succeeded=True, recovery_rejected=False)


def test_terminal_failure_can_be_sealed_without_selected_outputs(
    tmp_path: Path,
) -> None:
    value, _, facts = backend(tmp_path)

    result = value.complete_run(
        facts, succeeded=False, recovery_rejected=False
    )

    assert result.reason == "run-sealed"
    assert (tmp_path / "workspace/completion.json").is_file()


def test_changed_validator_is_rejected_before_run_preparation(tmp_path: Path) -> None:
    task_input, spec, spec_payload, validator = sources(tmp_path)
    value = LammpsWorkflowBackendLinux(
        scheduler=Scheduler(tmp_path),
        configuration=LammpsWorkflowBackendLinuxConfiguration(
            task_input_path=task_input,
            task_input_sha256=digest(INPUT),
            task_specification_path=spec,
            task_specification_sha256=digest(spec_payload),
            validator_path=validator,
            validator_sha256="0" * 64,
        ),
    )
    facts = runtime_facts(tmp_path, spec_payload, validator)

    result = value.prepare_run(facts)

    assert result == LammpsBackendOutcome.failed("validation-source-disagrees")
    assert not (tmp_path / "workspace").exists()


def test_complete_backend_drives_fast_nominal_harness_route(tmp_path: Path) -> None:
    value, scheduler, facts = backend(tmp_path, prepare=False)
    harness = LammpsWorkflowHarness(facts=facts, backend=value)

    def call(tool: WorkflowToolName, *, operation: str | None = None, attempt=None):
        return WorkflowToolCall(
            run_id=facts.run_id,
            sequence=harness.state.total_calls + 1,
            stage=harness.state.stage,
            tool=tool,
            operation_id=operation,
            launch=WorkflowLaunchRequest(nodes=1, tasks=2) if tool is WorkflowToolName.SUBMIT_ATTEMPT else None,
            observation=WorkflowObservationRequest(wait_seconds=0) if tool is WorkflowToolName.OBSERVE_ATTEMPT else None,
            attempt_id=attempt,
        )

    harness.execute(call(WorkflowToolName.PREPARE_RUN))
    submission = harness.execute(
        call(WorkflowToolName.SUBMIT_ATTEMPT, operation="lammps-attempt")
    )
    populate_success(scheduler.attempt)
    harness.execute(
        call(
            WorkflowToolName.OBSERVE_ATTEMPT,
            attempt=submission.exchange.result.attempt_id,
        )
    )
    harness.execute(
        call(WorkflowToolName.VALIDATE_RUN, operation="lammps-validator")
    )
    harness.execute(call(WorkflowToolName.COMPLETE_RUN))

    assert harness.state.stage.value == "terminal-success"
    assert (tmp_path / "workspace/completion.json").is_file()
