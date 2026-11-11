from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_scheduler_operation_linux import (
    ControllerSchedulerCommandResult,
    execute_controller_scheduler_operation,
)
from src.ambit.lammps_native_authority_source import (
    LammpsNativeAuthoritySourceError,
    create_lammps_native_authority_source,
    verify_lammps_native_authority_source,
)
from src.ambit.lammps_deterministic_controller import (
    run_lammps_deterministic_controller,
)
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
)
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationKind,
)
from src.ambit.schemas.operation_records import DecisionSourceType
from src.ambit.storage.json_authority_measurement import (
    decode_task_utility_measurement,
)
from tests.ambit.test_controller_scheduler_operation_linux import FakeSystem
from tests.ambit.test_lammps_deterministic_controller import Backend
from tests.ambit.test_lammps_native_evidence_import import (
    RUN_ID,
    _compatibility,
    _create,
    _source,
)
from tests.ambit.test_lammps_workflow_harness import runtime_facts


JOB_ID = 14428


class SlurmBackend(Backend):
    def submit_attempt(self, facts, *, recovery: bool, launch: WorkflowLaunchRequest):
        result = super().submit_attempt(facts, recovery=recovery, launch=launch)
        return result.__class__(
            outcome=result.outcome,
            reason=result.reason,
            transitions=result.transitions,
            attempt_id=f"slurm-job:white-lion:{JOB_ID}",
            artifacts=result.artifacts,
            payload=result.payload,
        )


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scheduler_operation(
    scheduler_root: Path,
    *,
    sequence: int,
    kind: ControllerSchedulerOperationKind,
) -> Path:
    command_name = "sbatch" if kind is ControllerSchedulerOperationKind.SUBMIT else "scontrol"
    command_root = scheduler_root.parent / "scheduler-tools"
    command_root.mkdir(exist_ok=True)
    command = command_root / command_name
    if not command.exists():
        command.write_bytes(b"fixed scheduler executable\n")
        command.chmod(0o500)
    destination = scheduler_root / f"operation-{sequence:06d}"
    target = None if kind is ControllerSchedulerOperationKind.SUBMIT else JOB_ID
    stdout = f"{JOB_ID}\n".encode() if target is None else b'{}\n'
    execute_controller_scheduler_operation(
        run_id=RUN_ID,
        operation_id=f"scheduler-operation-{sequence:06d}",
        source_sequence=sequence,
        decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
        decision_source_identity="lammps-deterministic-controller:0.1",
        operation=kind,
        scheduler_cluster="white-lion",
        target_job_id=target,
        command_path=command,
        command_sha256=_sha(command),
        argv=(str(command), "--parsable", "attempt.sbatch")
        if target is None
        else (str(command), "show", "job", str(JOB_ID), "--json"),
        destination=destination,
        normalizer_path=Path(
            "src/ambit/controller_scheduler_operation_normalizer.py"
        ).resolve(),
        timeout_seconds=10,
        system=FakeSystem(ControllerSchedulerCommandResult(0, stdout, b"")),
    )
    return destination


