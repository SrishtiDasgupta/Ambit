"""Trusted Linux observation for one exact distributed network step scope."""

from __future__ import annotations

import os
import stat
import hashlib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .production_runtime_subject_linux import observe_production_runtime_subject
from .schemas.production_distributed_capture import ProductionDistributedCapturePlan
from .schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from .schemas.production_runtime_subject import ProductionRuntimeSubject


class ProductionDistributedNetworkScopeLinuxError(RuntimeError):
    """Raised when Linux cannot prove the exact single-subject step boundary."""


SubjectObserver = Callable[..., ProductionRuntimeSubject]


def observe_production_network_step_registration(
    *,
    plan: ProductionDistributedCapturePlan,
    step_id: str,
    node_name: str,
    scheduler_job_id: int,
    step_cgroup_path: Path,
    local_task_pids: tuple[int, ...],
    registered_at_utc: datetime,
    effective_uid: int | None = None,
    observed_host_name: str | None = None,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
    subject_observer: SubjectObserver = observe_production_runtime_subject,
) -> ProductionNetworkStepRegistration:
    """Bind one local task to the exact Slurm step cgroup before network start."""

    if not isinstance(plan, ProductionDistributedCapturePlan):
        raise ProductionDistributedNetworkScopeLinuxError("plan is invalid")
    uid = os.geteuid() if effective_uid is None else effective_uid
    if isinstance(uid, bool) or not isinstance(uid, int) or uid != 0:
        raise ProductionDistributedNetworkScopeLinuxError(
            "network step registration must cross a root-owned boundary"
        )
    host = os.uname().nodename if observed_host_name is None else observed_host_name
    if node_name not in plan.expected_nodes or host != node_name:
        raise ProductionDistributedNetworkScopeLinuxError(
            "network step host disagrees with the allocation"
        )
    if scheduler_job_id != plan.job_id:
        raise ProductionDistributedNetworkScopeLinuxError(
            "network step job disagrees with the allocation"
        )
    if (
        not isinstance(local_task_pids, tuple)
        or len(local_task_pids) != 1
        or isinstance(local_task_pids[0], bool)
        or not isinstance(local_task_pids[0], int)
        or local_task_pids[0] < 1
    ):
        raise ProductionDistributedNetworkScopeLinuxError(
            "exact network step requires one local task"
        )
    if (
        not isinstance(step_cgroup_path, Path)
        or not step_cgroup_path.is_absolute()
        or step_cgroup_path == Path("/")
        or ".." in step_cgroup_path.parts
    ):
        raise ProductionDistributedNetworkScopeLinuxError(
            "step cgroup path is invalid"
        )
    try:
        metadata = step_cgroup_path.lstat()
    except OSError as exc:
        raise ProductionDistributedNetworkScopeLinuxError(
            "step cgroup is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionDistributedNetworkScopeLinuxError("step cgroup is unsafe")
    if not callable(subject_observer):
        raise ProductionDistributedNetworkScopeLinuxError(
            "subject observer is invalid"
        )
    subject = subject_observer(
        run_id=plan.run_id,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        step_id=step_id,
        node_name=node_name,
        pid=local_task_pids[0],
        expected_cgroup_id=metadata.st_ino,
        proc_root=proc_root,
        cgroup_root=cgroup_root,
        boot_id_path=boot_id_path,
    )
    if not isinstance(subject, ProductionRuntimeSubject):
        raise ProductionDistributedNetworkScopeLinuxError(
            "subject observer result is invalid"
        )
    expected_cgroup = cgroup_root.joinpath(
        *PurePosixPath(subject.cgroup_path).parts[1:]
    )
    if (
        subject.run_id != plan.run_id
        or subject.cluster_name != plan.cluster_name
        or subject.job_id != plan.job_id
        or subject.step_id != step_id
        or subject.node_name != node_name
        or subject.pid != local_task_pids[0]
        or subject.tgid != local_task_pids[0]
        or subject.cgroup_id != metadata.st_ino
        or expected_cgroup != step_cgroup_path
    ):
        raise ProductionDistributedNetworkScopeLinuxError(
            "network subject disagrees with exact step identity"
        )
    if (
        not isinstance(registered_at_utc, datetime)
        or registered_at_utc.tzinfo is None
        or registered_at_utc.utcoffset()
        != timezone.utc.utcoffset(registered_at_utc)
    ):
        raise ProductionDistributedNetworkScopeLinuxError(
            "registration time must use UTC"
        )
    return ProductionNetworkStepRegistration(
        run_id=plan.run_id,
        job_id=plan.job_id,
        step_id=step_id,
        node_name=node_name,
        boot_id=subject.boot_id,
        step_cgroup_path=step_cgroup_path.as_posix(),
        step_cgroup_id=metadata.st_ino,
        local_task_count=1,
        # The SPANK post-fork callback runs before execve.  Executable and comm
        # can still change, but this boot/TGID/start identity remains stable and
        # is independently confirmed by the process-lifecycle stream after exec.
        subject_identity_sha256=hashlib.sha256(
            subject.process_lifetime_identity.encode("ascii")
        ).hexdigest(),
        registered_at_utc=registered_at_utc,
    )
