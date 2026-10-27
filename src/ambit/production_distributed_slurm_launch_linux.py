"""Trusted Linux observation used by a Slurm task-post-fork launch hook."""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Callable

from .production_distributed_network_scope_linux import (
    observe_production_network_step_registration,
)
from .production_runtime_subject_linux import observe_production_runtime_subject
from .schemas.production_distributed_capture import ProductionDistributedCapturePlan
from .schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmTaskForkObservation,
)
from .schemas.production_runtime_subject import ProductionRuntimeSubject


class ProductionDistributedSlurmLaunchLinuxError(RuntimeError):
    """Raised when post-fork Linux identity cannot be bound exactly."""


SubjectObserver = Callable[..., ProductionRuntimeSubject]


def observe_production_slurm_task_post_fork(
    *,
    plan: ProductionDistributedCapturePlan,
    step_id: str,
    node_name: str,
    scheduler_job_id: int,
    local_task_id: int,
    task_pid: int,
    step_cgroup_path: Path,
    observed_at_utc: datetime,
    effective_uid: int | None = None,
    observed_host_name: str | None = None,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
    subject_observer: SubjectObserver = observe_production_runtime_subject,
) -> tuple[
    ProductionNetworkStepRegistration,
    ProductionSlurmTaskForkObservation,
]:
    """Bind one post-fork task lifetime to its exact Slurm step cgroup."""

    if (
        isinstance(local_task_id, bool)
        or not isinstance(local_task_id, int)
        or local_task_id < 0
    ):
        raise ProductionDistributedSlurmLaunchLinuxError(
            "local_task_id is invalid"
        )
    observed_subject: ProductionRuntimeSubject | None = None

    def capture_subject(**arguments: object) -> ProductionRuntimeSubject:
        nonlocal observed_subject
        result = subject_observer(**arguments)
        if not isinstance(result, ProductionRuntimeSubject):
            raise ProductionDistributedSlurmLaunchLinuxError(
                "subject observer result is invalid"
            )
        observed_subject = result
        return result

    try:
        registration = observe_production_network_step_registration(
            plan=plan,
            step_id=step_id,
            node_name=node_name,
            scheduler_job_id=scheduler_job_id,
            step_cgroup_path=step_cgroup_path,
            local_task_pids=(task_pid,),
            registered_at_utc=observed_at_utc,
            effective_uid=effective_uid,
            observed_host_name=observed_host_name,
            proc_root=proc_root,
            cgroup_root=cgroup_root,
            boot_id_path=boot_id_path,
            subject_observer=capture_subject,
        )
    except (RuntimeError, ValueError) as exc:
        if isinstance(exc, ProductionDistributedSlurmLaunchLinuxError):
            raise
        raise ProductionDistributedSlurmLaunchLinuxError(
            "post-fork task observation failed"
        ) from exc
    if observed_subject is None:
        raise ProductionDistributedSlurmLaunchLinuxError(
            "post-fork subject observation is absent"
        )
    lifetime_sha256 = hashlib.sha256(
        observed_subject.process_lifetime_identity.encode("ascii")
    ).hexdigest()
    if registration.subject_identity_sha256 != lifetime_sha256:
        raise ProductionDistributedSlurmLaunchLinuxError(
            "network and task lifetime identity disagree"
        )
    return registration, ProductionSlurmTaskForkObservation(
        run_id=plan.run_id,
        job_id=plan.job_id,
        step_id=step_id,
        node_name=node_name,
        local_task_id=local_task_id,
        task_pid=task_pid,
        boot_id=observed_subject.boot_id,
        process_start_ticks=observed_subject.process_start_ticks,
        step_cgroup_path=registration.step_cgroup_path,
        step_cgroup_id=registration.step_cgroup_id,
        process_lifetime_identity_sha256=lifetime_sha256,
        observed_at_utc=observed_at_utc,
    )
