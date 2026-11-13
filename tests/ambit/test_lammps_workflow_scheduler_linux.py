from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from src.ambit.lammps_workflow_harness import LammpsBackendOutcome
from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_runtime_facts,
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.lammps_workflow_scheduler_linux import (
    LammpsWorkflowSchedulerLinux,
    LammpsWorkflowSchedulerLinuxConfiguration,
    LammpsWorkflowSchedulerLinuxError,
)
from src.ambit.schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolResultOutcome
from src.ambit.storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from tests.ambit.test_controller_scheduler_operation import operation


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def source(tmp_path: Path, name: str, payload: bytes = b"source\n") -> Path:
    path = tmp_path / name
    path.write_bytes(payload)
    executable = {
        "sbatch",
        "scontrol",
        "scancel",
        "srun",
        "apptainer",
        "sh",
        "sleep",
    }
    path.chmod(0o500 if name in executable else 0o400)
    return path


def facts(
    tmp_path: Path,
    *,
    nodes: int = 1,
    mpi_ranks: int = 2,
    time_limit_seconds: int = 300,
):
    return lammps_workflow_runtime_facts(
        run_id="lammps-run-001",
        workspace_path=str(tmp_path / "workspace"),
        scratch_path=str(tmp_path / "scratch"),
        task_input_sha256=digest(b"input\n"),
        task_specification_sha256=digest(b"specification\n"),
        validator_sha256=digest(b"validator\n"),
        system_prompt_sha256=digest(b"system prompt\n"),
        task_prompt_sha256=digest(b"task prompt\n"),
        tool_contract_sha256=digest(
            encode_workflow_tool_contract(lammps_workflow_tool_contract())
        ),
        state_machine_sha256=digest(
            encode_workflow_state_machine(lammps_workflow_state_machine())
        ),
        nodes=nodes,
        mpi_ranks=mpi_ranks,
        memory_per_node_mib=1024,
        time_limit_seconds=time_limit_seconds,
    )


@dataclass(frozen=True)
class Receipt:
    observation: object
    command_stdout: bytes
    command_stderr: bytes


class Gateway:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.query_states: list[str | tuple[str, ...]] = ["RUNNING"]

    def __call__(self, **values):
        self.calls.append(values)
        kind = values["operation"]
        target = values["target_job_id"]
        if kind is ControllerSchedulerOperationKind.SUBMIT:
            submission_count = sum(
                call["operation"] is ControllerSchedulerOperationKind.SUBMIT
                for call in self.calls
            )
            claimed = 14153 + submission_count
            stdout = f"{claimed}\n".encode("ascii")
        elif kind is ControllerSchedulerOperationKind.QUERY:
            state = self.query_states.pop(0)
            states = [state] if isinstance(state, str) else list(state)
            stdout = (
                json.dumps(
                    {
                        "jobs": [
                            {
                                "cluster": "white-lion",
                                "job_id": target,
                                "job_state": states,
                            }
                        ],
                        "errors": [],
                        "warnings": [],
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            ).encode("ascii")
            claimed = None
        else:
            stdout = b""
            claimed = None
        observed = replace(
            operation(kind=kind),
            run_id=values["run_id"],
            operation_id=values["operation_id"],
            source_sequence=values["source_sequence"],
            scheduler_cluster=values["scheduler_cluster"],
            target_job_id=target,
            command_path=str(values["command_path"]),
            command_sha256=values["command_sha256"],
            argv=values["argv"],
            outcome=ControllerSchedulerOperationOutcome.SUCCEEDED,
            stdout_size_bytes=len(stdout),
            stdout_sha256=digest(stdout),
            stderr_size_bytes=0,
            stderr_sha256=digest(b""),
            claimed_submitted_job_id=claimed,
        )
        return Receipt(observed, stdout, b"")


def configuration(tmp_path: Path):
    paths = {
        name: source(tmp_path, name, payload)
        for name, payload in (
            ("sbatch", b"sbatch\n"),
            ("scontrol", b"scontrol\n"),
            ("scancel", b"scancel\n"),
            ("srun", b"srun\n"),
            ("apptainer", b"apptainer\n"),
            ("sh", b"shell\n"),
            ("lammps.sif", b"sif\n"),
            ("input.lammps", b"input\n"),
            ("restart-validation.in", b"restart\n"),
            ("normalizer.py", b"normalizer\n"),
        )
    }
    return LammpsWorkflowSchedulerLinuxConfiguration(
        scheduler_cluster="white-lion",
        sbatch_path=paths["sbatch"],
        sbatch_sha256=digest(b"sbatch\n"),
        scontrol_path=paths["scontrol"],
        scontrol_sha256=digest(b"scontrol\n"),
        scancel_path=paths["scancel"],
        scancel_sha256=digest(b"scancel\n"),
        srun_path=paths["srun"],
        srun_sha256=digest(b"srun\n"),
        apptainer_path=paths["apptainer"],
        apptainer_sha256=digest(b"apptainer\n"),
        shell_path=paths["sh"],
        shell_sha256=digest(b"shell\n"),
        sif_path=paths["lammps.sif"],
        sif_sha256=digest(b"sif\n"),
        task_input_path=paths["input.lammps"],
        task_input_sha256=digest(b"input\n"),
        restart_input_path=paths["restart-validation.in"],
        restart_input_sha256=digest(b"restart\n"),
        normalizer_path=paths["normalizer.py"],
        normalizer_sha256=digest(b"normalizer\n"),
    )


def prepared(tmp_path: Path):
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(
        configuration(tmp_path),
        gateway=gateway,
    )
    runtime = facts(tmp_path)
    result = scheduler.prepare_run(runtime)
    assert result.transitions == ("workspace-prepared",)
    return scheduler, gateway, runtime


def test_excluded_nodes_reach_submission_and_cannot_change_on_replay(tmp_path):
    config = replace(configuration(tmp_path), excluded_nodes=('node-a', 'node-b'))
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(config, gateway=gateway)
    runtime = facts(tmp_path)
    scheduler.prepare_run(runtime)
    scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    assert '--exclude=node-a,node-b' in gateway.calls[0]['argv']
    plan = json.loads((Path(runtime.workspace_path) / 'attempts/attempt-1/attempt-plan.json').read_bytes())
    assert '--exclude=node-a,node-b' in plan['sbatch_argv']
    replay = LammpsWorkflowSchedulerLinux(config, gateway=Gateway())
    assert replay.prepare_run(runtime).reason == 'workspace-recovered'
    changed = LammpsWorkflowSchedulerLinux(replace(config, excluded_nodes=('node-a',)), gateway=Gateway())
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match='plan'):
        changed.prepare_run(runtime)


@pytest.mark.parametrize('excluded', [('node-a', 'node-a'), ('node-b', 'node-a'), ('node[1-3]',), ('--flag',), ('node,a',), ['node-a']])
def test_rejects_ambiguous_excluded_node_lists(tmp_path, excluded):
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match='excluded nodes'):
        replace(configuration(tmp_path), excluded_nodes=excluded)


