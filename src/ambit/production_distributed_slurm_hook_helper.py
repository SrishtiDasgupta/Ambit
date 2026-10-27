"""Root-owned node-local spool boundary for Slurm launch hooks."""

from __future__ import annotations

import os
import stat
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .production_distributed_slurm_launch import (
    require_production_slurm_task_init_authorization,
)
from .production_distributed_slurm_launch_linux import (
    observe_production_slurm_task_post_fork,
    resolve_production_slurm_task_step_cgroup,
)
from .production_runtime_subject_linux import observe_production_runtime_subject
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
    ProductionSlurmTaskForkObservation,
)
from .schemas.production_runtime_subject import ProductionRuntimeSubject
from .storage.json_production_distributed_capture import (
    decode_production_distributed_capture_plan,
    production_distributed_capture_sha256,
)
from .storage.json_production_distributed_slurm_launch import (
    decode_production_distributed_slurm_launch_record,
    write_production_distributed_slurm_launch_record,
)
from .storage.json_production_distributed_network_scope import (
    write_production_distributed_network_scope_record,
)


_MAX_RECORD_BYTES = 1024 * 1024


class ProductionDistributedSlurmHookHelperError(RuntimeError):
    """Raised when node-local hook evidence or authorization is unsafe."""


@dataclass(frozen=True)
class ProductionSlurmHookSpool:
    """Validated paths for one root-owned job-step launch spool."""

    root: Path
    step: Path
    registrations: Path
    forks: Path
    authorizations: Path


def _trusted_directory(path: Path, trusted_uid: int) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionDistributedSlurmHookHelperError(
            f"trusted directory is unavailable: {path}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != trusted_uid
        or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
    ):
        raise ProductionDistributedSlurmHookHelperError(
            f"trusted directory is unsafe: {path}"
        )


