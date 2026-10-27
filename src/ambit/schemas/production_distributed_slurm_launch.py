"""Contracts for fail-closed Slurm task launch authorization."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath


PRODUCTION_DISTRIBUTED_SLURM_LAUNCH_SCHEMA_V01 = (
    "ambit.production-distributed-slurm-launch/v0.1"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_STEP_ID = re.compile(r"^[1-9][0-9]{0,19}[.][0-9]{1,10}$")


class ProductionDistributedSlurmLaunchValidationError(ValueError):
    """Raised when a task-fork or launch authorization is incomplete."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionDistributedSlurmLaunchValidationError(
            f"{field} must be SHA-256"
        )


def _identity(
    run_id: object, job_id: object, step_id: object, node_name: object
) -> None:
    if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
        raise ProductionDistributedSlurmLaunchValidationError("run_id is invalid")
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
        raise ProductionDistributedSlurmLaunchValidationError("job_id is invalid")
    if not isinstance(step_id, str) or _STEP_ID.fullmatch(step_id) is None:
        raise ProductionDistributedSlurmLaunchValidationError("step_id is invalid")
    if int(step_id.split(".", 1)[0]) != job_id:
        raise ProductionDistributedSlurmLaunchValidationError(
            "step_id disagrees with job_id"
        )
    if not isinstance(node_name, str) or _NAME.fullmatch(node_name) is None:
        raise ProductionDistributedSlurmLaunchValidationError(
            "node_name is invalid"
        )


def _positive_int(value: object, field: str, *, allow_zero: bool = False) -> None:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ProductionDistributedSlurmLaunchValidationError(f"{field} is invalid")


def _utc(value: object, field: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise ProductionDistributedSlurmLaunchValidationError(
            f"{field} must use UTC"
        )


@dataclass(frozen=True)
class ProductionSlurmTaskForkObservation:
    """Stable process-lifetime identity observed after fork and before exec."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    local_task_id: int
    task_pid: int
    boot_id: str
    process_start_ticks: int
    step_cgroup_path: str
    step_cgroup_id: int
    process_lifetime_identity_sha256: str
    observed_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_SLURM_LAUNCH_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_SLURM_LAUNCH_SCHEMA_V01:
            raise ProductionDistributedSlurmLaunchValidationError(
                "unsupported Slurm launch schema"
            )
        _identity(self.run_id, self.job_id, self.step_id, self.node_name)
        _positive_int(self.local_task_id, "local_task_id", allow_zero=True)
        _positive_int(self.task_pid, "task_pid")
        try:
            parsed_boot = uuid.UUID(self.boot_id)
        except (AttributeError, TypeError, ValueError) as exc:
            raise ProductionDistributedSlurmLaunchValidationError(
                "boot_id is invalid"
            ) from exc
        if str(parsed_boot) != self.boot_id:
            raise ProductionDistributedSlurmLaunchValidationError(
                "boot_id is invalid"
            )
        _positive_int(self.process_start_ticks, "process_start_ticks")
        path = PurePosixPath(self.step_cgroup_path)
        if (
            not isinstance(self.step_cgroup_path, str)
            or not path.is_absolute()
            or path.as_posix() != self.step_cgroup_path
            or ".." in path.parts
            or path.parts.count(f"job_{self.job_id}") != 1
            or path.parts.count(f"step_{self.step_id.split('.', 1)[1]}") != 1
        ):
            raise ProductionDistributedSlurmLaunchValidationError(
                "step_cgroup_path is invalid"
            )
        _positive_int(self.step_cgroup_id, "step_cgroup_id")
        _digest(
            self.process_lifetime_identity_sha256,
            "process_lifetime_identity_sha256",
        )
        _utc(self.observed_at_utc, "observed_at_utc")


@dataclass(frozen=True)
class ProductionSlurmNodeTaskAuthorization:
    """Positive authorization consumed immediately before one task exec."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    local_task_id: int
    task_pid: int
    step_cgroup_id: int
    process_lifetime_identity_sha256: str
    plan_sha256: str
    allocation_authorization_sha256: str
    network_scope_admission_sha256: str
    task_fork_set_sha256: str
    authorized_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_SLURM_LAUNCH_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_SLURM_LAUNCH_SCHEMA_V01:
            raise ProductionDistributedSlurmLaunchValidationError(
                "unsupported Slurm launch schema"
            )
        _identity(self.run_id, self.job_id, self.step_id, self.node_name)
        _positive_int(self.local_task_id, "local_task_id", allow_zero=True)
        _positive_int(self.task_pid, "task_pid")
        _positive_int(self.step_cgroup_id, "step_cgroup_id")
        for field in (
            "process_lifetime_identity_sha256",
            "plan_sha256",
            "allocation_authorization_sha256",
            "network_scope_admission_sha256",
            "task_fork_set_sha256",
        ):
            _digest(getattr(self, field), field)
        _utc(self.authorized_at_utc, "authorized_at_utc")