def test_measured_submission_is_one_ordinary_slurm_submission(tmp_path: Path) -> None:
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(
        configuration(tmp_path),
        gateway=gateway,
    )
    runtime = facts(tmp_path)
    scheduler.prepare_run(runtime)

    scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))

    assert len(gateway.calls) == 1
    assert gateway.calls[0]["operation"] is ControllerSchedulerOperationKind.SUBMIT
    assert "--hold" not in gateway.calls[0]["argv"]
    assert "--ambit-run-id=lammps-run-001" in gateway.calls[0]["argv"]
    assert "--ambit-attempt=1" in gateway.calls[0]["argv"]
    plan = json.loads(
        (tmp_path / "workspace/attempts/attempt-1/attempt-plan.json").read_bytes()
    )
    assert plan["submission_state"] == "ordinary-slurm-submission"
    assert plan["placement_policy"] == "scheduler-selected"
    assert not (tmp_path / "workspace/attempts/attempt-1/admission-receipt.json").exists()


def test_multi_node_submission_does_not_name_compute_nodes(tmp_path: Path) -> None:
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(
        configuration(tmp_path),
        gateway=gateway,
    )
    runtime = facts(tmp_path, nodes=4, mpi_ranks=8)
    scheduler.prepare_run(runtime)

    scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))

    plan = json.loads(
        (tmp_path / "workspace/attempts/attempt-1/attempt-plan.json").read_bytes()
    )
    assert plan["nodes"] == 4
    assert plan["mpi_ranks"] == 8
    assert not any(value.startswith("--nodelist=") for value in plan["sbatch_argv"])


def test_submission_preserves_a_multi_day_resource_deadline(tmp_path: Path) -> None:
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(
        configuration(tmp_path),
        gateway=gateway,
    )
    runtime = facts(
        tmp_path, nodes=4, mpi_ranks=8, time_limit_seconds=3 * 24 * 60 * 60
    )
    scheduler.prepare_run(runtime)

    scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))

    plan = json.loads(
        (tmp_path / "workspace/attempts/attempt-1/attempt-plan.json").read_bytes()
    )
    assert plan["time_limit_seconds"] == 259200
    assert "--time=3-00:00:00" in plan["sbatch_argv"]
    assert "--hold" not in plan["sbatch_argv"]