def _trusted_bytes(path: Path, trusted_uid: int) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != trusted_uid
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            or before.st_size < 1
            or before.st_size > _MAX_RECORD_BYTES
        ):
            raise OSError("unsafe")
        payload = os.read(descriptor, _MAX_RECORD_BYTES + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedSlurmHookHelperError(
            f"trusted record is unavailable or unsafe: {path}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_size,
        item.st_mtime_ns, item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionDistributedSlurmHookHelperError(
            f"trusted record changed while read: {path}"
        )
    return payload


def production_slurm_hook_spool(
    *, coordination_root: Path, job_id: int, step_number: int, trusted_uid: int = 0
) -> ProductionSlurmHookSpool:
    """Validate the pre-created root-owned spool for one exact step."""

    if (
        not isinstance(coordination_root, Path)
        or not coordination_root.is_absolute()
        or coordination_root == Path("/")
        or ".." in coordination_root.parts
        or isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id < 1
        or isinstance(step_number, bool)
        or not isinstance(step_number, int)
        or step_number < 0
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "hook spool identity is invalid"
        )
    step = coordination_root / f"job_{job_id}" / f"step_{step_number}"
    result = ProductionSlurmHookSpool(
        root=coordination_root,
        step=step,
        registrations=step / "registrations",
        forks=step / "forks",
        authorizations=step / "authorizations",
    )
    for path in (
        result.root, result.step.parent, result.step, result.registrations,
        result.forks, result.authorizations,
    ):
        _trusted_directory(path, trusted_uid)
    return result


def _plan(spool: ProductionSlurmHookSpool, trusted_uid: int) -> tuple[
    ProductionDistributedCapturePlan, str
]:
    payload = _trusted_bytes(spool.step / "plan.json", trusted_uid)
    try:
        plan = decode_production_distributed_capture_plan(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted distributed plan is invalid"
        ) from exc
    return plan, production_distributed_capture_sha256(plan)


def publish_production_slurm_post_fork(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    local_task_id: int,
    task_pid: int,
    observed_at_utc: datetime,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
    observed_host_name: str | None = None,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
    subject_observer: Callable[..., ProductionRuntimeSubject] = (
        observe_production_runtime_subject
    ),
) -> ProductionSlurmTaskForkObservation:
    """Publish write-once local registration and fork evidence."""

    uid = os.geteuid() if effective_uid is None else effective_uid
    if uid != 0:
        raise ProductionDistributedSlurmHookHelperError(
            "hook helper must cross the trusted root boundary"
        )
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    plan, _ = _plan(spool, trusted_uid)
    if plan.job_id != job_id:
        raise ProductionDistributedSlurmHookHelperError(
            "spool plan disagrees with scheduler job"
        )
    step_id = f"{job_id}.{step_number}"
    step_cgroup = resolve_production_slurm_task_step_cgroup(
        task_pid=task_pid,
        job_id=job_id,
        step_id=step_id,
        proc_root=proc_root,
        cgroup_root=cgroup_root,
    )
    node_name = os.uname().nodename if observed_host_name is None else observed_host_name
    registration, fork = observe_production_slurm_task_post_fork(
        plan=plan,
        step_id=step_id,
        node_name=node_name,
        scheduler_job_id=job_id,
        local_task_id=local_task_id,
        task_pid=task_pid,
        step_cgroup_path=step_cgroup,
        observed_at_utc=observed_at_utc,
        effective_uid=uid,
        observed_host_name=node_name,
        proc_root=proc_root,
        cgroup_root=cgroup_root,
        boot_id_path=boot_id_path,
        subject_observer=subject_observer,
    )
    write_production_distributed_network_scope_record(
        spool.registrations / f"{node_name}.json", registration
    )
    write_production_distributed_slurm_launch_record(
        spool.forks / f"{node_name}.{local_task_id}.json", fork
    )
    return fork


def await_production_slurm_task_authorization(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    local_task_id: int,
    task_pid: int,
    timeout_seconds: float,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
    observed_host_name: str | None = None,
) -> ProductionSlurmNodeTaskAuthorization:
    """Consume only a matching write-once coordinator authorization."""

    uid = os.geteuid() if effective_uid is None else effective_uid
    if uid != 0 or timeout_seconds <= 0 or timeout_seconds > 300:
        raise ProductionDistributedSlurmHookHelperError(
            "authorization wait boundary is invalid"
        )
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    plan, plan_sha256 = _plan(spool, trusted_uid)
    node_name = os.uname().nodename if observed_host_name is None else observed_host_name
    fork_path = spool.forks / f"{node_name}.{local_task_id}.json"
    try:
        fork = decode_production_distributed_slurm_launch_record(
            _trusted_bytes(fork_path, trusted_uid)
        )
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted task fork record is invalid"
        ) from exc
    if not isinstance(fork, ProductionSlurmTaskForkObservation):
        raise ProductionDistributedSlurmHookHelperError(
            "trusted task fork record has the wrong type"
        )
    if (
        plan.job_id != job_id
        or fork.step_id != f"{job_id}.{step_number}"
        or fork.task_pid != task_pid
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "task fork disagrees with the scheduler callback"
        )
    authorization_path = spool.authorizations / f"{node_name}.{local_task_id}.json"
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            payload = _trusted_bytes(authorization_path, trusted_uid)
            break
        except ProductionDistributedSlurmHookHelperError:
            try:
                authorization_path.lstat()
            except FileNotFoundError:
                pass
            except OSError:
                raise
            else:
                raise
            if time.monotonic() >= deadline:
                raise ProductionDistributedSlurmHookHelperError(
                    "task authorization was not published before the deadline"
                ) from None
            time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))
    try:
        authorization = decode_production_distributed_slurm_launch_record(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted task authorization is invalid"
        ) from exc
    if not isinstance(authorization, ProductionSlurmNodeTaskAuthorization):
        raise ProductionDistributedSlurmHookHelperError(
            "trusted task authorization has the wrong type"
        )
    if authorization.plan_sha256 != plan_sha256:
        raise ProductionDistributedSlurmHookHelperError(
            "task authorization plan digest disagrees"
        )
    require_production_slurm_task_init_authorization(
        authorization=authorization,
        task_fork=fork,
    )
    return authorization
