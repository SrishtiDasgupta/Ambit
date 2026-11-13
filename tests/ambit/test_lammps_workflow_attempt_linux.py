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
        nodes=1,
        mpi_ranks=2,
        time_limit_seconds=300,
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
    assert plan.time_limit_seconds == 300
    assert "--ntasks=2" in plan.sbatch_argv
    assert "--hold" not in plan.sbatch_argv
    assert "--ambit-run-id=lammps-run-001" in plan.sbatch_argv
    assert "--ambit-attempt=1" in plan.sbatch_argv
    assert not any("token" in value for value in plan.sbatch_argv)
    assert not any(value.startswith("--nodelist=") for value in plan.sbatch_argv)
    assert plan.sbatch_argv[-1] == str(plan.batch_script_path)
    assert b"--mpi=pmi2" in plan.batch_script
    assert b"--ntasks=2" in plan.batch_script
    assert b"/opt/ambit/lammps/bin/lmp" in plan.batch_script
    assert b"--containall" not in plan.batch_script
    assert b"--scratch /dev/shm" not in plan.batch_script
    assert b"/proc/sys/kernel/random/uuid" not in plan.batch_script
    assert b"execution.returncode" in plan.batch_script
    assert b"restart-validation.returncode" in plan.batch_script
    assert b"exit 0\n" in plan.batch_script


def test_recovery_is_exactly_the_second_two_rank_attempt() -> None:
    plan = build_lammps_attempt_plan(
        run_id="lammps-run-001",
        attempt_kind=LammpsAttemptKind.RECOVERY,
        ordinal=2,
        nodes=1,
        mpi_ranks=2,
        time_limit_seconds=300,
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


def test_multi_node_attempt_leaves_placement_to_slurm() -> None:
    plan = build_lammps_attempt_plan(
        run_id="lammps-run-001",
        attempt_kind=LammpsAttemptKind.INITIAL,
        ordinal=1,
        nodes=4,
        mpi_ranks=8,
        time_limit_seconds=300,
        workspace=Path("/runs/lammps-run-001"),
        sbatch=Path("/usr/bin/sbatch"),
        srun=Path("/usr/bin/srun"),
        apptainer=Path("/usr/bin/apptainer"),
        shell=Path("/bin/sh"),
        sif=Path("/inputs/lammps.sif"),
        task_input=Path("/inputs/input.lammps"),
        restart_input=Path("/inputs/restart-validation.in"),
    )

    assert "--hold" not in plan.sbatch_argv
    assert "--ambit-run-id=lammps-run-001" in plan.sbatch_argv
    assert "--ambit-attempt=1" in plan.sbatch_argv
    assert "--nodes=4" in plan.sbatch_argv
    assert "--ntasks=8" in plan.sbatch_argv
    assert "--ntasks-per-node=2" in plan.sbatch_argv
    assert b"sleep" not in plan.batch_script
    assert b"release" not in plan.batch_script
    assert not any(value.startswith("--nodelist=") for value in plan.sbatch_argv)


def test_uses_the_profile_bound_multi_day_slurm_deadline() -> None:
    plan = build_lammps_attempt_plan(
        run_id="lammps-run-001",
        attempt_kind=LammpsAttemptKind.INITIAL,
        ordinal=1,
        nodes=4,
        mpi_ranks=8,
        time_limit_seconds=2 * 24 * 60 * 60,
        workspace=Path("/runs/lammps-run-001"),
        sbatch=Path("/usr/bin/sbatch"),
        srun=Path("/usr/bin/srun"),
        apptainer=Path("/usr/bin/apptainer"),
        shell=Path("/bin/sh"),
        sif=Path("/inputs/lammps.sif"),
        task_input=Path("/inputs/input.lammps"),
        restart_input=Path("/inputs/restart-validation.in"),
    )

    assert "--time=2-00:00:00" in plan.sbatch_argv
    assert "--time=00:05:00" not in plan.sbatch_argv


def test_rejects_a_subminute_scheduler_deadline() -> None:
    with pytest.raises(LammpsAttemptPlanError, match="time limit"):
        build_lammps_attempt_plan(
            run_id="lammps-run-001",
            attempt_kind=LammpsAttemptKind.INITIAL,
            ordinal=1,
            nodes=4,
            mpi_ranks=8,
            time_limit_seconds=301,
            workspace=Path("/runs/lammps-run-001"),
            sbatch=Path("/usr/bin/sbatch"),
            srun=Path("/usr/bin/srun"),
            apptainer=Path("/usr/bin/apptainer"),
            shell=Path("/bin/sh"),
            sif=Path("/inputs/lammps.sif"),
            task_input=Path("/inputs/input.lammps"),
            restart_input=Path("/inputs/restart-validation.in"),
        )


@pytest.mark.parametrize(
    ("kind", "ordinal", "ranks"),
    [
        (LammpsAttemptKind.INITIAL, 2, 2),
        (LammpsAttemptKind.RECOVERY, 1, 2),
    ],
)
def test_rejects_attempt_role_or_topology_disagreement(kind, ordinal, ranks) -> None:
    with pytest.raises(LammpsAttemptPlanError):
        build_lammps_attempt_plan(
            run_id="lammps-run-001",
            attempt_kind=kind,
            ordinal=ordinal,
            nodes=1,
            mpi_ranks=ranks,
            time_limit_seconds=300,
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
            nodes=1,
            mpi_ranks=2,
            time_limit_seconds=300,
            workspace=Path("/runs/lammps-run-001/../other"),
            sbatch=Path("/usr/bin/sbatch"),
            srun=Path("/usr/bin/srun"),
            apptainer=Path("/usr/bin/apptainer"),
            shell=Path("/bin/sh"),
            sif=Path("/inputs/lammps.sif"),
            task_input=Path("/inputs/input.lammps"),
            restart_input=Path("/inputs/restart-validation.in"),
        )


def test_rejects_nonintegral_multi_node_topology() -> None:
    with pytest.raises(LammpsAttemptPlanError, match="topology"):
        build_lammps_attempt_plan(
            run_id="lammps-run-001",
            attempt_kind=LammpsAttemptKind.INITIAL,
            ordinal=1,
            nodes=3,
            mpi_ranks=8,
            time_limit_seconds=300,
            workspace=Path("/runs/lammps-run-001"),
            sbatch=Path("/usr/bin/sbatch"),
            srun=Path("/usr/bin/srun"),
            apptainer=Path("/usr/bin/apptainer"),
            shell=Path("/bin/sh"),
            sif=Path("/inputs/lammps.sif"),
            task_input=Path("/inputs/input.lammps"),
            restart_input=Path("/inputs/restart-validation.in"),
        )