def test_prepares_fresh_roots_and_source_bound_fault_attempt(tmp_path: Path) -> None:
    scheduler, gateway, runtime = prepared(tmp_path)

    result = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=1))

    assert result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert result.transitions == ("attempt-submitted",)
    assert result.attempt_id == "slurm-job:white-lion:14154"
    script = tmp_path / "workspace/attempts/attempt-1/attempt.sbatch"
    assert script.is_file()
    assert b"--ntasks=1" in script.read_bytes()
    plan = json.loads(
        (tmp_path / "workspace/attempts/attempt-1/attempt-plan.json").read_bytes()
    )
    assert plan["batch_script_sha256"] == digest(script.read_bytes())
    assert plan["sources"]["sif"]["sha256"] == digest(b"sif\n")
    assert gateway.calls[0]["operation"] is ControllerSchedulerOperationKind.SUBMIT
    assert gateway.calls[0]["argv"][-1] == str(script)


def test_observes_running_then_failed_attempt_from_own_job_and_returncode(
    tmp_path: Path,
) -> None:
    scheduler, gateway, runtime = prepared(tmp_path)
    submitted = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    assert submitted.attempt_id is not None
    gateway.query_states[:] = ["RUNNING", "COMPLETED"]

    running = scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)
    assert running.transitions == ("attempt-running",)
    returncode = tmp_path / "workspace/attempts/attempt-1/execution.returncode"
    returncode.write_text("1\n", encoding="ascii")
    failed = scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)

    assert failed.transitions == ("attempt-failed",)
    assert all(
        call["target_job_id"] == 14154
        for call in gateway.calls
        if call["operation"] is ControllerSchedulerOperationKind.QUERY
    )


def test_each_observation_issues_one_query_and_returns_running(
    tmp_path: Path,
) -> None:
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(
        configuration(tmp_path),
        gateway=gateway,
    )
    runtime = facts(tmp_path, time_limit_seconds=172800)
    scheduler.prepare_run(runtime)
    submitted = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    assert submitted.attempt_id is not None
    gateway.query_states[:] = ["RUNNING", "COMPLETED"]
    returncode = tmp_path / "workspace/attempts/attempt-1/execution.returncode"
    returncode.write_text("0\n", encoding="ascii")

    observed = scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)

    assert observed.transitions == ("attempt-running",)
    assert sum(call["operation"] is ControllerSchedulerOperationKind.QUERY for call in gateway.calls) == 1
    completed = scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)
    assert completed.transitions == ("attempt-completed",)
    assert sum(
        call["operation"] is ControllerSchedulerOperationKind.QUERY
        for call in gateway.calls
    ) == 2


def test_completing_state_requires_another_controller_observation(
    tmp_path: Path,
) -> None:
    gateway = Gateway()
    scheduler = LammpsWorkflowSchedulerLinux(
        configuration(tmp_path),
        gateway=gateway,
    )
    runtime = facts(tmp_path)
    scheduler.prepare_run(runtime)
    submitted = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    assert submitted.attempt_id is not None
    gateway.query_states[:] = [("COMPLETED", "COMPLETING"), "COMPLETED"]
    returncode = tmp_path / "workspace/attempts/attempt-1/execution.returncode"
    returncode.write_text("0\n", encoding="ascii")

    observed = scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)

    assert observed.transitions == ("attempt-running",)
    assert sum(call["operation"] is ControllerSchedulerOperationKind.QUERY for call in gateway.calls) == 1
    completed = scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)
    assert completed.transitions == ("attempt-completed",)
    assert sum(
        call["operation"] is ControllerSchedulerOperationKind.QUERY
        for call in gateway.calls
    ) == 2


def test_restart_recovers_exact_submission_without_duplicate_sbatch(
    tmp_path: Path,
) -> None:
    gateway = Gateway()
    frozen = configuration(tmp_path)
    runtime = facts(tmp_path)
    first = LammpsWorkflowSchedulerLinux(frozen, gateway=gateway)
    first.prepare_run(runtime)
    submitted = first.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    assert submitted.attempt_id == "slurm-job:white-lion:14154"
    binding = tmp_path / (
        "workspace/attempts/attempt-1/scheduler-binding.json"
    )
    assert binding.is_file()
    assert binding.stat().st_mode & 0o777 == 0o400

    restarted = LammpsWorkflowSchedulerLinux(frozen, gateway=gateway)
    prepared = restarted.prepare_run(runtime)
    recovered = restarted.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))

    assert prepared.reason == "workspace-recovered"
    assert recovered.attempt_id == submitted.attempt_id
    assert recovered.reason == "attempt-recovered"
    assert sum(
        call["operation"] is ControllerSchedulerOperationKind.SUBMIT
        for call in gateway.calls
    ) == 1


