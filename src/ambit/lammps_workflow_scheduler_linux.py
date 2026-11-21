"""Run-bound Slurm adapter for the LAMMPS workflow harness."""

from __future__ import annotations

import hashlib
import base64
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol

from .schemas.workflow_launch_request import (
    PREPARED_WORKER_ROOT, WorkflowApplication, WorkflowLaunchRequest, WorkflowScriptReference,
)
from .workflow_command_execution import CommandEnvironment, ReadOnlyCommandFile
from .workflow_script_submission import MAX_PREPARED_BYTES, snapshot_prepared_file, snapshot_script
from .controller_scheduler_operation_linux import (
    ControllerSchedulerOperationResult,
    execute_controller_scheduler_operation,
)
from .lammps_workflow_attempt_linux import (
    LammpsAttemptKind,
    LammpsAttemptPlan,
    build_lammps_attempt_plan,
)
from .lammps_workflow_harness import LammpsBackendOutcome
from .lammps_workflow_protocol import (
    ATTEMPT_DIAGNOSTICS_SCHEMA,
    AUTHORED_SCRIPT_CONTRACT,
    AUTHORED_SCRIPT_REQUIRED,
    APPLICATION_LAUNCH_REQUIRED,
    APPLICATION_LAUNCH_UNAVAILABLE,
    PREPARED_APPLICATION_CONTRACT,
    PREPARED_APPLICATION_CONTRACTS,
    LAMMPS_TASK_ID,
    lammps_workflow_tool_contract,
    lammps_workflow_tool_contract_for_pin,
)
from .schemas.workflow_tool_protocol import WorkflowToolName
from .schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from .schemas.operation_records import DecisionSourceType
from .storage.json_controller_scheduler_operation import (
    encode_controller_scheduler_operation, decode_controller_scheduler_operation,
)
from .schemas.workflow_runtime_facts import WorkflowRuntimeFacts


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ACTIVE_STATES = frozenset({"CONFIGURING", "PENDING", "RUNNING", "COMPLETING"})
_SUCCESS_STATES = frozenset({"COMPLETED"})
_FAILURE_STATES = frozenset(
    {
        "BOOT_FAIL",
        "CANCELLED",
        "DEADLINE",
        "FAILED",
        "NODE_FAIL",
        "OUT_OF_MEMORY",
        "PREEMPTED",
        "REVOKED",
        "TIMEOUT",
    }
)
_MAX_SOURCE_BYTES = 1024 * 1024 * 1024
LAMMPS_WORKFLOW_ATTEMPT_PLAN_SCHEMA_V05 = "ambit.lammps-workflow-attempt-plan/v0.5"
LAMMPS_WORKFLOW_PASSIVE_ATTEMPT_PLAN_SCHEMA = "ambit.lammps-workflow-attempt-plan/v0.7"
LAMMPS_WORKFLOW_AUTHORED_ATTEMPT_PLAN_SCHEMA = "ambit.lammps-workflow-attempt-plan/v0.6"
LAMMPS_WORKFLOW_TIME_BOUNDED_ATTEMPT_PLAN_SCHEMA = "ambit.lammps-workflow-attempt-plan/v0.8"
LAMMPS_WORKFLOW_PREPARED_ATTEMPT_PLAN_SCHEMA = "ambit.lammps-workflow-attempt-plan/v0.9"
LAMMPS_WORKFLOW_SCHEDULER_BINDING_SCHEMA_V01 = (
    "ambit.lammps-workflow-scheduler-binding/v0.1"
)


class LammpsWorkflowSchedulerLinuxError(RuntimeError):
    """Raised when a scheduler action escapes its frozen run boundary."""


def _submission_request_limit() -> int:
    return next(admission.occurrence_limit for admission in lammps_workflow_tool_contract().tools
                if admission.tool is WorkflowToolName.SUBMIT_ATTEMPT)


def _time_bounded_testing(facts: WorkflowRuntimeFacts) -> bool:
    return lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256).action_limit is None


class _SchedulerReceipt(Protocol):
    observation: object
    command_stdout: bytes
    command_stderr: bytes


SchedulerGateway = Callable[..., ControllerSchedulerOperationResult]
def _absolute(path: Path, field: str) -> None:
    if not isinstance(path, Path):
        raise LammpsWorkflowSchedulerLinuxError(f"{field} path is invalid")
    text = path.as_posix()
    pure = PurePosixPath(text)
    if not pure.is_absolute() or ".." in pure.parts or pure.as_posix() != text:
        raise LammpsWorkflowSchedulerLinuxError(f"{field} path is invalid")


