"""Exact Slurm/Apptainer attempt plans for the LAMMPS pilot workflow."""

from __future__ import annotations

import enum
import re
import shlex
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
import hashlib

from .schemas.workflow_launch_request import PREPARED_WORKER_ROOT, WorkflowApplication, WorkflowScriptReference
from .workflow_command_execution import CommandEnvironment, ReadOnlyCommandFile
from .workflow_script_submission import step_shared_mpi_argv, step_shared_mpi_command, validate_script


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
    script: WorkflowScriptReference | None = None
    script_payload: bytes | None = None
    command_environment: CommandEnvironment | None = None
    submission_index: int = 1
    request_sequence: int | None = None
    legacy_native_selector: bool = False
    count_limits_disabled: bool = False
    application: WorkflowApplication | None = None

    def __post_init__(self) -> None:
        if type(self.count_limits_disabled) is not bool:
            raise LammpsAttemptPlanError('attempt count policy is invalid')
        if type(self.legacy_native_selector) is not bool or (self.legacy_native_selector and self.script is not None):
            raise LammpsAttemptPlanError('legacy selectors are only valid for retained fixed plans')
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise LammpsAttemptPlanError("run_id is invalid")
        if not isinstance(self.attempt_kind, LammpsAttemptKind):
            raise LammpsAttemptPlanError("attempt kind is invalid")
        if (
            (type(self.ordinal) is not int or self.ordinal < 1
             or (not self.count_limits_disabled and self.ordinal not in {1, 2}))
            or type(self.submission_index) is not int or self.submission_index < 1
            or (self.request_sequence is not None and
                (type(self.request_sequence) is not int or self.request_sequence < 1))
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
        if self.attempt_directory.name != f'attempt-{self.submission_index}':
            raise LammpsAttemptPlanError('attempt directory disagrees with submission index')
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
        if self.script is None:
            if self.script_payload is not None:
                raise LammpsAttemptPlanError('script execution inputs require a script reference')
        elif (not isinstance(self.script, WorkflowScriptReference)
              or not isinstance(self.script_payload, bytes)
              or not isinstance(self.command_environment, CommandEnvironment)
              or self.command_environment.run_id != self.run_id
              or hashlib.sha256(self.script_payload).hexdigest() != self.script.sha256):
            raise LammpsAttemptPlanError('authored script plan disagrees')
        else:
            validate_script(self.script_payload)
        if not isinstance(self.command_environment, CommandEnvironment) or self.command_environment.run_id != self.run_id:
            raise LammpsAttemptPlanError('worker execution environment is required')
        if self.application is not None and (self.script is not None or self.legacy_native_selector
                                             or not isinstance(self.application, WorkflowApplication)):
            raise LammpsAttemptPlanError('application must be distinct from a legacy attempt')

    @property
    def prepared_directory(self) -> Path:
        return self.attempt_directory / "prepared"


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
    script: WorkflowScriptReference | None = None,
    script_payload: bytes | None = None,
    command_environment: CommandEnvironment | None = None,
    excluded_nodes: tuple[str, ...] = (),
    step_shm_root: Path = Path('/dev/shm'),
    submission_index: int | None = None,
    request_sequence: int | None = None,
    _legacy_native_selector: bool = False,
    count_limits_disabled: bool = False,
    application: WorkflowApplication | None = None,
) -> LammpsAttemptPlan:
    """Build one immutable attempt without executing or writing anything."""

    if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
        raise LammpsAttemptPlanError("run_id is invalid")
    if (not isinstance(excluded_nodes, tuple)
            or any(not isinstance(node, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', node) is None for node in excluded_nodes)
            or tuple(sorted(set(excluded_nodes))) != excluded_nodes):
        raise LammpsAttemptPlanError('excluded nodes must be unique ordered literal hostnames')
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
    elif (type(ordinal) is not int or ordinal < 2
          or (not count_limits_disabled and ordinal != 2)):
        raise LammpsAttemptPlanError("recovery attempt must be ordinal two")

    workspace = _absolute(workspace, "workspace")
    sbatch = _absolute(sbatch, "sbatch")
    srun = _absolute(srun, "srun")
    apptainer = _absolute(apptainer, "apptainer")
    shell = _absolute(shell, "shell")
    sif = _absolute(sif, "SIF")
    task_input = _absolute(task_input, "task input")
    restart_input = _absolute(restart_input, "restart input")
    submission_index = ordinal if submission_index is None else submission_index
    if type(submission_index) is not int or submission_index < 1:
        raise LammpsAttemptPlanError('submission index is invalid')
    attempt = workspace / "attempts" / f"attempt-{submission_index}"
    script_path = attempt / "attempt.sbatch"
    ranks_per_node = mpi_ranks // nodes
    if script is not None:
        if (not isinstance(command_environment, CommandEnvironment) or command_environment.run_id != run_id
                or command_environment.runtime != apptainer or command_environment.image != sif
                or script_payload is None or hashlib.sha256(script_payload).hexdigest() != script.sha256):
            raise LammpsAttemptPlanError('authored script environment or bytes disagree')
        validate_script(script_payload)
    elif script_payload is not None:
        raise LammpsAttemptPlanError('script execution inputs require an explicit script request')
    if (not isinstance(command_environment, CommandEnvironment) or command_environment.run_id != run_id
            or command_environment.runtime != apptainer or command_environment.image != sif):
        raise LammpsAttemptPlanError('worker execution environment disagrees')
    def scientific_mount(source: Path, prefix: str) -> str:
        matches = [item.destination for item in command_environment.read_only_files
                   if item.source == source and item.destination.startswith(prefix)]
        if len(matches) != 1:
            raise LammpsAttemptPlanError('worker scientific mount is ambiguous or missing')
        return matches[0]
    input_mount = scientific_mount(task_input, '/inputs/')
    checker_mount = scientific_mount(restart_input, '/checker/')
    output = attempt / 'work'

    common = (
        str(srun),
        f"--nodes={nodes}",
        f"--ntasks={mpi_ranks}",
        f"--ntasks-per-node={ranks_per_node}",
        "--cpus-per-task=1",
        "--cpu-bind=cores",
        "--mpi=pmi2",
    )
    task_program = script_payload if script is not None else (
        'exec ' + _quote(('/opt/ambit/lammps/bin/lmp', '-in', input_mount,
                          '-log', '/work/log.lammps')) + '\n').encode()
    checker_program = ('exec ' + _quote(('/opt/ambit/lammps/bin/lmp', '-in', checker_mount,
                                        '-log', '/work/restart-validation.log')) + '\n').encode()
    def contained_launch(payload: bytes) -> str:
        rank_command = step_shared_mpi_command(command_environment, payload,
            work=output, scratch=attempt / 'scratch', ranks_per_node=ranks_per_node,
            shm_root=step_shm_root)
        return _quote((*common, '--export=NONE', str(shell), '-c', rank_command, 'ambit-rank')) + ' "$step_nonce"'
    if application is None:
        execution_command = contained_launch(task_program)
    else:
        if script is not None or not isinstance(application, WorkflowApplication):
            raise LammpsAttemptPlanError('application and script are exclusive')
        prepared_mounts = tuple(
            ReadOnlyCommandFile(attempt / "prepared" / item.relative_path, item.sha256,
                                f"{PREPARED_WORKER_ROOT}/{item.relative_path}")
            for item in application.files
        )
        worker = replace(command_environment, read_only_files=(*command_environment.read_only_files, *prepared_mounts))
        rank_command = step_shared_mpi_argv(worker, application.argv, work=output,
            scratch=attempt / 'scratch', ranks_per_node=ranks_per_node, shm_root=step_shm_root)
        execution_command = _quote((*common, '--export=NONE', str(shell), '-c', rank_command, 'ambit-rank')) + ' "$step_nonce"'
    restart_command = contained_launch(checker_program)
    def output_path(name: str) -> str:
        return shlex.quote(str(output / name))
    lines = (
        f"#!{shell}",
        "set -u",
        f"cd {shlex.quote(str(attempt))}",
        "set +e",
        "IFS= read -r step_nonce < /proc/sys/kernel/random/uuid || exit 71",
        "[ \"${#step_nonce}\" -eq 36 ] || exit 71",
        f"{execution_command} > {output_path('task.stdout')} 2> {output_path('task.stderr')}",
        "execution_rc=$?",
        "printf '%s\\n' \"$execution_rc\" > execution.returncode",
        "restart_rc=125",
        "if [ \"$execution_rc\" -eq 0 ]; then",
        "  IFS= read -r step_nonce < /proc/sys/kernel/random/uuid || exit 71",
        "  [ \"${#step_nonce}\" -eq 36 ] || exit 71",
        f"  {restart_command} > {output_path('restart-validation.stdout')} 2> {output_path('restart-validation.stderr')}",
        "  restart_rc=$?",
        "else",
        f"  : > {output_path('restart-validation.stdout')}",
        f"  : > {output_path('restart-validation.stderr')}",
        "fi",
        "printf '%s\\n' \"$restart_rc\" > restart-validation.returncode",
        "exit 0",
    )
    batch_script = ("\n".join(lines) + "\n").encode("utf-8")
    sbatch_argv = (
        str(sbatch),
        "--parsable",
        *((f"--exclude={','.join(excluded_nodes)}",) if excluded_nodes else ()),
        *((f"--ambit-run-id={run_id}", f"--ambit-attempt={ordinal}") if _legacy_native_selector else ()),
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
        script=script,
        script_payload=script_payload,
        command_environment=command_environment,
        submission_index=submission_index,
        request_sequence=request_sequence,
        legacy_native_selector=_legacy_native_selector,
        count_limits_disabled=count_limits_disabled,
        application=application,
    )