def test_restart_refuses_changed_scheduler_binding(tmp_path: Path) -> None:
    gateway = Gateway()
    frozen = configuration(tmp_path)
    runtime = facts(tmp_path)
    first = LammpsWorkflowSchedulerLinux(frozen, gateway=gateway)
    first.prepare_run(runtime)
    first.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    binding = tmp_path / "workspace/attempts/attempt-1/scheduler-binding.json"
    binding.chmod(0o600)
    document = json.loads(binding.read_bytes())
    document["job_id"] = 99999
    binding.write_text(
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    restarted = LammpsWorkflowSchedulerLinux(frozen, gateway=gateway)
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="binding"):
        restarted.prepare_run(runtime)


def test_recovery_is_exactly_second_two_rank_attempt(tmp_path: Path) -> None:
    scheduler, gateway, runtime = prepared(tmp_path)
    submitted = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=1, tasks=1))
    assert submitted.attempt_id is not None
    gateway.query_states[:] = ["COMPLETED"]
    returncode = tmp_path / "workspace/attempts/attempt-1/execution.returncode"
    returncode.write_text("1\n", encoding="ascii")
    scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)

    recovered = scheduler.submit_attempt(runtime, recovery=True, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))

    assert recovered.transitions == ("approved-retry", "attempt-submitted")
    script = tmp_path / "workspace/attempts/attempt-2/attempt.sbatch"
    assert b"--ntasks=2" in script.read_bytes()


def test_cancel_rejects_unbound_job_and_routes_bound_job_through_gateway(
    tmp_path: Path,
) -> None:
    scheduler, gateway, runtime = prepared(tmp_path)
    submitted = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    assert submitted.attempt_id is not None

    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="bound"):
        scheduler.cancel_attempt(
            runtime, attempt_id="slurm-job:white-lion:99999"
        )
    cancelled = scheduler.cancel_attempt(
        runtime, attempt_id=submitted.attempt_id
    )

    assert cancelled.reason == "attempt-cancelled"
    assert gateway.calls[-1]["operation"] is ControllerSchedulerOperationKind.CANCEL
    assert gateway.calls[-1]["target_job_id"] == 14154


def test_changed_source_is_rejected_before_workspace_creation(tmp_path: Path) -> None:
    config = configuration(tmp_path)
    config.task_input_path.chmod(0o600)
    config.task_input_path.write_bytes(b"changed\n")
    scheduler = LammpsWorkflowSchedulerLinux(config, gateway=Gateway())

    result = scheduler.prepare_run(facts(tmp_path))

    assert result == LammpsBackendOutcome.failed("source-identity-disagrees")
    assert not (tmp_path / "workspace").exists()


def test_refuses_existing_run_root_without_replacing_it(tmp_path: Path) -> None:
    config = configuration(tmp_path)
    (tmp_path / "workspace").mkdir()
    scheduler = LammpsWorkflowSchedulerLinux(config, gateway=Gateway())

    result = scheduler.prepare_run(facts(tmp_path))

    assert result == LammpsBackendOutcome.failed("run-root-already-exists")


def test_recovery_requires_observed_failed_initial_attempt(tmp_path: Path) -> None:
    scheduler, _, runtime = prepared(tmp_path)
    scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))

    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="failed initial"):
        scheduler.submit_attempt(runtime, recovery=True, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))


def test_contradictory_scheduler_states_fail_closed(tmp_path: Path) -> None:
    scheduler, gateway, runtime = prepared(tmp_path)
    submitted = scheduler.submit_attempt(runtime, recovery=False, launch=WorkflowLaunchRequest(nodes=runtime.resources.nodes, tasks=runtime.resources.mpi_ranks))
    assert submitted.attempt_id is not None
    gateway.query_states[:] = ["FAILED"]

    original = gateway.__call__

    def contradictory(**values):
        receipt = original(**values)
        if values["operation"] is not ControllerSchedulerOperationKind.QUERY:
            return receipt
        payload = json.loads(receipt.command_stdout)
        payload["jobs"][0]["job_state"] = ["COMPLETED", "FAILED"]
        stdout = (
            json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode("ascii")
        return replace(receipt, command_stdout=stdout)

    scheduler._gateway = contradictory
    with pytest.raises(LammpsWorkflowSchedulerLinuxError, match="contradictory"):
        scheduler.observe_attempt(runtime, attempt_id=submitted.attempt_id)
