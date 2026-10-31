"""Exact Slurm/Apptainer attempt plans for the LAMMPS pilot workflow."""

from __future__ import annotations

import enum
import re
import shlex
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


_RUN_ID = re.compile(r"^[a-z][a-z0-9_.:-]*$")


class LammpsAttemptPlanError(ValueError):
    """Raised when an attempt plan escapes the frozen task boundary."""


class LammpsAttemptKind(str, enum.Enum):
    INITIAL = "initial"
    RECOVERY = "recovery"


def _absolute(path: Path, field: str) -> Path:
    if not isinstance(path, Path):
        raise LammpsAttemptPlanError(f"{field} path is invalid")
    text = path.as_posix()
    pure = PurePosixPath(text)
    if not pure.is_absolute() or ".." in pure.parts or pure.as_posix() != text:
        raise LammpsAttemptPlanError(f"{field} path is invalid")
    return path


def _quote(values: tuple[str, ...]) -> str:
    return " ".join(shlex.quote(value) for value in values)


def _slurm_duration(seconds: int) -> str:
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, int)
        or seconds < 60
        or seconds % 60 != 0
    ):
        raise LammpsAttemptPlanError("time limit is invalid")
    days, remainder = divmod(seconds, 24 * 60 * 60)
    hours, remainder = divmod(remainder, 60 * 60)
    minutes, seconds = divmod(remainder, 60)
    assert seconds == 0
    clock = f"{hours:02d}:{minutes:02d}:00"
    return f"{days}-{clock}" if days else clock


@dataclass(frozen=True)
class LammpsAttemptPlan:
    run_id: str
    attempt_kind: LammpsAttemptKind
    ordinal: int
    nodes: int
    mpi_ranks: int
    ranks_per_node: int
    time_limit_seconds: int
    attempt_directory: Path
    batch_script_path: Path
    batch_script: bytes
    sbatch_argv: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise LammpsAttemptPlanError("run_id is invalid")
        if not isinstance(self.attempt_kind, LammpsAttemptKind):
            raise LammpsAttemptPlanError("attempt kind is invalid")
        if (
            self.ordinal not in {1, 2}
            or isinstance(self.nodes, bool)
            or not isinstance(self.nodes, int)
            or self.nodes < 1
            or isinstance(self.mpi_ranks, bool)
            or not isinstance(self.mpi_ranks, int)
            or self.mpi_ranks < self.nodes
            or self.mpi_ranks % self.nodes != 0
            or self.ranks_per_node != self.mpi_ranks // self.nodes
            or isinstance(self.time_limit_seconds, bool)
            or not isinstance(self.time_limit_seconds, int)
            or self.time_limit_seconds < 1
        ):
            raise LammpsAttemptPlanError("attempt ordinal or rank count is invalid")
        _absolute(self.attempt_directory, "attempt directory")
        _absolute(self.batch_script_path, "batch script")
        if self.batch_script_path != self.attempt_directory / "attempt.sbatch":
            raise LammpsAttemptPlanError("batch script escapes attempt directory")
        if not isinstance(self.batch_script, bytes) or not self.batch_script.endswith(b"\n"):
            raise LammpsAttemptPlanError("batch script bytes are invalid")
        if (
            not isinstance(self.sbatch_argv, tuple)
            or not self.sbatch_argv
            or self.sbatch_argv[-1] != str(self.batch_script_path)
        ):
            raise LammpsAttemptPlanError("sbatch argv is invalid")