def _inputs(
    tmp_path: Path,
    *,
    plan_schema: str = PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
) -> dict[str, object]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    source, manifests = _source(tmp_path)
    compatibility = _compatibility(tmp_path)
    native_import = tmp_path / "native-import"
    _create(
        tmp_path=tmp_path,
        destination=native_import,
        root=source,
        manifests=manifests,
        compatibility=compatibility,
        plan_schema=plan_schema,
    )
    controller_root = tmp_path / "controller"
    controller_root.mkdir()
    controller = run_lammps_deterministic_controller(
        harness=LammpsWorkflowHarness(
            facts=replace(runtime_facts(), run_id=RUN_ID),
            backend=SlurmBackend(["attempt-completed"]),
        ),
        destination=controller_root / "controller-evidence",
        sleep=lambda _: None,
        poll_interval_seconds=0.01,
    )
    oracle = tmp_path / "oracle-result.json"
    oracle.write_bytes(
        b'{"atom_count":256,"completed_step":2000,"disposition":"passed",'
        b'"final_total_energy":-4.62,"initial_total_energy":-4.61,'
        b'"reason":"all predicates passed","relative_energy_drift":0.002,'
        b'"restart_readable":true,"schema_version":'
        b'"ambit.lammps-task-oracle-result/v0.1","task_id":'
        b'"task:lammps-lj-recovery:v2"}\n'
    )
    execution = tmp_path / "execution.returncode"
    restart = tmp_path / "restart-validation.returncode"
    execution.write_bytes(b"0\n")
    restart.write_bytes(b"0\n")
    scheduler_root = tmp_path / "scheduler-operations"
    scheduler_root.mkdir()
    return {
        "native_import": native_import,
        "controller": controller.destination,
        "scheduler_operation_root": scheduler_root,
        "scheduler_operations": (
            _scheduler_operation(
                scheduler_root,
                sequence=1,
                kind=ControllerSchedulerOperationKind.SUBMIT,
            ),
            _scheduler_operation(
                scheduler_root,
                sequence=2,
                kind=ControllerSchedulerOperationKind.QUERY,
            ),
        ),
        "oracle": oracle,
        "execution": execution,
        "restart": restart,
    }


def _create_package(inputs: dict[str, object], destination: Path):
    return create_lammps_native_authority_source(
        destination=destination,
        native_import=inputs["native_import"],
        controller_package=inputs["controller"],
        scheduler_operation_root=inputs["scheduler_operation_root"],
        scheduler_operations=inputs["scheduler_operations"],
        oracle_result=inputs["oracle"],
        execution_returncode=inputs["execution"],
        restart_validation_returncode=inputs["restart"],
        normalizer_path=Path(
            "src/ambit/controller_scheduler_operation_normalizer.py"
        ).resolve(),
    )


def test_binds_same_job_scheduler_and_utility_sources(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "authority-source"

    created = _create_package(inputs, destination)
    replayed = verify_lammps_native_authority_source(
        destination,
        normalizer_path=Path(
            "src/ambit/controller_scheduler_operation_normalizer.py"
        ).resolve(),
    )

    assert created == replayed
    assert created["status"] == "authority-nonstream-sources-qualified"
    assert created["authority_coverage"] == "stream-normalization-pending"
    assert created["job_id"] == JOB_ID
    assert created["scheduler_operations"] == 2
    utility = decode_task_utility_measurement(
        (destination / "task-utility.json").read_bytes()
    )
    assert utility.task_result.value == "pass"
    assert utility.output_validated is True


def test_accepts_v04_invocation_preregistered_import(tmp_path: Path) -> None:
    inputs = _inputs(
        tmp_path,
        plan_schema=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    )

    created = _create_package(inputs, tmp_path / "v04-authority-source")

    assert created["verification"] == "pass"
    assert created["job_id"] == JOB_ID


def test_accepts_v06_command_set_import(tmp_path: Path) -> None:
    inputs = _inputs(
        tmp_path,
        plan_schema=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
    )

    created = _create_package(inputs, tmp_path / "v06-authority-source")

    assert created["verification"] == "pass"
    assert created["job_id"] == JOB_ID


def test_rejects_controller_for_a_different_job(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    journal = inputs["controller"] / "workflow-tool-journal.jsonl"
    journal.chmod(0o600)
    journal.write_bytes(journal.read_bytes().replace(b":14428", b":14429"))
    journal.chmod(0o400)

    with pytest.raises(LammpsNativeAuthoritySourceError):
        _create_package(inputs, tmp_path / "wrong-job")


def test_rejects_missing_query_and_failed_utility(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    inputs["scheduler_operations"] = (inputs["scheduler_operations"][0],)
    with pytest.raises(
        LammpsNativeAuthoritySourceError, match="scheduler operation set"
    ):
        _create_package(inputs, tmp_path / "missing-query")

    inputs = _inputs(tmp_path / "failed")
    inputs["restart"].write_bytes(b"1\n")
    with pytest.raises(LammpsNativeAuthoritySourceError, match="task utility"):
        _create_package(inputs, tmp_path / "failed-utility")