def _digest(value: str, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise LammpsWorkflowSchedulerLinuxError(f"{field} digest is invalid")


@dataclass(frozen=True)
class LammpsWorkflowSchedulerLinuxConfiguration:
    """Exact commands and immutable inputs admitted for one scheduler backend."""

    scheduler_cluster: str
    sbatch_path: Path
    sbatch_sha256: str
    scontrol_path: Path
    scontrol_sha256: str
    scancel_path: Path
    scancel_sha256: str
    srun_path: Path
    srun_sha256: str
    apptainer_path: Path
    apptainer_sha256: str
    shell_path: Path
    shell_sha256: str
    sif_path: Path
    sif_sha256: str
    task_input_path: Path
    task_input_sha256: str
    restart_input_path: Path
    restart_input_sha256: str
    normalizer_path: Path
    normalizer_sha256: str
    decision_source_type: DecisionSourceType = DecisionSourceType.DETERMINISTIC_RULE
    decision_source_identity: str = "lammps-bounded-controller:0.1"
    command_timeout_seconds: int = 30
    excluded_nodes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (not isinstance(self.excluded_nodes, tuple)
                or any(not isinstance(node, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', node) is None for node in self.excluded_nodes)
                or tuple(sorted(set(self.excluded_nodes))) != self.excluded_nodes):
            raise LammpsWorkflowSchedulerLinuxError('excluded nodes must be unique ordered literal hostnames')
        if (
            not isinstance(self.scheduler_cluster, str)
            or not self.scheduler_cluster
            or not self.scheduler_cluster.isascii()
        ):
            raise LammpsWorkflowSchedulerLinuxError("scheduler cluster is invalid")
        if not isinstance(self.decision_source_type, DecisionSourceType):
            raise LammpsWorkflowSchedulerLinuxError("decision source type is invalid")
        if (
            not isinstance(self.decision_source_identity, str)
            or not self.decision_source_identity
        ):
            raise LammpsWorkflowSchedulerLinuxError(
                "decision source identity is invalid"
            )
        if (
            isinstance(self.command_timeout_seconds, bool)
            or not isinstance(self.command_timeout_seconds, int)
            or self.command_timeout_seconds < 1
        ):
            raise LammpsWorkflowSchedulerLinuxError("command timeout is invalid")
        for field in (
            "sbatch",
            "scontrol",
            "scancel",
            "srun",
            "apptainer",
            "shell",
            "sif",
            "task_input",
            "restart_input",
            "normalizer",
        ):
            _absolute(getattr(self, f"{field}_path"), field)
            _digest(getattr(self, f"{field}_sha256"), field)


def _regular(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise LammpsWorkflowSchedulerLinuxError(
            f"{field} source is unavailable or unsafe"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or not 0 < before.st_size <= _MAX_SOURCE_BYTES
        ):
            raise LammpsWorkflowSchedulerLinuxError(
                f"{field} source is unavailable or unsafe"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsWorkflowSchedulerLinuxError(f"{field} source changed while read")
    return payload


def _write_once(path: Path, payload: bytes, mode: int) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        mode,
    )
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _canonical(document: object) -> bytes:
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _attempt_plan_payload(
    plan: LammpsAttemptPlan,
    configuration: LammpsWorkflowSchedulerLinuxConfiguration,
) -> bytes:
    return _canonical(
        {
            "schema_version": (LAMMPS_WORKFLOW_PREPARED_ATTEMPT_PLAN_SCHEMA if plan.application is not None
                               else LAMMPS_WORKFLOW_TIME_BOUNDED_ATTEMPT_PLAN_SCHEMA if plan.count_limits_disabled
                               else LAMMPS_WORKFLOW_AUTHORED_ATTEMPT_PLAN_SCHEMA if plan.script is not None
                               else LAMMPS_WORKFLOW_ATTEMPT_PLAN_SCHEMA_V05 if plan.legacy_native_selector
                               else LAMMPS_WORKFLOW_PASSIVE_ATTEMPT_PLAN_SCHEMA),
            **({'count_policy': 'time-bounded-v0.1'} if plan.count_limits_disabled else {}),
            'command_environment': plan.command_environment.as_document(),
            'execution_boundary': 'declared-contained-mpi-environment',
            'worker_data_directory': str(plan.attempt_directory / 'work'),
            **({'script': plan.script.as_document(),
                'script_snapshot': str(plan.attempt_directory / 'operational-script.sh'),
                'execution_policy': 'one-posix-script-per-rank-explicit-retry',
                'checker_policy': 'frozen-restart-validation-after-success'} if plan.script is not None else {}),
            **({'application': plan.application.as_document(),
                'prepared_directory': str(plan.prepared_directory),
                'execution_policy': 'direct-mpi-argv-and-prepared-inputs'} if plan.application is not None else {}),
            "run_id": plan.run_id,
            "attempt_kind": plan.attempt_kind.value,
            "ordinal": plan.ordinal,
            "submission_index": plan.submission_index,
            "request_sequence": plan.request_sequence,
            "nodes": plan.nodes,
            "mpi_ranks": plan.mpi_ranks,
            "ranks_per_node": plan.ranks_per_node,
            "time_limit_seconds": plan.time_limit_seconds,
            "attempt_directory": str(plan.attempt_directory),
            "batch_script_path": str(plan.batch_script_path),
            "batch_script_sha256": hashlib.sha256(plan.batch_script).hexdigest(),
            "submission_state": "ordinary-slurm-submission",
            "placement_policy": "scheduler-selected",
            "sbatch_argv": list(plan.sbatch_argv),
            "sources": {
                field: {
                    "path": str(getattr(configuration, f"{field}_path")),
                    "sha256": getattr(configuration, f"{field}_sha256"),
                }
                for field in (
                    "apptainer",
                    "restart_input",
                    "shell",
                    "sif",
                    "srun",
                    "task_input",
                )
            },
        }
    )


def _accepted_submission_payload(plan: LammpsAttemptPlan, job_id: int, stdout: bytes) -> bytes:
    if plan.application is None:
        return stdout
    return _canonical({
        "job_id": job_id,
        "application_argv": list(plan.application.argv),
        "staged_files": [{"authoring_path": item.path, "worker_path": f"{PREPARED_WORKER_ROOT}/{item.relative_path}",
                          "sha256": item.sha256} for item in plan.application.files],
    })


def _submission_result_payload(plan: LammpsAttemptPlan,
                               configuration: LammpsWorkflowSchedulerLinuxConfiguration,
                               observation, stdout: bytes, stderr: bytes) -> bytes:
    return _canonical({'schema_version': 'ambit.workflow-submission-result/v0.1',
        'attempt_plan_sha256': hashlib.sha256(_attempt_plan_payload(plan, configuration)).hexdigest(),
        'observation': json.loads(encode_controller_scheduler_operation(observation)),
        'stdout_base64': base64.b64encode(stdout).decode('ascii'),
        'stderr_base64': base64.b64encode(stderr).decode('ascii')})


def _rejected_submission(observation) -> bool:
    return (observation.outcome is ControllerSchedulerOperationOutcome.FAILED
            and observation.exit_code is not None and observation.exit_code > 0
            and observation.stdout_size_bytes == 0 and observation.claimed_submitted_job_id is None)


def _scheduler_binding_payload(
    plan: LammpsAttemptPlan,
    job_id: int,
    configuration: LammpsWorkflowSchedulerLinuxConfiguration,
) -> bytes:
    return _canonical(
        {
            "schema_version": LAMMPS_WORKFLOW_SCHEDULER_BINDING_SCHEMA_V01,
            "run_id": plan.run_id,
            "attempt_ordinal": plan.ordinal,
            "cluster_name": configuration.scheduler_cluster,
            "job_id": job_id,
            "attempt_plan_sha256": hashlib.sha256(
                _attempt_plan_payload(plan, configuration)
            ).hexdigest(),
        }
    )


def _job_state(payload: bytes, *, cluster: str, job_id: int) -> frozenset[str]:
    try:
        document = json.loads(payload)
        jobs = document["jobs"]
        errors = document["errors"]
        warnings = document["warnings"]
        if (
            not isinstance(jobs, list)
            or len(jobs) != 1
            or not isinstance(errors, list)
            or errors
            or not isinstance(warnings, list)
        ):
            raise ValueError("job set")
        job = jobs[0]
        states = job["job_state"]
        if (
            not isinstance(job, dict)
            or job.get("cluster") != cluster
            or job.get("job_id") != job_id
            or not isinstance(states, list)
            or not states
            or any(not isinstance(value, str) or not value for value in states)
        ):
            raise ValueError("job identity")
        result = frozenset(states)
    except (KeyError, TypeError, ValueError, UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsWorkflowSchedulerLinuxError(
            "scheduler job observation is invalid"
        ) from exc
    if not result <= _ACTIVE_STATES | _SUCCESS_STATES | _FAILURE_STATES:
        raise LammpsWorkflowSchedulerLinuxError("scheduler job state is unsupported")
    return result


def _returncode(path: Path) -> int:
    payload = _regular(path, "attempt return code")
    try:
        text = payload.decode("ascii")
        value = int(text.strip())
    except (UnicodeError, ValueError) as exc:
        raise LammpsWorkflowSchedulerLinuxError(
            "attempt return code is invalid"
        ) from exc
    if value < 0 or value > 255 or payload != f"{value}\n".encode("ascii"):
        raise LammpsWorkflowSchedulerLinuxError("attempt return code is invalid")
    return value


class LammpsWorkflowSchedulerLinux:
    """Materialize and operate only Slurm jobs bound by this backend instance."""

    def __init__(
        self,
        configuration: LammpsWorkflowSchedulerLinuxConfiguration,
        *,
        gateway: SchedulerGateway = execute_controller_scheduler_operation,
        command_environment: CommandEnvironment | None = None,
    ) -> None:
        if not isinstance(configuration, LammpsWorkflowSchedulerLinuxConfiguration):
            raise LammpsWorkflowSchedulerLinuxError("configuration is invalid")
        if not callable(gateway):
            raise LammpsWorkflowSchedulerLinuxError("scheduler gateway is invalid")
        self._configuration = configuration
        self._gateway = gateway
        self._command_environment = command_environment
        if command_environment is not None and (
                command_environment.runtime != configuration.apptainer_path
                or command_environment.runtime_sha256 != configuration.apptainer_sha256
                or command_environment.image != configuration.sif_path
                or command_environment.image_sha256 != configuration.sif_sha256):
            raise LammpsWorkflowSchedulerLinuxError('script environment disagrees with scheduler runtime')
        self._prepared_run_id: str | None = None
        self._sequence = 0
        self._submission_index = 0
        self._submission_uncertain = False
        self._submission_requests: dict[int, LammpsAttemptPlan] = {}
        self._attempts: dict[str, LammpsAttemptPlan] = {}
        self._failed_attempts: set[str] = set()

    def _submission_observation(self, plan: LammpsAttemptPlan):
        path = plan.attempt_directory / 'submission-result.json'
        if not path.exists():
            raise LammpsWorkflowSchedulerLinuxError('submission outcome unknown: incomplete retained receipt')
        metadata = path.lstat()
        if (not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode)
                or metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) != 0o400
                or metadata.st_nlink != 1):
            raise LammpsWorkflowSchedulerLinuxError('submission result is unsafe')
        payload = _regular(path, 'submission result')
        try:
            value = json.loads(payload)
            observation = decode_controller_scheduler_operation(_canonical(value['observation']))
            stdout = base64.b64decode(value['stdout_base64'], validate=True)
            stderr = base64.b64decode(value['stderr_base64'], validate=True)
            if (payload != _submission_result_payload(plan, self._configuration, observation, stdout, stderr)
                    or observation.run_id != plan.run_id
                    or observation.operation is not ControllerSchedulerOperationKind.SUBMIT
                    or observation.argv != plan.sbatch_argv
                    or observation.scheduler_cluster != self._configuration.scheduler_cluster
                    or observation.command_path != str(self._configuration.sbatch_path)
                    or observation.command_sha256 != self._configuration.sbatch_sha256
                    or (observation.outcome is not ControllerSchedulerOperationOutcome.UNKNOWN and (
                    observation.stdout_sha256 != hashlib.sha256(stdout).hexdigest()
                    or observation.stderr_sha256 != hashlib.sha256(stderr).hexdigest()
                    or observation.stdout_size_bytes != len(stdout) or observation.stderr_size_bytes != len(stderr)))):
                raise ValueError('submission receipt binding')
        except (ValueError, KeyError, TypeError) as error:
            raise LammpsWorkflowSchedulerLinuxError('submission result disagrees with its request') from error
        return observation

    def _sources_agree(self, facts: WorkflowRuntimeFacts) -> bool:
        configuration = self._configuration
        try:
            fields = [
                "sbatch",
                "scontrol",
                "scancel",
                "srun",
                "apptainer",
                "shell",
                "sif",
                "task_input",
                "restart_input",
                "normalizer",
            ]
            for field in fields:
                payload = _regular(getattr(configuration, f"{field}_path"), field)
                if hashlib.sha256(payload).hexdigest() != getattr(
                    configuration, f"{field}_sha256"
                ):
                    return False
                if field in {
                    "sbatch",
                    "scontrol",
                    "scancel",
                    "srun",
                    "apptainer",
                    "shell",
                }:
                    metadata = getattr(configuration, f"{field}_path").lstat()
                    if stat.S_IMODE(metadata.st_mode) & 0o111 == 0:
                        return False
        except LammpsWorkflowSchedulerLinuxError:
            return False
        task_inputs = tuple(
            item for item in facts.artifacts if item.artifact_id == "task-input"
        )
        return (
            len(task_inputs) == 1
            and task_inputs[0].sha256 == configuration.task_input_sha256
        )

    def _worker_environment(self, facts: WorkflowRuntimeFacts) -> CommandEnvironment:
        if self._command_environment is not None:
            return self._script_environment(facts)
        # Fixed-only clients still get the same containment mechanism. Bind its
        # minimal inputs from the existing pinned configuration; this does not
        # grant command authoring or invent an uncontained compatibility path.
        cfg = self._configuration
        return CommandEnvironment(run_id=facts.run_id, runtime=cfg.apptainer_path,
            runtime_sha256=cfg.apptainer_sha256, image=cfg.sif_path, image_sha256=cfg.sif_sha256,
            workspace=Path(facts.workspace_path), scratch=Path(facts.scratch_path),
            read_only_files=(ReadOnlyCommandFile(cfg.task_input_path, cfg.task_input_sha256, '/inputs/input.lammps'),
                ReadOnlyCommandFile(cfg.restart_input_path, cfg.restart_input_sha256, '/checker/restart-validation.in')),
            maximum_seconds=15, maximum_output_bytes=4096)

    def _script_environment(self, facts: WorkflowRuntimeFacts) -> CommandEnvironment:
        profile = self._command_environment
        if profile is None or profile.run_id != facts.run_id:
            raise LammpsWorkflowSchedulerLinuxError('authored submission requires the run command environment')
        # Scientific sources must be the same pinned objects used by validation.
        for path, digest, prefix in (
                (self._configuration.task_input_path, self._configuration.task_input_sha256, '/inputs/'),
                (self._configuration.restart_input_path, self._configuration.restart_input_sha256, '/checker/')):
            if not any(item.source == path and item.sha256 == digest and item.destination.startswith(prefix)
                       for item in profile.read_only_files):
                raise LammpsWorkflowSchedulerLinuxError('script environment scientific source disagrees')
        for item in profile.read_only_files:
            if hashlib.sha256(_regular(item.source, 'script protected input')).hexdigest() != item.sha256:
                raise LammpsWorkflowSchedulerLinuxError('script protected input changed')
        for root in (Path(facts.workspace_path), Path(facts.scratch_path)):
            for writable in (profile.workspace, profile.scratch):
                if root == writable or root in writable.parents or writable in root.parents:
                    raise LammpsWorkflowSchedulerLinuxError('authoring workspace overlaps scheduler evidence')
        return profile

    def _restored_script_inputs(self, document: dict, directory: Path,
                                facts: WorkflowRuntimeFacts) -> dict[str, object]:
        profile = self._worker_environment(facts)
        for name in ('work', 'scratch'):
            info = (directory / name).lstat()
            if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.geteuid():
                raise LammpsWorkflowSchedulerLinuxError('retained script output directory is unsafe')
        if document['schema_version'] == LAMMPS_WORKFLOW_PREPARED_ATTEMPT_PLAN_SCHEMA:
            contract = lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256)
            application = WorkflowApplication.from_document(
                document['application'], require_absolute_files=contract.contract_version == PREPARED_APPLICATION_CONTRACT,
            )
            prepared = directory / 'prepared'
            info = prepared.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise LammpsWorkflowSchedulerLinuxError('retained prepared directory is unsafe')
            remaining = MAX_PREPARED_BYTES
            for item in application.files:
                remaining -= len(snapshot_prepared_file(prepared, item, remaining=remaining))
            return {'application': application, 'command_environment': self._script_environment(facts)}
        if 'script' not in document:
            return {'command_environment': profile,
                    '_legacy_native_selector': document['schema_version']==LAMMPS_WORKFLOW_ATTEMPT_PLAN_SCHEMA_V05}
        reference = WorkflowScriptReference.from_document(document['script'])
        path = directory / 'operational-script.sh'
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o400 or info.st_uid != os.geteuid():
            raise LammpsWorkflowSchedulerLinuxError('retained script is unsafe')
        return {'script': reference, 'script_payload': _regular(path, 'retained script'),
                'command_environment': profile}

    @staticmethod
    def _facts_are_supported(facts: WorkflowRuntimeFacts) -> bool:
        return (
            isinstance(facts, WorkflowRuntimeFacts)
            and facts.task_id == LAMMPS_TASK_ID
            and facts.resources.nodes >= 1
            and facts.resources.mpi_ranks >= facts.resources.nodes
            and facts.resources.mpi_ranks % facts.resources.nodes == 0
            and facts.resources.cpus_per_task == 1
            and facts.resources.memory_per_node_mib == 1024
            and facts.resources.time_limit_seconds >= 60
            and facts.resources.time_limit_seconds % 60 == 0
            and facts.resources.gpu_count == 0
        )

    def _recover_run(self, facts: WorkflowRuntimeFacts) -> None:
        workspace = Path(facts.workspace_path)
        scratch = Path(facts.scratch_path)
        for path, field in (
            (workspace, "workspace"),
            (scratch, "scratch"),
            (workspace / "attempts", "attempt directory"),
            (workspace / "scheduler-operations", "scheduler operation directory"),
        ):
            metadata = path.lstat()
            if (
                stat.S_ISLNK(metadata.st_mode)
                or not stat.S_ISDIR(metadata.st_mode)
                or stat.S_IMODE(metadata.st_mode) != 0o700
                or metadata.st_uid != os.geteuid()
            ):
                raise LammpsWorkflowSchedulerLinuxError(
                    f"{field} is unsafe"
                )
        operation_names = sorted(
            item.name for item in (workspace / "scheduler-operations").iterdir()
        )
        if operation_names != [
            f"operation-{ordinal:06d}"
            for ordinal in range(1, len(operation_names) + 1)
        ]:
            raise LammpsWorkflowSchedulerLinuxError(
                "scheduler operation history is incomplete"
            )
        for name in operation_names:
            metadata = (workspace / "scheduler-operations" / name).lstat()
            if (
                stat.S_ISLNK(metadata.st_mode)
                or not stat.S_ISDIR(metadata.st_mode)
                or stat.S_IMODE(metadata.st_mode) != 0o700
                or metadata.st_uid != os.geteuid()
            ):
                raise LammpsWorkflowSchedulerLinuxError(
                    "scheduler operation history is unsafe"
                )
        self._sequence = len(operation_names)
        attempt_root = workspace / "attempts"
        names = sorted((item.name for item in attempt_root.iterdir()),
                       key=(lambda name: (int(name[8:]) if name.startswith('attempt-') and name[8:].isdigit() else -1))
                       if _time_bounded_testing(facts) else None)
        if names != [f"attempt-{ordinal}" for ordinal in range(1, len(names) + 1)]:
            raise LammpsWorkflowSchedulerLinuxError(
                "attempt history is incomplete"
            )
        if not _time_bounded_testing(facts) and len(names) > _submission_request_limit():
            raise LammpsWorkflowSchedulerLinuxError("attempt history exceeds contract")
        recovered: list[tuple[str, LammpsAttemptPlan]] = []
        recovered_requests: dict[int, LammpsAttemptPlan] = {}
        for submission_index, name in enumerate(names, start=1):
            directory = attempt_root / name
            metadata = directory.lstat()
            if (
                stat.S_ISLNK(metadata.st_mode)
                or not stat.S_ISDIR(metadata.st_mode)
                or stat.S_IMODE(metadata.st_mode) != 0o700
                or metadata.st_uid != os.geteuid()
            ):
                raise LammpsWorkflowSchedulerLinuxError("attempt directory is unsafe")
            plan_path = directory / "attempt-plan.json"
            batch_path = directory / "attempt.sbatch"
            binding_path = directory / "scheduler-binding.json"
            for path, mode, field in (
                (plan_path, 0o400, "attempt plan"),
                (batch_path, 0o500, "batch script"),
            ):
                metadata = path.lstat()
                if (
                    stat.S_ISLNK(metadata.st_mode)
                    or not stat.S_ISREG(metadata.st_mode)
                    or stat.S_IMODE(metadata.st_mode) != mode
                    or metadata.st_uid != os.geteuid()
                ):
                    raise LammpsWorkflowSchedulerLinuxError(
                        f"{field} is unsafe"
                    )
            plan_payload = _regular(plan_path, "attempt plan")
            try:
                document = json.loads(plan_payload)
                kind = LammpsAttemptKind(document["attempt_kind"])
                ordinal = document['ordinal']
                nodes = document["nodes"]
                mpi_ranks = document["mpi_ranks"]
                time_limit_seconds = document["time_limit_seconds"]
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise LammpsWorkflowSchedulerLinuxError(
                    "attempt plan is invalid"
                ) from exc
            if (
                _canonical(document) != plan_payload
                or document.get('schema_version') not in (LAMMPS_WORKFLOW_ATTEMPT_PLAN_SCHEMA_V05,
                    LAMMPS_WORKFLOW_AUTHORED_ATTEMPT_PLAN_SCHEMA,LAMMPS_WORKFLOW_PASSIVE_ATTEMPT_PLAN_SCHEMA,
                    LAMMPS_WORKFLOW_TIME_BOUNDED_ATTEMPT_PLAN_SCHEMA, LAMMPS_WORKFLOW_PREPARED_ATTEMPT_PLAN_SCHEMA)
                or ((document.get('schema_version') in (LAMMPS_WORKFLOW_TIME_BOUNDED_ATTEMPT_PLAN_SCHEMA,
                          LAMMPS_WORKFLOW_PREPARED_ATTEMPT_PLAN_SCHEMA))
                    != _time_bounded_testing(facts))
                or ((document.get('schema_version') == LAMMPS_WORKFLOW_PREPARED_ATTEMPT_PLAN_SCHEMA)
                    != (lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256).contract_version
                        in PREPARED_APPLICATION_CONTRACTS))
                or document.get("run_id") != facts.run_id
                or type(ordinal) is not int or ordinal != len(recovered) + 1
                or document.get('submission_index') != submission_index
                or kind
                is not (
                    LammpsAttemptKind.INITIAL
                    if ordinal == 1
                    else LammpsAttemptKind.RECOVERY
                )
            ):
                raise LammpsWorkflowSchedulerLinuxError("attempt plan disagrees")
            plan = build_lammps_attempt_plan(
                run_id=facts.run_id,
                attempt_kind=kind,
                ordinal=ordinal,
                submission_index=submission_index,
                request_sequence=document['request_sequence'],
                nodes=nodes,
                mpi_ranks=mpi_ranks,
                time_limit_seconds=time_limit_seconds,
                workspace=workspace,
                sbatch=self._configuration.sbatch_path,
                srun=self._configuration.srun_path,
                apptainer=self._configuration.apptainer_path,
                shell=self._configuration.shell_path,
                sif=self._configuration.sif_path,
                task_input=self._configuration.task_input_path,
                restart_input=self._configuration.restart_input_path,
                excluded_nodes=self._configuration.excluded_nodes,
                count_limits_disabled=_time_bounded_testing(facts),
                **self._restored_script_inputs(document, directory, facts),
            )
            if (
                not facts.resources.accepts_topology(nodes=plan.nodes, mpi_ranks=plan.mpi_ranks)
                or plan.time_limit_seconds != facts.resources.time_limit_seconds
            ):
                raise LammpsWorkflowSchedulerLinuxError(
                    "restored attempt exceeds or disagrees with the resource envelope"
                )
            if (
                _attempt_plan_payload(plan, self._configuration) != plan_payload
                or _regular(plan.batch_script_path, "batch script")
                != plan.batch_script
            ):
                raise LammpsWorkflowSchedulerLinuxError("attempt plan changed")
            observation = self._submission_observation(plan)
            if plan.request_sequence is not None:
                if plan.request_sequence in recovered_requests:
                    raise LammpsWorkflowSchedulerLinuxError('submission request identity is reused')
                recovered_requests[plan.request_sequence] = plan
            if _rejected_submission(observation):
                if binding_path.exists() or binding_path.is_symlink():
                    raise LammpsWorkflowSchedulerLinuxError('rejected submission has a scheduler binding')
                continue
            if observation.outcome is not ControllerSchedulerOperationOutcome.SUCCEEDED:
                raise LammpsWorkflowSchedulerLinuxError('submission outcome unknown; explicit reconciliation required')
            metadata = binding_path.lstat()
            if (stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode)
                    or stat.S_IMODE(metadata.st_mode) != 0o400 or metadata.st_uid != os.geteuid()):
                raise LammpsWorkflowSchedulerLinuxError('scheduler binding is unsafe')
            binding_payload = _regular(binding_path, "scheduler binding")
            try:
                binding = json.loads(binding_payload)
                job_id = binding["job_id"]
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise LammpsWorkflowSchedulerLinuxError(
                    "scheduler binding is invalid"
                ) from exc
            expected_binding = _scheduler_binding_payload(
                plan, job_id, self._configuration
            )
            if (
                isinstance(job_id, bool)
                or not isinstance(job_id, int)
                or job_id < 1
                or observation.claimed_submitted_job_id != job_id
                or binding_payload != expected_binding
            ):
                raise LammpsWorkflowSchedulerLinuxError(
                    "scheduler binding disagrees"
                )
            attempt_id = (
                f"slurm-job:{self._configuration.scheduler_cluster}:{job_id}"
            )
            if any(item[0] == attempt_id for item in recovered):
                raise LammpsWorkflowSchedulerLinuxError(
                    "scheduler identity is reused"
                )
            recovered.append((attempt_id, plan))
        self._attempts = dict(recovered)
        self._submission_requests = recovered_requests
        self._submission_index = len(names)
        self._submission_uncertain = False
        if _time_bounded_testing(facts):
            for attempt_id, plan in recovered:
                failure = plan.attempt_directory / 'failed-observation.json'
                if failure.exists() or failure.is_symlink():
                    self._verify_failed_observation(failure, attempt_id, plan)
                    self._failed_attempts.add(attempt_id)
        elif len(recovered) == 2:
            self._failed_attempts.add(recovered[0][0])

    def _verify_failed_observation(self, path: Path, attempt_id: str,
                                   plan: LammpsAttemptPlan) -> None:
        metadata = path.lstat()
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid()
                or stat.S_IMODE(metadata.st_mode) != 0o400 or metadata.st_nlink != 1):
            raise LammpsWorkflowSchedulerLinuxError('retained failed observation is unsafe')
        raw = _regular(path, 'retained failed observation')
        value = json.loads(raw)
        if (not isinstance(value, dict) or set(value) != {'schema_version', 'attempt_id', 'observation', 'stdout_base64'}
                or value['schema_version'] != 'ambit.lammps-failed-attempt-observation/v0.1'
                or value['attempt_id'] != attempt_id or _canonical(value) != raw):
            raise LammpsWorkflowSchedulerLinuxError('retained failed observation disagrees')
        observed = decode_controller_scheduler_operation(_canonical(value['observation']))
        stdout = base64.b64decode(value['stdout_base64'], validate=True)
        job_id = int(attempt_id.rsplit(':', 1)[1])
        if (observed.operation is not ControllerSchedulerOperationKind.QUERY
                or observed.outcome is not ControllerSchedulerOperationOutcome.SUCCEEDED
                or observed.run_id != plan.run_id or observed.target_job_id != job_id
                or observed.scheduler_cluster != self._configuration.scheduler_cluster
                or observed.command_path != str(self._configuration.scontrol_path)
                or observed.command_sha256 != self._configuration.scontrol_sha256
                or observed.argv != (str(self._configuration.scontrol_path), 'show', 'job', str(job_id), '--json')
                or observed.stdout_sha256 != hashlib.sha256(stdout).hexdigest()
                or observed.stdout_size_bytes != len(stdout)):
            raise LammpsWorkflowSchedulerLinuxError('retained failed query disagrees')
        states = _job_state(stdout, cluster=self._configuration.scheduler_cluster, job_id=job_id)
        if not (states <= _FAILURE_STATES or
                (states == _SUCCESS_STATES and _returncode(plan.attempt_directory / 'execution.returncode') != 0)):
            raise LammpsWorkflowSchedulerLinuxError('retained query does not establish attempt failure')

    def prepare_run(self, facts: WorkflowRuntimeFacts) -> LammpsBackendOutcome:
        if not self._facts_are_supported(facts):
            return LammpsBackendOutcome.failed("runtime-facts-disagree")
        workspace = Path(facts.workspace_path)
        scratch = Path(facts.scratch_path)
        try:
            _absolute(workspace, "workspace")
            _absolute(scratch, "scratch")
            for path in (workspace, scratch):
                parent = path.parent
                metadata = parent.lstat()
                if parent.is_symlink() or not stat.S_ISDIR(metadata.st_mode):
                    raise LammpsWorkflowSchedulerLinuxError("run parent is unsafe")
            if not self._sources_agree(facts):
                return LammpsBackendOutcome.failed("source-identity-disagrees")
            if workspace.exists() or scratch.exists():
                if (
                    workspace.is_symlink()
                    or scratch.is_symlink()
                    or not workspace.exists()
                    or not scratch.exists()
                ):
                    return LammpsBackendOutcome.failed("run-root-already-exists")
                self._recover_run(facts)
                self._prepared_run_id = facts.run_id
                return LammpsBackendOutcome.succeeded(
                    "workspace-recovered", transitions=("workspace-prepared",)
                )
            workspace.mkdir(mode=0o700)
            scratch.mkdir(mode=0o700)
            (workspace / "attempts").mkdir(mode=0o700)
            (workspace / "scheduler-operations").mkdir(mode=0o700)
        except OSError:
            return LammpsBackendOutcome.failed("run-root-preparation-failed")
        self._prepared_run_id = facts.run_id
        return LammpsBackendOutcome.succeeded(
            "workspace-created", transitions=("workspace-prepared",)
        )

    def restore_run(self, facts: WorkflowRuntimeFacts) -> None:
        """Rebuild exact in-memory bindings without issuing a scheduler action."""

        if not self._facts_are_supported(facts):
            raise LammpsWorkflowSchedulerLinuxError("runtime facts disagree")
        workspace = Path(facts.workspace_path)
        scratch = Path(facts.scratch_path)
        _absolute(workspace, "workspace")
        _absolute(scratch, "scratch")
        if not self._sources_agree(facts):
            raise LammpsWorkflowSchedulerLinuxError("source identity disagrees")
        self._recover_run(facts)
        self._prepared_run_id = facts.run_id

    def _require_prepared(self, facts: WorkflowRuntimeFacts) -> None:
        if facts.run_id != self._prepared_run_id:
            raise LammpsWorkflowSchedulerLinuxError("run is not prepared")
        for value, field in (
            (Path(facts.workspace_path), "workspace"),
            (Path(facts.scratch_path), "scratch"),
        ):
            try:
                metadata = value.lstat()
            except OSError as exc:
                raise LammpsWorkflowSchedulerLinuxError(
                    f"{field} is unavailable"
                ) from exc
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise LammpsWorkflowSchedulerLinuxError(f"{field} is unsafe")
        if not self._sources_agree(facts):
            raise LammpsWorkflowSchedulerLinuxError("source identity disagrees")

    def _scheduler(
        self,
        *,
        facts: WorkflowRuntimeFacts,
        kind: ControllerSchedulerOperationKind,
        target_job_id: int | None,
        command_path: Path,
        command_sha256: str,
        argv: tuple[str, ...],
    ) -> _SchedulerReceipt:
        self._sequence += 1
        destination = (
            Path(facts.workspace_path)
            / "scheduler-operations"
            / f"operation-{self._sequence:06d}"
        )
        return self._gateway(
            run_id=facts.run_id,
            operation_id=f"scheduler-operation-{self._sequence:06d}",
            source_sequence=self._sequence,
            decision_source_type=self._configuration.decision_source_type,
            decision_source_identity=self._configuration.decision_source_identity,
            operation=kind,
            scheduler_cluster=self._configuration.scheduler_cluster,
            target_job_id=target_job_id,
            command_path=command_path,
            command_sha256=command_sha256,
            argv=argv,
            destination=destination,
            normalizer_path=self._configuration.normalizer_path,
            timeout_seconds=self._configuration.command_timeout_seconds,
        )

    def submit_attempt(
        self,
        facts: WorkflowRuntimeFacts,
        *,
        recovery: bool,
        launch: WorkflowLaunchRequest,
        request_sequence: int | None = None,
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        if not isinstance(launch, WorkflowLaunchRequest):
            raise LammpsWorkflowSchedulerLinuxError("explicit launch request is required")
        if self._submission_uncertain:
            return LammpsBackendOutcome.failed('attempt-submission-unknown')
        contract = lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256)
        application_required = contract.contract_version in PREPARED_APPLICATION_CONTRACTS
        if application_required and launch.application is None:
            return LammpsBackendOutcome.failed(APPLICATION_LAUNCH_REQUIRED)
        if not application_required and launch.application is not None:
            return LammpsBackendOutcome.failed(APPLICATION_LAUNCH_UNAVAILABLE)
        if (contract.contract_version == PREPARED_APPLICATION_CONTRACT and launch.application is not None
                and any(item.path == item.relative_path for item in launch.application.files)):
            return LammpsBackendOutcome.failed("prepared-file-path-requires-absolute")
        script_required = contract.contract_version == AUTHORED_SCRIPT_CONTRACT
        if script_required and launch.script is None:
            return LammpsBackendOutcome.failed(AUTHORED_SCRIPT_REQUIRED)
        time_bounded = contract.action_limit is None
        if time_bounded and request_sequence is None:
            raise LammpsWorkflowSchedulerLinuxError('time-bounded submission requires request identity')
        if request_sequence is not None:
            if type(request_sequence) is not int or request_sequence < 1:
                raise LammpsWorkflowSchedulerLinuxError('submission request identity is invalid')
            retained = self._submission_requests.get(request_sequence)
            if retained is not None:
                if (retained.nodes != launch.nodes or retained.mpi_ranks != launch.tasks
                        or retained.script != launch.script or retained.application != launch.application
                        or (retained.attempt_kind is LammpsAttemptKind.RECOVERY) != recovery):
                    raise LammpsWorkflowSchedulerLinuxError('submission request identity disagrees')
                observed = self._submission_observation(retained)
                if _rejected_submission(observed):
                    value = json.loads(_regular(retained.attempt_directory / 'submission-result.json', 'submission result'))
                    return LammpsBackendOutcome.failed('attempt-submission-failed',
                        payload=base64.b64decode(value['stderr_base64'], validate=True))
                if time_bounded:
                    matches = [attempt_id for attempt_id, plan in self._attempts.items() if plan == retained]
                    if len(matches) != 1:
                        raise LammpsWorkflowSchedulerLinuxError('retained request binding disagrees')
                    return LammpsBackendOutcome.succeeded('attempt-recovered',
                        transitions=(("approved-retry", "attempt-submitted") if recovery else ("attempt-submitted",)),
                        attempt_id=matches[0], payload=_accepted_submission_payload(retained,
                            observed.claimed_submitted_job_id, f"{observed.claimed_submitted_job_id}\n".encode('ascii')))
        nodes, ranks = launch.nodes, launch.tasks
        if recovery:
            ordinal = len(self._attempts) + 1 if time_bounded else 2
            kind = LammpsAttemptKind.RECOVERY
        else:
            ordinal = 1
            kind = LammpsAttemptKind.INITIAL
        existing = tuple(
            (attempt_id, plan)
            for attempt_id, plan in self._attempts.items()
            if plan.ordinal == ordinal
        )
        transitions = (
            ("approved-retry", "attempt-submitted")
            if recovery
            else ("attempt-submitted",)
        )
        if len(existing) == 1:
            attempt_id, plan = existing[0]
            if (
                plan.attempt_kind is not kind
                or plan.nodes != nodes
                or plan.mpi_ranks != ranks
                or plan.script != launch.script or plan.application != launch.application
                or (recovery and not self._failed_attempts)
            ):
                raise LammpsWorkflowSchedulerLinuxError(
                    "recovered attempt disagrees"
                )
            job_id = int(attempt_id.rsplit(":", 1)[1])
            return LammpsBackendOutcome.succeeded(
                "attempt-recovered",
                transitions=transitions,
                attempt_id=attempt_id,
                payload=f"{job_id}\n".encode("ascii"),
            )
        if existing:
            raise LammpsWorkflowSchedulerLinuxError("attempt identity is ambiguous")
        if recovery:
            latest = max(self._attempts, key=lambda key: self._attempts[key].ordinal) if self._attempts else None
            if ((not time_bounded and len(self._attempts) != 1)
                    or latest not in self._failed_attempts):
                raise LammpsWorkflowSchedulerLinuxError(
                    "recovery requires one failed initial attempt"
                )
        elif self._attempts:
            raise LammpsWorkflowSchedulerLinuxError(
                "initial attempt was already submitted"
            )
        if not facts.resources.accepts_topology(nodes=nodes, mpi_ranks=ranks):
            raise LammpsWorkflowSchedulerLinuxError(
                "attempt topology exceeds the frozen resource envelope"
            )
        if not time_bounded and self._submission_index >= _submission_request_limit():
            return LammpsBackendOutcome.failed('submission-request-limit-exceeded')
        submission_index = self._submission_index + 1
        prepared_files: dict[str, bytes] = {}
        script_inputs: dict[str, object] = {}
        if launch.application is not None:
            profile = self._script_environment(facts)
            remaining = MAX_PREPARED_BYTES
            for item in launch.application.files:
                try:
                    payload = snapshot_prepared_file(profile.workspace, item, remaining=remaining)
                except ValueError as exc:
                    return LammpsBackendOutcome.failed("prepared-file-unusable",
                        payload=f"{item.path}: {exc}. Check its path and recompute SHA-256 before submitting.\n".encode())
                prepared_files[item.relative_path] = payload
                remaining -= len(payload)
            script_inputs = {'application': launch.application, 'command_environment': profile}
        elif launch.script is not None:
            profile = self._script_environment(facts)
            try:
                script_payload = snapshot_script(profile.workspace, launch.script)
            except ValueError as exc:
                if not script_required:
                    raise
                return LammpsBackendOutcome.failed(
                    "authored-script-unusable",
                    payload=(f"{exc}. Check the /work path and recompute the script SHA-256 "
                             "with execute_command. No Slurm submission was made.\n").encode(),
                )
            script_inputs = {'script': launch.script,
                             'script_payload': script_payload,
                             'command_environment': profile}
        else:
            script_inputs = {'command_environment': self._worker_environment(facts)}
        plan = build_lammps_attempt_plan(
            run_id=facts.run_id,
            attempt_kind=kind,
            ordinal=ordinal,
            submission_index=submission_index,
            request_sequence=request_sequence,
            count_limits_disabled=time_bounded,
            nodes=nodes,
            mpi_ranks=ranks,
            time_limit_seconds=facts.resources.time_limit_seconds,
            workspace=Path(facts.workspace_path),
            sbatch=self._configuration.sbatch_path,
            srun=self._configuration.srun_path,
            apptainer=self._configuration.apptainer_path,
            shell=self._configuration.shell_path,
            sif=self._configuration.sif_path,
            task_input=self._configuration.task_input_path,
            restart_input=self._configuration.restart_input_path,
            excluded_nodes=self._configuration.excluded_nodes,
            **script_inputs,
        )
        plan.attempt_directory.mkdir(mode=0o700)
        self._submission_index = submission_index
        self._submission_uncertain = True
        (plan.attempt_directory / 'work').mkdir(mode=0o700)
        (plan.attempt_directory / 'scratch').mkdir(mode=0o700)
        if plan.script is not None:
            _write_once(plan.attempt_directory / 'operational-script.sh', plan.script_payload, 0o400)
        if plan.application is not None:
            plan.prepared_directory.mkdir(mode=0o700)
            for name, payload in prepared_files.items():
                path = plan.prepared_directory / name
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                _write_once(path, payload, 0o400)
        _write_once(plan.batch_script_path, plan.batch_script, 0o500)
        plan_payload = _attempt_plan_payload(plan, self._configuration)
        _write_once(plan.attempt_directory / "attempt-plan.json", plan_payload, 0o400)
        if _regular(plan.batch_script_path, "batch script") != plan.batch_script:
            raise LammpsWorkflowSchedulerLinuxError("batch script disagrees")
        try:
            receipt = self._scheduler(
                facts=facts,
                kind=ControllerSchedulerOperationKind.SUBMIT,
                target_job_id=None,
                command_path=self._configuration.sbatch_path,
                command_sha256=self._configuration.sbatch_sha256,
                argv=plan.sbatch_argv,
            )
        except Exception:
            # No complete receipt proves whether the mutation reached Slurm.
            # Retain the intent and refuse further submissions; never retry it here.
            return LammpsBackendOutcome.failed('attempt-submission-unknown')
        if _regular(plan.batch_script_path, "batch script") != plan.batch_script:
            raise LammpsWorkflowSchedulerLinuxError(
                "batch script changed during submission"
            )
        _write_once(plan.attempt_directory / 'submission-result.json',
            _submission_result_payload(plan, self._configuration, receipt.observation,
                                       receipt.command_stdout, receipt.command_stderr), 0o400)
        observation = self._submission_observation(plan)
        if request_sequence is not None:
            self._submission_requests[request_sequence] = plan
        if (
            getattr(observation, "outcome", None)
            is not ControllerSchedulerOperationOutcome.SUCCEEDED
        ):
            rejected = _rejected_submission(observation)
            self._submission_uncertain = not rejected
            return LammpsBackendOutcome.failed(
                'attempt-submission-failed' if rejected else 'attempt-submission-unknown',
                payload=receipt.command_stderr
            )
        job_id = getattr(observation, "claimed_submitted_job_id", None)
        if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
            raise LammpsWorkflowSchedulerLinuxError(
                "scheduler submission job claim is invalid"
            )
        attempt_id = f"slurm-job:{self._configuration.scheduler_cluster}:{job_id}"
        if attempt_id in self._attempts:
            raise LammpsWorkflowSchedulerLinuxError("scheduler job was already bound")
        _write_once(
            plan.attempt_directory / "scheduler-binding.json",
            _scheduler_binding_payload(plan, job_id, self._configuration),
            0o400,
        )
        self._attempts[attempt_id] = plan
        self._submission_uncertain = False
        return LammpsBackendOutcome.succeeded(
            "attempt-created",
            transitions=transitions,
            attempt_id=attempt_id,
            payload=_accepted_submission_payload(plan, job_id, receipt.command_stdout),
        )

    def _bound(self, attempt_id: str) -> tuple[int, LammpsAttemptPlan]:
        plan = self._attempts.get(attempt_id)
        if plan is None:
            raise LammpsWorkflowSchedulerLinuxError("attempt is not bound to this run")
        prefix = f"slurm-job:{self._configuration.scheduler_cluster}:"
        try:
            job_id = int(attempt_id.removeprefix(prefix))
        except ValueError as exc:
            raise LammpsWorkflowSchedulerLinuxError(
                "attempt identity is invalid"
            ) from exc
        if not attempt_id.startswith(prefix) or job_id < 1:
            raise LammpsWorkflowSchedulerLinuxError("attempt identity is invalid")
        return job_id, plan

    def attempt_directory(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> Path:
        """Return the immutable run-bound directory for one submitted attempt."""

        self._require_prepared(facts)
        _, plan = self._bound(attempt_id)
        return plan.attempt_directory

    def attempt_data_directory(self, facts: WorkflowRuntimeFacts, *, attempt_id: str) -> Path:
        """Keep all worker outputs outside the retained submission controls."""
        self._require_prepared(facts)
        _, plan = self._bound(attempt_id)
        return plan.attempt_directory / 'work'

    def observe_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        job_id, plan = self._bound(attempt_id)
        configuration = self._configuration
        argv = (
            str(configuration.scontrol_path),
            "show",
            "job",
            str(job_id),
            "--json",
        )
        receipt = self._scheduler(
            facts=facts,
            kind=ControllerSchedulerOperationKind.QUERY,
            target_job_id=job_id,
            command_path=configuration.scontrol_path,
            command_sha256=configuration.scontrol_sha256,
            argv=argv,
        )
        if (
            getattr(receipt.observation, "outcome", None)
            is not ControllerSchedulerOperationOutcome.SUCCEEDED
        ):
            return LammpsBackendOutcome.failed(
                "scheduler-query-failed", payload=receipt.command_stderr
            )
        states = _job_state(
            receipt.command_stdout,
            cluster=configuration.scheduler_cluster,
            job_id=job_id,
        )
        terminal_states = states & (_SUCCESS_STATES | _FAILURE_STATES)
        terminal_completing = (
            len(terminal_states) == 1
            and states - terminal_states == frozenset({"COMPLETING"})
        )
        if states <= _FAILURE_STATES:
            self._failed_attempts.add(attempt_id)
            trigger = "attempt-failed"
        elif states <= _ACTIVE_STATES or terminal_completing:
            trigger = "attempt-running"
        elif states == _SUCCESS_STATES:
            try:
                returncode = _returncode(
                    plan.attempt_directory / "execution.returncode"
                )
            except LammpsWorkflowSchedulerLinuxError:
                return LammpsBackendOutcome.failed(
                    "attempt-terminal-evidence-unavailable",
                    payload=receipt.command_stdout,
                )
            trigger = "attempt-completed" if returncode == 0 else "attempt-failed"
            if returncode != 0:
                self._failed_attempts.add(attempt_id)
        else:
            raise LammpsWorkflowSchedulerLinuxError(
                "scheduler job states are contradictory"
            )
        if trigger == 'attempt-failed' and _time_bounded_testing(facts):
            failure = plan.attempt_directory / 'failed-observation.json'
            if not failure.exists() and not failure.is_symlink():
                _write_once(failure, _canonical(dict(
                    schema_version='ambit.lammps-failed-attempt-observation/v0.1',
                    attempt_id=attempt_id,
                    observation=json.loads(encode_controller_scheduler_operation(receipt.observation)),
                    stdout_base64=base64.b64encode(receipt.command_stdout).decode('ascii'))), 0o400)
            self._verify_failed_observation(failure, attempt_id, plan)
        payload = receipt.command_stdout
        contract = lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256)
        if contract.contract_version in {AUTHORED_SCRIPT_CONTRACT, *PREPARED_APPLICATION_CONTRACTS}:
            directory = plan.attempt_directory.relative_to(facts.workspace_path)
            payload = _canonical({
                "schema_version": ATTEMPT_DIAGNOSTICS_SCHEMA,
                "attempt_id": attempt_id,
                "attempt_directory": directory.as_posix(),
                "worker_directory": (directory / "work").as_posix(),
                "scheduler_stdout_base64": base64.b64encode(receipt.command_stdout).decode("ascii"),
            })
        return LammpsBackendOutcome.succeeded(
            "attempt-observed",
            transitions=(trigger,),
            payload=payload,
        )

    def cancel_attempt(
        self, facts: WorkflowRuntimeFacts, *, attempt_id: str
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        job_id, _ = self._bound(attempt_id)
        configuration = self._configuration
        receipt = self._scheduler(
            facts=facts,
            kind=ControllerSchedulerOperationKind.CANCEL,
            target_job_id=job_id,
            command_path=configuration.scancel_path,
            command_sha256=configuration.scancel_sha256,
            argv=(str(configuration.scancel_path), str(job_id)),
        )
        if (
            getattr(receipt.observation, "outcome", None)
            is not ControllerSchedulerOperationOutcome.SUCCEEDED
        ):
            return LammpsBackendOutcome.failed(
                "attempt-cancellation-failed", payload=receipt.command_stderr
            )
        return LammpsBackendOutcome.succeeded(
            "attempt-cancelled", payload=receipt.command_stdout
        )
