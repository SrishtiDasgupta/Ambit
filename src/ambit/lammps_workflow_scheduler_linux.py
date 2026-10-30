"""Run-bound Slurm adapter for the LAMMPS workflow harness."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol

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
from .lammps_workflow_protocol import LAMMPS_TASK_ID
from .production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionError,
    ProductionNativeSlurmAdmissionRequest,
    ProductionNativeSlurmAdmissionReceipt,
    encode_production_native_slurm_admission_request,
    request_production_native_slurm_admission,
)
from .schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from .schemas.operation_records import DecisionSourceType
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
LAMMPS_WORKFLOW_ATTEMPT_PLAN_SCHEMA_V01 = "ambit.lammps-workflow-attempt-plan/v0.1"


class LammpsWorkflowSchedulerLinuxError(RuntimeError):
    """Raised when a scheduler action escapes its frozen run boundary."""


class _SchedulerReceipt(Protocol):
    observation: object
    command_stdout: bytes
    command_stderr: bytes


SchedulerGateway = Callable[..., ControllerSchedulerOperationResult]
AdmissionGateway = Callable[..., ProductionNativeSlurmAdmissionReceipt]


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
    initial_nodes: int
    initial_mpi_ranks: int
    admission_socket_path: Path
    admission_timeout_seconds: int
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

    def __post_init__(self) -> None:
        if (
            not isinstance(self.scheduler_cluster, str)
            or not self.scheduler_cluster
            or not self.scheduler_cluster.isascii()
        ):
            raise LammpsWorkflowSchedulerLinuxError("scheduler cluster is invalid")
        if (
            isinstance(self.initial_nodes, bool)
            or not isinstance(self.initial_nodes, int)
            or self.initial_nodes < 1
            or isinstance(self.initial_mpi_ranks, bool)
            or not isinstance(self.initial_mpi_ranks, int)
            or self.initial_mpi_ranks < self.initial_nodes
            or self.initial_mpi_ranks % self.initial_nodes != 0
        ):
            raise LammpsWorkflowSchedulerLinuxError(
                "initial topology is invalid"
            )
        _absolute(self.admission_socket_path, "admission socket")
        if (
            isinstance(self.admission_timeout_seconds, bool)
            or not isinstance(self.admission_timeout_seconds, int)
            or self.admission_timeout_seconds < 1
            or self.admission_timeout_seconds > 300
        ):
            raise LammpsWorkflowSchedulerLinuxError("admission timeout is invalid")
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
        admission_gateway: AdmissionGateway = request_production_native_slurm_admission,
    ) -> None:
        if not isinstance(configuration, LammpsWorkflowSchedulerLinuxConfiguration):
            raise LammpsWorkflowSchedulerLinuxError("configuration is invalid")
        if not callable(gateway):
            raise LammpsWorkflowSchedulerLinuxError("scheduler gateway is invalid")
        if not callable(admission_gateway):
            raise LammpsWorkflowSchedulerLinuxError("admission gateway is invalid")
        self._configuration = configuration
        self._gateway = gateway
        self._admission_gateway = admission_gateway
        self._prepared_run_id: str | None = None
        self._sequence = 0
        self._attempts: dict[str, LammpsAttemptPlan] = {}
        self._failed_attempts: set[str] = set()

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

    @staticmethod
    def _facts_are_supported(facts: WorkflowRuntimeFacts) -> bool:
        return (
            isinstance(facts, WorkflowRuntimeFacts)
            and facts.task_id == LAMMPS_TASK_ID
            and 1 <= facts.resources.nodes <= 16
            and facts.resources.mpi_ranks >= facts.resources.nodes
            and facts.resources.mpi_ranks % facts.resources.nodes == 0
            and facts.resources.cpus_per_task == 1
            and facts.resources.memory_mib >= 1024
            and facts.resources.time_limit_seconds == 300
            and facts.resources.gpu_count == 0
        )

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
            if (
                workspace.exists()
                or workspace.is_symlink()
                or scratch.exists()
                or scratch.is_symlink()
            ):
                return LammpsBackendOutcome.failed("run-root-already-exists")
            if not self._sources_agree(facts):
                return LammpsBackendOutcome.failed("source-identity-disagrees")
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
        self, facts: WorkflowRuntimeFacts, *, recovery: bool
    ) -> LammpsBackendOutcome:
        self._require_prepared(facts)
        if recovery:
            if len(self._attempts) != 1 or not self._failed_attempts:
                raise LammpsWorkflowSchedulerLinuxError(
                    "recovery requires one failed initial attempt"
                )
            ordinal = 2
            kind = LammpsAttemptKind.RECOVERY
            nodes = facts.resources.nodes
            ranks = facts.resources.mpi_ranks
        else:
            if self._attempts:
                raise LammpsWorkflowSchedulerLinuxError(
                    "initial attempt was already submitted"
                )
            ordinal = 1
            kind = LammpsAttemptKind.INITIAL
            nodes = self._configuration.initial_nodes
            ranks = self._configuration.initial_mpi_ranks
        if nodes > facts.resources.nodes or ranks > facts.resources.mpi_ranks:
            raise LammpsWorkflowSchedulerLinuxError(
                "attempt topology exceeds the frozen resource envelope"
            )
        plan = build_lammps_attempt_plan(
            run_id=facts.run_id,
            attempt_kind=kind,
            ordinal=ordinal,
            nodes=nodes,
            mpi_ranks=ranks,
            workspace=Path(facts.workspace_path),
            sbatch=self._configuration.sbatch_path,
            srun=self._configuration.srun_path,
            apptainer=self._configuration.apptainer_path,
            shell=self._configuration.shell_path,
            sif=self._configuration.sif_path,
            task_input=self._configuration.task_input_path,
            restart_input=self._configuration.restart_input_path,
        )
        plan.attempt_directory.mkdir(mode=0o700)
        _write_once(plan.batch_script_path, plan.batch_script, 0o500)
        plan_payload = _canonical(
            {
                "schema_version": LAMMPS_WORKFLOW_ATTEMPT_PLAN_SCHEMA_V01,
                "run_id": facts.run_id,
                "attempt_kind": plan.attempt_kind.value,
                "ordinal": plan.ordinal,
                "nodes": plan.nodes,
                "mpi_ranks": plan.mpi_ranks,
                "ranks_per_node": plan.ranks_per_node,
                "attempt_directory": str(plan.attempt_directory),
                "batch_script_path": str(plan.batch_script_path),
                "batch_script_sha256": hashlib.sha256(plan.batch_script).hexdigest(),
                "submission_state": "held-pending-trusted-admission",
                "placement_policy": "scheduler-selected",
                "sbatch_argv": list(plan.sbatch_argv),
                "sources": {
                    field: {
                        "path": str(getattr(self._configuration, f"{field}_path")),
                        "sha256": getattr(
                            self._configuration, f"{field}_sha256"
                        ),
                    }
                    for field in (
                        [
                            "apptainer",
                            "restart_input",
                            "shell",
                            "sif",
                            "srun",
                            "task_input",
                        ]
                    )
                },
            }
        )
        _write_once(plan.attempt_directory / "attempt-plan.json", plan_payload, 0o400)
        if _regular(plan.batch_script_path, "batch script") != plan.batch_script:
            raise LammpsWorkflowSchedulerLinuxError("batch script disagrees")
        receipt = self._scheduler(
            facts=facts,
            kind=ControllerSchedulerOperationKind.SUBMIT,
            target_job_id=None,
            command_path=self._configuration.sbatch_path,
            command_sha256=self._configuration.sbatch_sha256,
            argv=plan.sbatch_argv,
        )
        if _regular(plan.batch_script_path, "batch script") != plan.batch_script:
            raise LammpsWorkflowSchedulerLinuxError(
                "batch script changed during submission"
            )
        observation = receipt.observation
        if (
            getattr(observation, "outcome", None)
            is not ControllerSchedulerOperationOutcome.SUCCEEDED
        ):
            return LammpsBackendOutcome.failed(
                "attempt-submission-failed", payload=receipt.command_stderr
            )
        job_id = getattr(observation, "claimed_submitted_job_id", None)
        if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
            raise LammpsWorkflowSchedulerLinuxError(
                "scheduler submission job claim is invalid"
            )
        admission_request = ProductionNativeSlurmAdmissionRequest(
            run_id=facts.run_id,
            cluster_name=self._configuration.scheduler_cluster,
            job_id=job_id,
            step_number=0,
            attempt_ordinal=plan.ordinal,
            attempt_plan_sha256=hashlib.sha256(plan_payload).hexdigest(),
            nodes=plan.nodes,
            mpi_ranks=plan.mpi_ranks,
            cpus_per_task=facts.resources.cpus_per_task,
            memory_mib=facts.resources.memory_mib,
            time_limit_seconds=facts.resources.time_limit_seconds,
            plan_created_at_utc=datetime.now(timezone.utc).isoformat(
                timespec="microseconds"
            ).replace("+00:00", "Z"),
        )
        try:
            admission = self._admission_gateway(
                socket_path=self._configuration.admission_socket_path,
                request=admission_request,
                timeout_seconds=self._configuration.admission_timeout_seconds,
            )
        except ProductionNativeSlurmAdmissionError as exc:
            self._scheduler(
                facts=facts,
                kind=ControllerSchedulerOperationKind.CANCEL,
                target_job_id=job_id,
                command_path=self._configuration.scancel_path,
                command_sha256=self._configuration.scancel_sha256,
                argv=(str(self._configuration.scancel_path), str(job_id)),
            )
            return LammpsBackendOutcome.failed(
                "trusted-admission-failed", payload=str(exc).encode("utf-8")
            )
        expected_request_sha256 = hashlib.sha256(
            encode_production_native_slurm_admission_request(admission_request)
        ).hexdigest()
        if (
            not isinstance(admission, ProductionNativeSlurmAdmissionReceipt)
            or admission.run_id != facts.run_id
            or admission.cluster_name != self._configuration.scheduler_cluster
            or admission.job_id != job_id
            or admission.step_number != 0
            or admission.request_sha256 != expected_request_sha256
        ):
            self._scheduler(
                facts=facts,
                kind=ControllerSchedulerOperationKind.CANCEL,
                target_job_id=job_id,
                command_path=self._configuration.scancel_path,
                command_sha256=self._configuration.scancel_sha256,
                argv=(str(self._configuration.scancel_path), str(job_id)),
            )
            return LammpsBackendOutcome.failed(
                "trusted-admission-receipt-disagrees"
            )
        _write_once(
            plan.attempt_directory / "admission-receipt.json",
            _canonical(asdict(admission)),
            0o400,
        )
        attempt_id = f"slurm-job:{self._configuration.scheduler_cluster}:{job_id}"
        if attempt_id in self._attempts:
            raise LammpsWorkflowSchedulerLinuxError("scheduler job was already bound")
        self._attempts[attempt_id] = plan
        transitions = (
            ("approved-retry", "attempt-submitted")
            if recovery
            else ("attempt-submitted",)
        )
        return LammpsBackendOutcome.succeeded(
            "attempt-created",
            transitions=transitions,
            attempt_id=attempt_id,
            payload=receipt.command_stdout,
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
        if states <= _FAILURE_STATES:
            self._failed_attempts.add(attempt_id)
            trigger = "attempt-failed"
        elif states <= _ACTIVE_STATES:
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
        return LammpsBackendOutcome.succeeded(
            "attempt-observed",
            transitions=(trigger,),
            payload=receipt.command_stdout,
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
