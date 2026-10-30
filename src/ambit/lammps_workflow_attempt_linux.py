"""Exact Slurm/Apptainer attempt plans for the LAMMPS pilot workflow."""

from __future__ import annotations

import enum
import re
import shlex
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


_RUN_ID = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_NODE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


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


@dataclass(frozen=True)
class LammpsAttemptPlan:
    run_id: str
    attempt_kind: LammpsAttemptKind
    ordinal: int
    mpi_ranks: int
    attempt_directory: Path
    batch_script_path: Path
    allocation_release_path: Path | None
    allocation_node: str | None
    batch_script: bytes
    sbatch_argv: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise LammpsAttemptPlanError("run_id is invalid")
        if not isinstance(self.attempt_kind, LammpsAttemptKind):
            raise LammpsAttemptPlanError("attempt kind is invalid")
        if self.ordinal not in {1, 2} or self.mpi_ranks not in {1, 2}:
            raise LammpsAttemptPlanError("attempt ordinal or rank count is invalid")
        _absolute(self.attempt_directory, "attempt directory")
        _absolute(self.batch_script_path, "batch script")
        if self.batch_script_path != self.attempt_directory / "attempt.sbatch":
            raise LammpsAttemptPlanError("batch script escapes attempt directory")
        if self.allocation_release_path is not None:
            _absolute(self.allocation_release_path, "allocation release")
        if self.allocation_node is not None and (
            not isinstance(self.allocation_node, str)
            or _NODE_NAME.fullmatch(self.allocation_node) is None
        ):
            raise LammpsAttemptPlanError("allocation node is invalid")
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
    mpi_ranks: int,
    workspace: Path,
    sbatch: Path,
    srun: Path,
    apptainer: Path,
    shell: Path,
    sif: Path,
    task_input: Path,
    restart_input: Path,
    hold_submission: bool = False,
    allocation_release: Path | None = None,
    sleep: Path | None = None,
    allocation_release_timeout_seconds: int = 300,
    allocation_node: str | None = None,
) -> LammpsAttemptPlan:
    """Build one immutable attempt without executing or writing anything."""

    if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
        raise LammpsAttemptPlanError("run_id is invalid")
    if not isinstance(attempt_kind, LammpsAttemptKind):
        raise LammpsAttemptPlanError("attempt kind is invalid")
    if not isinstance(hold_submission, bool):
        raise LammpsAttemptPlanError("submission hold is invalid")
    if allocation_node is not None and (
        not isinstance(allocation_node, str)
        or _NODE_NAME.fullmatch(allocation_node) is None
    ):
        raise LammpsAttemptPlanError("allocation node is invalid")
    if hold_submission and allocation_release is not None:
        raise LammpsAttemptPlanError(
            "submission hold and allocation release are mutually exclusive"
        )
    if allocation_release is None:
        if sleep is not None:
            raise LammpsAttemptPlanError("allocation release sleep is unexpected")
    else:
        allocation_release = _absolute(allocation_release, "allocation release")
        if sleep is None:
            raise LammpsAttemptPlanError("allocation release sleep is missing")
        sleep = _absolute(sleep, "sleep")
    if (
        isinstance(allocation_release_timeout_seconds, bool)
        or not isinstance(allocation_release_timeout_seconds, int)
        or allocation_release_timeout_seconds < 1
        or allocation_release_timeout_seconds > 3600
    ):
        raise LammpsAttemptPlanError("allocation release timeout is invalid")
    if attempt_kind is LammpsAttemptKind.INITIAL:
        if ordinal != 1 or mpi_ranks not in {1, 2}:
            raise LammpsAttemptPlanError("initial attempt topology is invalid")
    elif ordinal != 2 or mpi_ranks != 2:
        raise LammpsAttemptPlanError("recovery attempt must be ordinal two with two ranks")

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

    common = (
        str(srun),
        "--nodes=1",
        f"--ntasks={mpi_ranks}",
        f"--ntasks-per-node={mpi_ranks}",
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
    release_lines: tuple[str, ...] = ()
    if allocation_release is not None:
        assert sleep is not None
        release_lines = (
            "release_wait_seconds=0",
            f"while [ ! -f {shlex.quote(str(allocation_release))} ]; do",
            f"  if [ \"$release_wait_seconds\" -ge {allocation_release_timeout_seconds} ]; then",
            "    echo 'allocation release timed out' >&2",
            "    exit 75",
            "  fi",
            f"  {shlex.quote(str(sleep))} 1",
            "  release_wait_seconds=$((release_wait_seconds + 1))",
            "done",
        )
    lines = (
        f"#!{shell}",
        "set -u",
        *release_lines,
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
        *(("--hold",) if hold_submission else ()),
        f"--job-name=ambit-{run_id}-a{ordinal}",
        "--nodes=1",
        *((f"--nodelist={allocation_node}",) if allocation_node is not None else ()),
        f"--ntasks={mpi_ranks}",
        f"--ntasks-per-node={mpi_ranks}",
        "--cpus-per-task=1",
        "--mem=1024M",
        "--time=00:05:00",
        f"--chdir={attempt}",
        f"--output={attempt / 'batch.stdout'}",
        f"--error={attempt / 'batch.stderr'}",
        str(script_path),
    )
    return LammpsAttemptPlan(
        run_id=run_id,
        attempt_kind=attempt_kind,
        ordinal=ordinal,
        mpi_ranks=mpi_ranks,
        attempt_directory=attempt,
        batch_script_path=script_path,
        allocation_release_path=allocation_release,
        allocation_node=allocation_node,
        batch_script=batch_script,
        sbatch_argv=sbatch_argv,
    )
