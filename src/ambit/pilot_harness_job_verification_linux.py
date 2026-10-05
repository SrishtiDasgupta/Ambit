"""Read-only Linux and Slurm observation for pilot job verification."""

from __future__ import annotations

import json
import os
import socket
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol

from .pilot_harness_job_verification import (
    PilotHarnessJobProcessObservation,
    PilotHarnessJobSchedulerObservation,
    PilotHarnessJobVerificationResult,
    evaluate_pilot_harness_job,
)
from .schemas.pilot_barrier import PilotBarrierRecord
from .slurm_snapshot_collector import SlurmCommandResult


class PilotHarnessJobLinuxObservationError(RuntimeError):
    """Raised when trusted job-verification facts cannot be collected safely."""


class PilotHarnessJobLinuxSystem(Protocol):
    def hostname(self) -> str: ...

    def read_boot_id(self) -> str: ...

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult: ...

    def read_process_uids(self, pid: int) -> bytes: ...

    def read_process_stat(self, pid: int) -> bytes: ...

    def read_process_cgroup(self, pid: int) -> bytes: ...

    def read_cgroup_id(self, cgroup_path: str) -> int: ...


class DefaultPilotHarnessJobLinuxSystem:
    """Narrow production adapter; it performs no write or state-changing action."""

    def hostname(self) -> str:
        return socket.gethostname()

    def read_boot_id(self) -> str:
        try:
            return Path("/proc/sys/kernel/random/boot_id").read_text(
                encoding="ascii"
            ).strip()
        except (OSError, UnicodeError) as exc:
            raise PilotHarnessJobLinuxObservationError(
                "cannot read local boot ID"
            ) from exc

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult:
        try:
            completed = subprocess.run(
                argv,
                check=False,
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_seconds,
                env={"LANG": "C", "LC_ALL": "C", "PATH": "/usr/bin:/bin"},
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PilotHarnessJobLinuxObservationError(
                "trusted scontrol command could not complete"
            ) from exc
        return SlurmCommandResult(
            completed.returncode,
            completed.stdout,
            completed.stderr,
        )

    def read_process_uids(self, pid: int) -> bytes:
        return self._read_proc(pid, "status", 1_048_576)

    def read_process_stat(self, pid: int) -> bytes:
        return self._read_proc(pid, "stat", 1_048_576)

    def read_process_cgroup(self, pid: int) -> bytes:
        return self._read_proc(pid, "cgroup", 1_048_576)

    def read_cgroup_id(self, cgroup_path: str) -> int:
        target = Path("/sys/fs/cgroup") / cgroup_path.removeprefix("/")
        try:
            metadata = os.stat(target, follow_symlinks=False)
        except OSError as exc:
            raise PilotHarnessJobLinuxObservationError(
                "cannot inspect process cgroup"
            ) from exc
        if not stat.S_ISDIR(metadata.st_mode) or metadata.st_ino <= 0:
            raise PilotHarnessJobLinuxObservationError(
                "process cgroup is not a real directory"
            )
        return metadata.st_ino

    @staticmethod
    def _read_proc(pid: int, name: str, maximum: int) -> bytes:
        path = Path("/proc") / str(pid) / name
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(path, flags)
            with os.fdopen(descriptor, "rb") as handle:
                payload = handle.read(maximum + 1)
        except OSError as exc:
            raise PilotHarnessJobLinuxObservationError(
                f"cannot read process {name}"
            ) from exc
        if not payload or len(payload) > maximum:
            raise PilotHarnessJobLinuxObservationError(
                f"process {name} has invalid size"
            )
        return payload


@dataclass(frozen=True)
class PilotHarnessLinuxJobVerificationCapture:
    local_node_name: str
    local_boot_id: str
    command_argv: tuple[str, ...]
    command_stdout: bytes
    command_stderr: bytes
    scheduler: PilotHarnessJobSchedulerObservation
    process: PilotHarnessJobProcessObservation | None
    process_status: bytes | None
    process_stat_before: bytes | None
    process_cgroup: bytes | None
    process_stat_after: bytes | None
    result: PilotHarnessJobVerificationResult


def _mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise PilotHarnessJobLinuxObservationError(f"{field} must be an object")
    return value


def _scheduler_observation(
    payload: bytes,
) -> PilotHarnessJobSchedulerObservation:
    try:
        root = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PilotHarnessJobLinuxObservationError(
            "scontrol output is not valid JSON"
        ) from exc
    root_object = _mapping(root, "scontrol output")
    jobs = root_object.get("jobs")
    errors = root_object.get("errors")
    warnings = root_object.get("warnings")
    if (
        not isinstance(jobs, list)
        or len(jobs) != 1
        or not isinstance(errors, list)
        or errors
        or not isinstance(warnings, list)
    ):
        raise PilotHarnessJobLinuxObservationError(
            "scontrol output does not contain one error-free job"
        )
    job = _mapping(jobs[0], "scontrol job")
    cluster = job.get("cluster")
    job_id = job.get("job_id")
    user_id = job.get("user_id")
    nodes = job.get("nodes")
    states = job.get("job_state")
    if not isinstance(cluster, str) or not cluster:
        raise PilotHarnessJobLinuxObservationError("scontrol cluster is invalid")
    for value, field in ((job_id, "job_id"), (user_id, "user_id")):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise PilotHarnessJobLinuxObservationError(
                f"scontrol {field} is invalid"
            )
    if not isinstance(nodes, str) or not nodes:
        raise PilotHarnessJobLinuxObservationError("scontrol nodes is invalid")
    if (
        not isinstance(states, list)
        or not states
        or any(not isinstance(item, str) or not item for item in states)
    ):
        raise PilotHarnessJobLinuxObservationError(
            "scontrol job_state is invalid"
        )
    assert isinstance(job_id, int) and isinstance(user_id, int)
    return PilotHarnessJobSchedulerObservation(
        cluster_name=cluster,
        job_id=job_id,
        user_id=user_id,
        node_names=(nodes,),
        native_states=tuple(states),
    )


def _uids(payload: bytes) -> tuple[int, int, int, int]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise PilotHarnessJobLinuxObservationError(
            "process status is not ASCII"
        ) from exc
    matches = [line for line in lines if line.startswith("Uid:")]
    if len(matches) != 1:
        raise PilotHarnessJobLinuxObservationError(
            "process status must contain exactly one Uid line"
        )
    fields = matches[0].split()
    try:
        values = tuple(int(field) for field in fields[1:])
    except ValueError as exc:
        raise PilotHarnessJobLinuxObservationError(
            "process Uid values are invalid"
        ) from exc
    if len(values) != 4 or any(value <= 0 for value in values):
        raise PilotHarnessJobLinuxObservationError(
            "process Uid line must contain four positive values"
        )
    return values  # type: ignore[return-value]


def _cgroup_path(payload: bytes) -> str:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise PilotHarnessJobLinuxObservationError(
            "process cgroup is not ASCII"
        ) from exc
    unified = [line[3:] for line in lines if line.startswith("0::")]
    if len(unified) != 1 or not unified[0].startswith("/"):
        raise PilotHarnessJobLinuxObservationError(
            "process cgroup must contain one unified cgroup path"
        )
    return unified[0]


def _start_ticks(payload: bytes) -> int:
    try:
        text = payload.decode("ascii")
        close = text.rfind(")")
        if close < 0:
            raise ValueError("missing process name terminator")
        fields = text[close + 1 :].split()
        value = int(fields[19])
    except (UnicodeError, ValueError, IndexError) as exc:
        raise PilotHarnessJobLinuxObservationError(
            "process stat has no valid start ticks"
        ) from exc
    if value <= 0:
        raise PilotHarnessJobLinuxObservationError(
            "process start ticks are not positive"
        )
    return value


def collect_pilot_harness_linux_job_verification(
    *,
    ready: PilotBarrierRecord,
    expected_cluster_name: str,
    expected_submitter_uid: int,
    eligible_nodes: tuple[str, ...],
    scontrol_path: Path,
    command_timeout_seconds: int,
    system: PilotHarnessJobLinuxSystem | None = None,
) -> PilotHarnessLinuxJobVerificationCapture:
    """Collect independent scheduler and local-process facts, then evaluate them."""

    command = Path(scontrol_path)
    if not command.is_absolute():
        raise PilotHarnessJobLinuxObservationError(
            "scontrol_path must be absolute"
        )
    if (
        isinstance(command_timeout_seconds, bool)
        or not isinstance(command_timeout_seconds, int)
        or command_timeout_seconds <= 0
        or command_timeout_seconds > 60
    ):
        raise PilotHarnessJobLinuxObservationError(
            "command timeout must be between 1 and 60 seconds"
        )
    operations = system or DefaultPilotHarnessJobLinuxSystem()
    local_node = operations.hostname()
    local_boot = operations.read_boot_id()
    argv = (
        str(command),
        "--json",
        "show",
        "job",
        str(ready.subject.job_id),
    )
    command_result = operations.run(argv, command_timeout_seconds)
    if command_result.returncode != 0:
        raise PilotHarnessJobLinuxObservationError(
            "trusted scontrol command failed"
        )
    scheduler = _scheduler_observation(command_result.stdout)

    process = None
    process_status = None
    process_stat_before = None
    process_cgroup = None
    process_stat_after = None
    if ready.subject.node_name == local_node:
        process_stat_before = operations.read_process_stat(ready.subject.pid)
        first_start = _start_ticks(process_stat_before)
        process_status = operations.read_process_uids(ready.subject.pid)
        user_ids = _uids(process_status)
        process_cgroup = operations.read_process_cgroup(ready.subject.pid)
        cgroup_path = _cgroup_path(process_cgroup)
        cgroup_id = operations.read_cgroup_id(cgroup_path)
        process_stat_after = operations.read_process_stat(ready.subject.pid)
        second_start = _start_ticks(process_stat_after)
        if first_start != second_start:
            raise PilotHarnessJobLinuxObservationError(
                "process identity changed during observation"
            )
        process = PilotHarnessJobProcessObservation(
            pid=ready.subject.pid,
            user_ids=user_ids,
            process_start_ticks=first_start,
            cgroup_path=cgroup_path,
            cgroup_id=cgroup_id,
        )

    result = evaluate_pilot_harness_job(
        ready=ready,
        scheduler=scheduler,
        process=process,
        expected_cluster_name=expected_cluster_name,
        expected_submitter_uid=expected_submitter_uid,
        eligible_nodes=eligible_nodes,
        local_node_name=local_node,
        local_boot_id=local_boot,
    )
    return PilotHarnessLinuxJobVerificationCapture(
        local_node_name=local_node,
        local_boot_id=local_boot,
        command_argv=argv,
        command_stdout=command_result.stdout,
        command_stderr=command_result.stderr,
        scheduler=scheduler,
        process=process,
        process_status=process_status,
        process_stat_before=process_stat_before,
        process_cgroup=process_cgroup,
        process_stat_after=process_stat_after,
        result=result,
    )
