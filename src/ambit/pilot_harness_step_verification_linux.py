"""Read-only Linux and Slurm observation for explicit-step verification."""

from __future__ import annotations

import enum
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol

from .pilot_harness_job_verification_linux import (
    DefaultPilotHarnessJobLinuxSystem,
    PilotHarnessCommandResult,
    PilotHarnessJobLinuxObservationError,
    _cgroup_path,
    _start_ticks,
    _uids,
)
from .pilot_harness_step_verification import (
    PilotHarnessStepDisposition,
    PilotHarnessStepProcessObservation,
    PilotHarnessStepSchedulerObservation,
    PilotHarnessStepVerificationResult,
    evaluate_pilot_harness_step,
)
from .pilot_parent_identity_linux import (
    PilotParentIdentityCapture,
    PilotParentIdentityLinuxError,
    collect_stable_parent_identity,
    parse_process_stat_identity,
    verified_job_root_cgroup_path,
)
from .schemas.pilot_barrier import PilotBarrierRecord


class PilotHarnessStepObservationFailureCode(str, enum.Enum):
    SCONTROL_EXECUTION_FAILED = "scontrol-execution-failed"
    SCONTROL_EXIT_NONZERO = "scontrol-exit-nonzero"
    SCONTROL_PAYLOAD_INVALID = "scontrol-payload-invalid"
    PROCESS_OBSERVATION_FAILED = "process-observation-failed"
    PROCESS_CHANGED = "process-changed"


@dataclass(frozen=True)
class PilotHarnessStepObservationFailureAttempt:
    local_node_name: str
    local_boot_id: str
    command_argv: tuple[str, ...]
    command_exit_code: int | None
    command_stdout: bytes
    command_stderr: bytes
    process_status: bytes | None
    process_stat_before: bytes | None
    process_cgroup: bytes | None
    process_stat_after: bytes | None
    failure_code: PilotHarnessStepObservationFailureCode


class PilotHarnessStepLinuxObservationError(RuntimeError):
    """Raised when trusted explicit-step facts cannot be collected safely."""

    def __init__(
        self,
        message: str,
        *,
        attempt: PilotHarnessStepObservationFailureAttempt | None = None,
    ) -> None:
        super().__init__(message)
        self.attempt = attempt


class PilotHarnessStepLinuxSystem(Protocol):
    def hostname(self) -> str: ...
    def read_boot_id(self) -> str: ...
    def run(self, argv: tuple[str, ...], timeout_seconds: int) -> PilotHarnessCommandResult: ...
    def read_process_uids(self, pid: int) -> bytes: ...
    def read_process_stat(self, pid: int) -> bytes: ...
    def read_process_cgroup(self, pid: int) -> bytes: ...
    def read_cgroup_id(self, cgroup_path: str) -> int: ...
    def read_process_executable(self, pid: int) -> bytes: ...


class DefaultPilotHarnessStepLinuxSystem:
    """Translate the shared read-only Linux primitives into this boundary's error."""

    def __init__(self) -> None:
        self._system = DefaultPilotHarnessJobLinuxSystem()

    def _call(self, method: str, *arguments):
        try:
            return getattr(self._system, method)(*arguments)
        except PilotHarnessJobLinuxObservationError as exc:
            raise PilotHarnessStepLinuxObservationError(str(exc)) from exc

    def hostname(self) -> str:
        return self._call("hostname")

    def read_boot_id(self) -> str:
        return self._call("read_boot_id")

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> PilotHarnessCommandResult:
        return self._call("run", argv, timeout_seconds)

    def read_process_uids(self, pid: int) -> bytes:
        return self._call("read_process_uids", pid)

    def read_process_stat(self, pid: int) -> bytes:
        return self._call("read_process_stat", pid)

    def read_process_cgroup(self, pid: int) -> bytes:
        return self._call("read_process_cgroup", pid)

    def read_cgroup_id(self, cgroup_path: str) -> int:
        return self._call("read_cgroup_id", cgroup_path)

    def read_process_executable(self, pid: int) -> bytes:
        return self._call("read_process_executable", pid)