def build_lammps_attempt_plan(
    *,
    run_id: str,
    attempt_kind: LammpsAttemptKind,
    ordinal: int,
    nodes: int,
    mpi_ranks: int,
    time_limit_seconds: int,
    workspace: Path,
    sbatch: Path,
    srun: Path,
    apptainer: Path,
    shell: Path,
    sif: Path,
    task_input: Path,
    restart_input: Path,
) -> LammpsAttemptPlan:
    """Build one immutable attempt without executing or writing anything."""

    if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
        raise LammpsAttemptPlanError("run_id is invalid")
    if not isinstance(attempt_kind, LammpsAttemptKind):
        raise LammpsAttemptPlanError("attempt kind is invalid")
    if (
        isinstance(nodes, bool)
        or not isinstance(nodes, int)
        or nodes < 1
        or isinstance(mpi_ranks, bool)
        or not isinstance(mpi_ranks, int)
        or mpi_ranks < nodes
        or mpi_ranks % nodes != 0
    ):
        raise LammpsAttemptPlanError("requested topology is invalid")
    slurm_time_limit = _slurm_duration(time_limit_seconds)
    if attempt_kind is LammpsAttemptKind.INITIAL:
        if ordinal != 1:
            raise LammpsAttemptPlanError("initial attempt topology is invalid")
    elif ordinal != 2:
        raise LammpsAttemptPlanError("recovery attempt must be ordinal two")

    workspace = _absolute(workspace, "workspace")
    sbatch = _absolute(sbatch, "sbatch")
    srun = _absolute(srun, "srun")
    apptainer = _absolute(apptainer, "apptainer")
    shell = _absolute(shell, "shell")
    sif = _absolute(sif, "SIF")
    task_input = _absolute(task_input, "task input")
    restart_input = _absolute(restart_input, "restart input")
    attempt = workspace / "attempts" / f"attempt-{ordinal}"
    script_path = attempt / "attempt.sbatch"
    ranks_per_node = mpi_ranks // nodes

    common = (
        str(srun),
        f"--nodes={nodes}",
        f"--ntasks={mpi_ranks}",
        f"--ntasks-per-node={ranks_per_node}",
        "--cpus-per-task=1",
        "--cpu-bind=cores",
        "--mpi=pmi2",
        str(apptainer),
        "exec",
        "--bind",
        f"{task_input}:/ambit/input/input.lammps:ro",
        "--bind",
        f"{restart_input}:/ambit/input/restart-validation.in:ro",
        "--bind",
        f"{attempt}:/ambit/output",
        "--pwd",
        "/ambit/output",
        str(sif),
        "/opt/ambit/lammps/bin/lmp",
    )
    execution = (
        *common,
        "-in",
        "/ambit/input/input.lammps",
        "-log",
        "/ambit/output/log.lammps",
    )
    restart = (
        *common,
        "-in",
        "/ambit/input/restart-validation.in",
        "-log",
        "/ambit/output/restart-validation.log",
    )
    lines = (
        f"#!{shell}",
        "set -u",
        f"cd {shlex.quote(str(attempt))}",
        "set +e",
        f"{_quote(execution)} > task.stdout 2> task.stderr",
        "execution_rc=$?",
        "printf '%s\\n' \"$execution_rc\" > execution.returncode",
        "restart_rc=125",
        "if [ \"$execution_rc\" -eq 0 ]; then",
        f"  {_quote(restart)} > restart-validation.stdout 2> restart-validation.stderr",
        "  restart_rc=$?",
        "else",
        "  : > restart-validation.stdout",
        "  : > restart-validation.stderr",
        "fi",
        "printf '%s\\n' \"$restart_rc\" > restart-validation.returncode",
        "exit 0",
    )
    batch_script = ("\n".join(lines) + "\n").encode("utf-8")
    sbatch_argv = (
        str(sbatch),
        "--parsable",
        f"--ambit-run-id={run_id}",
        f"--ambit-attempt={ordinal}",
        f"--job-name=ambit-{run_id}-a{ordinal}",
        f"--nodes={nodes}",
        f"--ntasks={mpi_ranks}",
        f"--ntasks-per-node={ranks_per_node}",
        "--cpus-per-task=1",
        "--mem=1024M",
        f"--time={slurm_time_limit}",
        f"--chdir={attempt}",
        f"--output={attempt / 'batch.stdout'}",
        f"--error={attempt / 'batch.stderr'}",
        str(script_path),
    )
    return LammpsAttemptPlan(
        run_id=run_id,
        attempt_kind=attempt_kind,
        ordinal=ordinal,
        nodes=nodes,
        mpi_ranks=mpi_ranks,
        ranks_per_node=ranks_per_node,
        time_limit_seconds=time_limit_seconds,
        attempt_directory=attempt,
        batch_script_path=script_path,
        batch_script=batch_script,
        sbatch_argv=sbatch_argv,
    )
