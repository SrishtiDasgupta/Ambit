"""Trusted Linux observation used by a Slurm task-post-fork launch hook."""

from __future__ import annotations

import hashlib
import os
import stat
from datetime import datetime
from pathlib import Path, PurePosixPath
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


def resolve_production_slurm_task_step_cgroup(
    *,
    task_pid: int,
    job_id: int,
    step_id: str,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
) -> Path:
    """Resolve one task's exact unified Slurm step cgroup without symlinks."""

    if (
        isinstance(task_pid, bool)
        or not isinstance(task_pid, int)
        or task_pid < 1
        or isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id < 1
        or not isinstance(step_id, str)
        or step_id != f"{job_id}.{step_id.partition('.')[2]}"
        or not step_id.partition(".")[2].isdigit()
    ):
        raise ProductionDistributedSlurmLaunchLinuxError(
            "scheduler task identity is invalid"
        )
    source = proc_root / str(task_pid) / "cgroup"
    descriptor = -1
    try:
        descriptor = os.open(
            source,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > 64 * 1024:
            raise OSError("unsafe")
        payload = os.read(descriptor, 64 * 1024 + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedSlurmLaunchLinuxError(
            "task cgroup membership is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if (
        len(payload) > 64 * 1024
        or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    ):
        raise ProductionDistributedSlurmLaunchLinuxError(
            "task cgroup membership changed while read"
        )
    try:
        lines = payload.decode("ascii").strip().splitlines()
        if len(lines) != 1:
            raise ValueError("lines")
        hierarchy, controllers, raw_path = lines[0].split(":", 2)
        membership = PurePosixPath(raw_path)
        step_number = step_id.split(".", 1)[1]
        if (
            hierarchy != "0"
            or controllers
            or not membership.is_absolute()
            or membership.as_posix() != raw_path
            or ".." in membership.parts
            or membership.parts.count(f"job_{job_id}") != 1
            or membership.parts.count(f"step_{step_number}") != 1
        ):
            raise ValueError("membership")
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProductionDistributedSlurmLaunchLinuxError(
            "task is not in the exact Slurm step cgroup"
        ) from exc
    if cgroup_root.is_symlink() or not cgroup_root.is_dir():
        raise ProductionDistributedSlurmLaunchLinuxError(
            "cgroup root is unavailable or unsafe"
        )
    target = cgroup_root.joinpath(*membership.parts[1:])
    try:
        metadata = target.lstat()
    except OSError as exc:
        raise ProductionDistributedSlurmLaunchLinuxError(
            "task step cgroup is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionDistributedSlurmLaunchLinuxError(
            "task step cgroup is unsafe"
        )
    return target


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
    ProductionRuntimeSubject,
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
    fork = ProductionSlurmTaskForkObservation(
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
    return registration, fork, observed_subject