@dataclass(frozen=True)
class PilotHarnessLinuxStepVerificationCapture:
    local_node_name: str
    local_boot_id: str
    command_argv: tuple[str, ...]
    command_stdout: bytes
    command_stderr: bytes
    scheduler: PilotHarnessStepSchedulerObservation
    process: PilotHarnessStepProcessObservation | None
    process_status: bytes | None
    process_stat_before: bytes | None
    process_cgroup: bytes | None
    process_stat_after: bytes | None
    result: PilotHarnessStepVerificationResult
    parent_identity: PilotParentIdentityCapture | None = None


def _mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise PilotHarnessStepLinuxObservationError(f"{field} must be an object")
    return value


def _scheduler_observation(payload: bytes) -> PilotHarnessStepSchedulerObservation:
    try:
        root = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PilotHarnessStepLinuxObservationError(
            "scontrol step output is not valid JSON"
        ) from exc
    root_object = _mapping(root, "scontrol step output")
    steps = root_object.get("steps")
    errors = root_object.get("errors")
    warnings = root_object.get("warnings")
    if (
        not isinstance(steps, list)
        or len(steps) != 1
        or not isinstance(errors, list)
        or errors
        or not isinstance(warnings, list)
    ):
        raise PilotHarnessStepLinuxObservationError(
            "scontrol output does not contain one error-free step"
        )
    step = _mapping(steps[0], "scontrol step")
    cluster = step.get("cluster")
    step_id = step.get("id")
    nodes = step.get("nodes")
    states = step.get("state")
    if not isinstance(cluster, str) or not cluster:
        raise PilotHarnessStepLinuxObservationError("step cluster is invalid")
    if not isinstance(step_id, str) or "." not in step_id:
        raise PilotHarnessStepLinuxObservationError("step id is invalid")
    try:
        job_id = int(step_id.split(".", 1)[0])
    except ValueError as exc:
        raise PilotHarnessStepLinuxObservationError("step job id is invalid") from exc
    if job_id <= 0:
        raise PilotHarnessStepLinuxObservationError("step job id is invalid")
    if not isinstance(nodes, str) or not nodes:
        raise PilotHarnessStepLinuxObservationError("step nodes is invalid")
    if (
        not isinstance(states, list)
        or not states
        or any(not isinstance(item, str) or not item for item in states)
    ):
        raise PilotHarnessStepLinuxObservationError("step state is invalid")
    return PilotHarnessStepSchedulerObservation(
        cluster,
        job_id,
        step_id,
        (nodes,),
        tuple(states),
    )


