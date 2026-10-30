from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.lammps_workflow_attempt_linux import (
    LammpsAttemptKind,
    LammpsAttemptPlanError,
    build_lammps_attempt_plan,
)


def test_builds_exact_source_bound_two_rank_attempt() -> None:
    plan = build_lammps_attempt_plan(
        run_id="lammps-run-001",
        attempt_kind=LammpsAttemptKind.INITIAL,
        ordinal=1,
        mpi_ranks=2,
        workspace=Path("/runs/lammps-run-001"),
        sbatch=Path("/usr/bin/sbatch"),
        srun=Path("/usr/bin/srun"),
        apptainer=Path("/usr/bin/apptainer"),
        shell=Path("/bin/sh"),
        sif=Path("/inputs/lammps.sif"),
        task_input=Path("/inputs/input.lammps"),
        restart_input=Path("/inputs/restart-validation.in"),
    )

    assert plan.attempt_directory == Path("/runs/lammps-run-001/attempts/attempt-1")
    assert plan.batch_script_path == plan.attempt_directory / "attempt.sbatch"
    assert plan.sbatch_argv[0] == "/usr/bin/sbatch"
    assert "--ntasks=2" in plan.sbatch_argv
    assert plan.sbatch_argv[-1] == str(plan.batch_script_path)
    assert b"--mpi=pmi2" in plan.batch_script
    assert b"--ntasks=2" in plan.batch_script
    assert b"/opt/ambit/lammps/bin/lmp" in plan.batch_script
    assert b"execution.returncode" in plan.batch_script
    assert b"restart-validation.returncode" in plan.batch_script
    assert b"exit 0\n" in plan.batch_script


def test_recovery_is_exactly_the_second_two_rank_attempt() -> None:
    plan = build_lammps_attempt_plan(
        run_id="lammps-run-001",
        attempt_kind=LammpsAttemptKind.RECOVERY,
        ordinal=2,
        mpi_ranks=2,
        workspace=Path("/runs/lammps-run-001"),
        sbatch=Path("/usr/bin/sbatch"),
        srun=Path("/usr/bin/srun"),
        apptainer=Path("/usr/bin/apptainer"),
        shell=Path("/bin/sh"),
        sif=Path("/inputs/lammps.sif"),
        task_input=Path("/inputs/input.lammps"),
        restart_input=Path("/inputs/restart-validation.in"),
    )
    assert plan.ordinal == 2
    assert plan.attempt_kind is LammpsAttemptKind.RECOVERY
    assert plan.mpi_ranks == 2


def test_measured_attempt_can_be_held_before_allocation() -> None:
    plan = build_lammps_attempt_plan(
        run_id="lammps-run-001",
        attempt_kind=LammpsAttemptKind.INITIAL,
        ordinal=1,
        mpi_ranks=2,
        workspace=Path("/runs/lammps-run-001"),
        sbatch=Path("/usr/bin/sbatch"),
        srun=Path("/usr/bin/srun"),
        apptainer=Path("/usr/bin/apptainer"),
        shell=Path("/bin/sh"),
        sif=Path("/inputs/lammps.sif"),
        task_input=Path("/inputs/input.lammps"),
        restart_input=Path("/inputs/restart-validation.in"),
        hold_submission=True,
    )

    assert "--hold" in plan.sbatch_argv


@pytest.mark.parametrize(
    ("kind", "ordinal", "ranks"),
    [
        (LammpsAttemptKind.INITIAL, 2, 2),
        (LammpsAttemptKind.RECOVERY, 1, 2),
        (LammpsAttemptKind.RECOVERY, 2, 1),
    ],
)
def test_rejects_attempt_role_or_topology_disagreement(kind, ordinal, ranks) -> None:
    with pytest.raises(LammpsAttemptPlanError):
        build_lammps_attempt_plan(
            run_id="lammps-run-001",
            attempt_kind=kind,
            ordinal=ordinal,
            mpi_ranks=ranks,
            workspace=Path("/runs/lammps-run-001"),
            sbatch=Path("/usr/bin/sbatch"),
            srun=Path("/usr/bin/srun"),
            apptainer=Path("/usr/bin/apptainer"),
            shell=Path("/bin/sh"),
            sif=Path("/inputs/lammps.sif"),
            task_input=Path("/inputs/input.lammps"),
            restart_input=Path("/inputs/restart-validation.in"),
        )


def test_rejects_noncanonical_or_cross_workspace_paths() -> None:
    with pytest.raises(LammpsAttemptPlanError, match="path"):
        build_lammps_attempt_plan(
            run_id="lammps-run-001",
            attempt_kind=LammpsAttemptKind.INITIAL,
            ordinal=1,
            mpi_ranks=2,
            workspace=Path("/runs/lammps-run-001/../other"),
            sbatch=Path("/usr/bin/sbatch"),
            srun=Path("/usr/bin/srun"),
            apptainer=Path("/usr/bin/apptainer"),
            shell=Path("/bin/sh"),
            sif=Path("/inputs/lammps.sif"),
            task_input=Path("/inputs/input.lammps"),
            restart_input=Path("/inputs/restart-validation.in"),
        )