def collect_pilot_harness_linux_step_verification(
    *,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    expected_cluster_name: str,
    verified_job_uid: int,
    scontrol_path: Path,
    command_timeout_seconds: int,
    system: PilotHarnessStepLinuxSystem | None = None,
) -> PilotHarnessLinuxStepVerificationCapture:
    """Collect the exact step query and stable local process identity."""

    command = Path(scontrol_path)
    if not command.is_absolute():
        raise PilotHarnessStepLinuxObservationError(
            "scontrol_path must be absolute"
        )
    if (
        isinstance(command_timeout_seconds, bool)
        or not isinstance(command_timeout_seconds, int)
        or command_timeout_seconds <= 0
        or command_timeout_seconds > 60
    ):
        raise PilotHarnessStepLinuxObservationError(
            "command timeout must be between 1 and 60 seconds"
        )
    step_id = step_ready.subject.step_id
    if step_id is None:
        raise PilotHarnessStepLinuxObservationError("step-ready lacks a step id")
    operations = system or DefaultPilotHarnessStepLinuxSystem()
    local_node = operations.hostname()
    local_boot = operations.read_boot_id()
    argv = (str(command), "--json", "show", "step", step_id)
    try:
        command_result = operations.run(argv, command_timeout_seconds)
    except PilotHarnessStepLinuxObservationError as exc:
        attempt = PilotHarnessStepObservationFailureAttempt(
            local_node,
            local_boot,
            argv,
            None,
            b"",
            b"",
            None,
            None,
            None,
            None,
            PilotHarnessStepObservationFailureCode.SCONTROL_EXECUTION_FAILED,
        )
        raise PilotHarnessStepLinuxObservationError(
            "trusted step query could not complete", attempt=attempt
        ) from exc
    if command_result.returncode != 0:
        attempt = PilotHarnessStepObservationFailureAttempt(
            local_node,
            local_boot,
            argv,
            command_result.returncode,
            command_result.stdout,
            command_result.stderr,
            None,
            None,
            None,
            None,
            PilotHarnessStepObservationFailureCode.SCONTROL_EXIT_NONZERO,
        )
        raise PilotHarnessStepLinuxObservationError(
            "trusted step query failed", attempt=attempt
        )
    try:
        scheduler = _scheduler_observation(command_result.stdout)
    except PilotHarnessStepLinuxObservationError as exc:
        attempt = PilotHarnessStepObservationFailureAttempt(
            local_node,
            local_boot,
            argv,
            command_result.returncode,
            command_result.stdout,
            command_result.stderr,
            None,
            None,
            None,
            None,
            PilotHarnessStepObservationFailureCode.SCONTROL_PAYLOAD_INVALID,
        )
        raise PilotHarnessStepLinuxObservationError(str(exc), attempt=attempt) from exc

    process = None
    process_status = None
    process_stat_before = None
    process_cgroup = None
    process_stat_after = None
    parent_identity = None
    if step_ready.subject.node_name == local_node:
        try:
            process_stat_before = operations.read_process_stat(step_ready.subject.pid)
            first_identity = parse_process_stat_identity(process_stat_before)
            first_start = first_identity.start_ticks
            process_status = operations.read_process_uids(step_ready.subject.pid)
            user_ids = _uids(process_status)
            process_cgroup = operations.read_process_cgroup(step_ready.subject.pid)
            cgroup_path = _cgroup_path(process_cgroup)
            cgroup_id = operations.read_cgroup_id(cgroup_path)
            job_root = verified_job_root_cgroup_path(
                cgroup_path, step_ready.subject.job_id
            )
            parent_identity = collect_stable_parent_identity(
                child_pid=step_ready.subject.pid,
                child_stat=process_stat_before,
                job_root_cgroup_path=job_root,
                system=operations,
            )
            process_stat_after = operations.read_process_stat(step_ready.subject.pid)
            second_identity = parse_process_stat_identity(process_stat_after)
            second_start = second_identity.start_ticks
        except (
            PilotHarnessStepLinuxObservationError,
            PilotHarnessJobLinuxObservationError,
            PilotParentIdentityLinuxError,
        ) as exc:
            attempt = PilotHarnessStepObservationFailureAttempt(
                local_node,
                local_boot,
                argv,
                command_result.returncode,
                command_result.stdout,
                command_result.stderr,
                process_status,
                process_stat_before,
                process_cgroup,
                process_stat_after,
                PilotHarnessStepObservationFailureCode.PROCESS_OBSERVATION_FAILED,
            )
            raise PilotHarnessStepLinuxObservationError(str(exc), attempt=attempt) from exc
        if first_identity != second_identity:
            attempt = PilotHarnessStepObservationFailureAttempt(
                local_node,
                local_boot,
                argv,
                command_result.returncode,
                command_result.stdout,
                command_result.stderr,
                process_status,
                process_stat_before,
                process_cgroup,
                process_stat_after,
                PilotHarnessStepObservationFailureCode.PROCESS_CHANGED,
            )
            raise PilotHarnessStepLinuxObservationError(
                "step process identity changed during observation",
                attempt=attempt,
            )
        process = PilotHarnessStepProcessObservation(
            step_ready.subject.pid,
            user_ids,
            first_start,
            cgroup_path,
            cgroup_id,
        )

    result = evaluate_pilot_harness_step(
        job_ready=job_ready,
        step_ready=step_ready,
        scheduler=scheduler,
        process=process,
        expected_cluster_name=expected_cluster_name,
        verified_job_uid=verified_job_uid,
        local_node_name=local_node,
        local_boot_id=local_boot,
    )
    return PilotHarnessLinuxStepVerificationCapture(
        local_node,
        local_boot,
        argv,
        command_result.stdout,
        command_result.stderr,
        scheduler,
        process,
        process_status,
        process_stat_before,
        process_cgroup,
        process_stat_after,
        result,
        (
            parent_identity
            if result.disposition is PilotHarnessStepDisposition.STEP_VERIFIED
            else None
        ),
    )
