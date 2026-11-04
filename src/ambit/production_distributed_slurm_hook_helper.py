"""Root-owned node-local spool boundary for Slurm launch hooks."""

from __future__ import annotations

import hashlib
import os
import stat
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Callable

from .production_distributed_slurm_launch import (
    require_production_slurm_task_init_authorization,
)
from .production_distributed_slurm_launch_linux import (
    observe_production_slurm_task_post_fork,
    resolve_production_slurm_task_step_cgroup,
)
from .production_runtime_subject_linux import observe_production_runtime_subject
from .production_fs_event_linux import (
    wait_for_production_path_event,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionDistributedLaunchAuthorization,
    ProductionNodeCaptureFailure,
)
from .schemas.production_distributed_launch_configuration import (
    ProductionDistributedLaunchNodeConfiguration,
)
from .schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
    ProductionSlurmTaskForkObservation,
)
from .schemas.production_runtime_subject import ProductionRuntimeSubject
from .storage.json_production_distributed_capture import (
    decode_production_distributed_capture_record,
    decode_production_distributed_capture_plan,
    encode_production_distributed_capture_plan,
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
    write_production_distributed_capture_record,
)
from .storage.json_production_distributed_slurm_launch import (
    decode_production_distributed_slurm_launch_record,
    write_production_distributed_slurm_launch_record,
)
from .storage.json_production_distributed_network_scope import (
    decode_production_distributed_network_scope_record,
    write_production_distributed_network_scope_record,
)
from .storage.json_production_distributed_launch_configuration import (
    decode_production_distributed_launch_node_configuration,
)
from .storage.json_production_runtime_subject import (
    decode_production_runtime_subject,
    write_production_runtime_subject,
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
    subjects: Path
    authorizations: Path


def prepare_production_slurm_hook_spool(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    plan_path: Path,
    plan_sha256: str,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
) -> tuple[ProductionSlurmHookSpool, str]:
    """Create one write-once root-owned step boundary before Slurm release.

    The final step directory is deliberately retained if publication fails.
    Its incomplete state makes the SPANK admission probe fail closed and
    prevents a later retry from silently reusing the same job-step identity.
    Node transport configuration remains the final admission commit record.
    """

    uid = os.geteuid() if effective_uid is None else effective_uid
    if uid != 0:
        raise ProductionDistributedSlurmHookHelperError(
            "spool preparation requires the trusted root boundary"
        )
    if (
        not isinstance(coordination_root, Path)
        or not coordination_root.is_absolute()
        or coordination_root == Path("/")
        or ".." in coordination_root.parts
        or isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id < 1
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
        or not isinstance(plan_path, Path)
        or not plan_path.is_absolute()
        or plan_path == Path("/")
        or ".." in plan_path.parts
        or not isinstance(plan_sha256, str)
        or len(plan_sha256) != 64
        or any(character not in "0123456789abcdef" for character in plan_sha256)
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "spool plan source is invalid"
        )
    _trusted_directory(coordination_root, trusted_uid)
    payload = _stable_source_bytes(plan_path)
    actual_sha256 = hashlib.sha256(payload).hexdigest()
    if actual_sha256 != plan_sha256:
        raise ProductionDistributedSlurmHookHelperError(
            "spool plan digest disagrees"
        )
    try:
        plan = decode_production_distributed_capture_plan(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "spool plan is invalid"
        ) from exc
    if (
        encode_production_distributed_capture_plan(plan) != payload
        or plan.job_id != job_id
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "spool plan disagrees with the requested job"
        )
    if (
        isinstance(step_number, bool)
        or not isinstance(step_number, int)
        or step_number < 0
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "spool step identity is invalid"
        )
    job = coordination_root / f"job_{job_id}"
    step = job / f"step_{step_number}"
    try:
        os.mkdir(job, 0o700)
    except FileExistsError:
        _trusted_directory(job, trusted_uid)
    try:
        os.mkdir(step, 0o700)
        for name in (
            "registrations",
            "forks",
            "subjects",
            "authorizations",
            "invocations",
            "launch-gate-timings",
        ):
            os.mkdir(step / name, 0o700)
        _write_trusted_record(step / "plan.json", payload, mode=0o400)
    except OSError as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "write-once spool publication failed"
        ) from exc
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    loaded, loaded_sha256 = load_production_slurm_hook_plan(
        spool=spool, trusted_uid=trusted_uid
    )
    if loaded != plan or loaded_sha256 != actual_sha256:
        raise ProductionDistributedSlurmHookHelperError(
            "published spool plan disagrees"
        )
    return spool, loaded_sha256


def _stable_source_bytes(path: Path) -> bytes:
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
            or before.st_size < 1
            or before.st_size > _MAX_RECORD_BYTES
        ):
            raise OSError("unsafe")
        payload = os.read(descriptor, _MAX_RECORD_BYTES + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "spool plan source is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_uid,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionDistributedSlurmHookHelperError(
            "spool plan source changed while read"
        )
    return payload


def _write_trusted_record(path: Path, payload: bytes, *, mode: int) -> None:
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
        os.fchmod(descriptor, mode)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def probe_production_slurm_hook_admission(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
    observed_host_name: str | None = None,
) -> bool:
    """Return whether one exact step has a complete trusted AMBIT admission.

    A wholly absent job or step is an ordinary Slurm launch and returns false.
    Once the step directory exists, every required object must be safe and
    semantically bound; partial or substituted state is an error so the launch
    gate fails closed.
    """

    uid = os.geteuid() if effective_uid is None else effective_uid
    if uid != 0:
        raise ProductionDistributedSlurmHookHelperError(
            "admission probe requires the trusted root boundary"
        )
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
            "admission probe identity is invalid"
        )
    _trusted_directory(coordination_root, trusted_uid)
    job = coordination_root / f"job_{job_id}"
    step = job / f"step_{step_number}"
    for candidate in (job, step):
        try:
            candidate.lstat()
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise ProductionDistributedSlurmHookHelperError(
                f"admission boundary is unavailable: {candidate}"
            ) from exc
        _trusted_directory(candidate, trusted_uid)
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    plan, _ = load_production_slurm_hook_plan(
        spool=spool, trusted_uid=trusted_uid
    )
    configuration = load_production_slurm_node_launch_configuration(
        spool=spool, trusted_uid=trusted_uid
    )
    host_name = (
        os.uname().nodename
        if observed_host_name is None
        else observed_host_name
    )
    if (
        plan.job_id != job_id
        or host_name not in plan.expected_nodes
        or configuration.node_name != host_name
        or configuration.step_number != step_number
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "admission state disagrees with the executing Slurm step"
        )
    return True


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
        subjects=step / "subjects",
        authorizations=step / "authorizations",
    )
    for path in (
        result.root, result.step.parent, result.step, result.registrations,
        result.forks, result.subjects, result.authorizations,
        result.step / "launch-gate-timings",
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


def load_production_slurm_hook_plan(
    *, spool: ProductionSlurmHookSpool, trusted_uid: int = 0
) -> tuple[ProductionDistributedCapturePlan, str]:
    """Load the canonical frozen plan from one validated trusted spool."""

    return _plan(spool, trusted_uid)


def load_production_slurm_allocation_authorization(
    *, spool: ProductionSlurmHookSpool, trusted_uid: int = 0
) -> tuple[ProductionDistributedLaunchAuthorization, str]:
    """Load the positive allocation authorization bound to the spool plan."""

    payload = _trusted_bytes(
        spool.step / "allocation-authorization.json", trusted_uid
    )
    try:
        authorization = decode_production_distributed_capture_record(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted allocation authorization is invalid"
        ) from exc
    if not isinstance(authorization, ProductionDistributedLaunchAuthorization):
        raise ProductionDistributedSlurmHookHelperError(
            "trusted allocation authorization has the wrong type"
        )
    plan, plan_sha256 = _plan(spool, trusted_uid)
    if (
        authorization.run_id != plan.run_id
        or authorization.job_id != plan.job_id
        or authorization.plan_sha256 != plan_sha256
        or authorization.expected_nodes != plan.expected_nodes
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "allocation authorization disagrees with the spool plan"
        )
    return authorization, hashlib.sha256(
        encode_production_distributed_capture_record(authorization)
    ).hexdigest()


def load_production_slurm_node_capture_failure(
    *,
    spool: ProductionSlurmHookSpool,
    node_name: str,
    trusted_uid: int = 0,
) -> ProductionNodeCaptureFailure:
    """Load one retained activation failure bound to the frozen node plan."""

    plan, _ = _plan(spool, trusted_uid)
    if node_name not in plan.expected_nodes:
        raise ProductionDistributedSlurmHookHelperError(
            "capture failure node is outside the frozen allocation"
        )
    try:
        result = decode_production_distributed_capture_record(
            _trusted_bytes(
                spool.step / f"capture-failure.{node_name}.json",
                trusted_uid,
            )
        )
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted node capture failure is invalid"
        ) from exc
    if (
        not isinstance(result, ProductionNodeCaptureFailure)
        or result.run_id != plan.run_id
        or result.nonce != plan.nonce
        or result.cluster_name != plan.cluster_name
        or result.job_id != plan.job_id
        or result.node_name != node_name
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "node capture failure disagrees with the spool plan"
        )
    return result


def publish_production_slurm_allocation_authorization(
    *,
    spool: ProductionSlurmHookSpool,
    authorization: ProductionDistributedLaunchAuthorization,
    trusted_uid: int = 0,
) -> str:
    """Publish one positive plan-bound authorization without replacement."""

    if not isinstance(
        authorization, ProductionDistributedLaunchAuthorization
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "allocation authorization is invalid"
        )
    plan, plan_sha256 = _plan(spool, trusted_uid)
    if (
        authorization.run_id != plan.run_id
        or authorization.job_id != plan.job_id
        or authorization.plan_sha256 != plan_sha256
        or authorization.expected_nodes != plan.expected_nodes
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "allocation authorization disagrees with the spool plan"
        )
    destination = spool.step / "allocation-authorization.json"
    try:
        write_production_distributed_capture_record(destination, authorization)
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "allocation authorization could not be published"
        ) from exc
    loaded, digest = load_production_slurm_allocation_authorization(
        spool=spool, trusted_uid=trusted_uid
    )
    if loaded != authorization:
        raise ProductionDistributedSlurmHookHelperError(
            "published allocation authorization disagrees"
        )
    return digest


def load_production_slurm_node_launch_configuration(
    *, spool: ProductionSlurmHookSpool, trusted_uid: int = 0
) -> ProductionDistributedLaunchNodeConfiguration:
    """Load the exact node transport configuration bound to the spool plan."""

    payload = _trusted_bytes(spool.step / "node-transport.json", trusted_uid)
    try:
        configuration = (
            decode_production_distributed_launch_node_configuration(payload)
        )
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted node launch configuration is invalid"
        ) from exc
    plan, _ = _plan(spool, trusted_uid)
    if (
        configuration.run_id != plan.run_id
        or configuration.job_id != plan.job_id
        or configuration.node_name not in plan.expected_nodes
        or configuration.step_number
        != int(spool.step.name.removeprefix("step_"))
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "node launch configuration disagrees with the spool plan"
        )
    return configuration


def await_production_slurm_post_fork_records(
    *,
    spool: ProductionSlurmHookSpool,
    node_name: str,
    local_task_id: int,
    timeout_seconds: float,
    trusted_uid: int = 0,
    event_waiter: Callable[..., bool] = wait_for_production_path_event,
) -> tuple[ProductionNetworkStepRegistration, ProductionSlurmTaskForkObservation]:
    """Load matching local registration and fork records before one deadline."""

    if (
        not isinstance(node_name, str)
        or not node_name
        or "/" in node_name
        or isinstance(local_task_id, bool)
        or not isinstance(local_task_id, int)
        or local_task_id < 0
        or not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not 0 < timeout_seconds <= 300
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "post-fork wait boundary is invalid"
        )
    plan, _ = _plan(spool, trusted_uid)
    if node_name not in plan.expected_nodes:
        raise ProductionDistributedSlurmHookHelperError(
            "post-fork node is outside the frozen allocation"
        )
    paths = (
        spool.registrations / f"{node_name}.json",
        spool.forks / f"{node_name}.{local_task_id}.json",
    )
    payloads: list[bytes] = []
    deadline = time.monotonic() + timeout_seconds
    for path in paths:
        while True:
            try:
                payloads.append(_trusted_bytes(path, trusted_uid))
                break
            except ProductionDistributedSlurmHookHelperError:
                try:
                    path.lstat()
                except FileNotFoundError:
                    pass
                except OSError:
                    raise
                else:
                    raise
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not event_waiter(
                    target=path, timeout_seconds=remaining
                ):
                    raise ProductionDistributedSlurmHookHelperError(
                        "post-fork evidence was not published before the deadline"
                    ) from None
    try:
        registration = decode_production_distributed_network_scope_record(
            payloads[0]
        )
        fork = decode_production_distributed_slurm_launch_record(payloads[1])
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted post-fork evidence is invalid"
        ) from exc
    if not isinstance(
        registration, ProductionNetworkStepRegistration
    ) or not isinstance(fork, ProductionSlurmTaskForkObservation):
        raise ProductionDistributedSlurmHookHelperError(
            "trusted post-fork evidence has the wrong type"
        )
    step_id = fork.step_id
    if (
        registration.run_id != plan.run_id
        or fork.run_id != plan.run_id
        or registration.job_id != plan.job_id
        or fork.job_id != plan.job_id
        or registration.step_id != step_id
        or registration.node_name != node_name
        or fork.node_name != node_name
        or fork.local_task_id != local_task_id
        or registration.boot_id != fork.boot_id
        or registration.step_cgroup_path != fork.step_cgroup_path
        or registration.step_cgroup_id != fork.step_cgroup_id
        or registration.local_task_count != 1
        or registration.subject_identity_sha256
        != fork.process_lifetime_identity_sha256
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "post-fork registration and task identity disagree"
        )
    return registration, fork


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
    registration, fork, subject = observe_production_slurm_task_post_fork(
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
    write_production_runtime_subject(
        spool.subjects / f"{node_name}.{local_task_id}.json", subject
    )
    write_production_distributed_slurm_launch_record(
        spool.forks / f"{node_name}.{local_task_id}.json", fork
    )
    return fork


def publish_production_slurm_rank_subject(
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
    """Publish one exact native rank process identity without a network claim.

    Unlike ``publish_production_slurm_post_fork``, this boundary deliberately
    publishes no network registration. Complete allocation membership remains a
    separate coordinator invariant.
    """

    uid = os.geteuid() if effective_uid is None else effective_uid
    if uid != 0:
        raise ProductionDistributedSlurmHookHelperError(
            "rank subject publication requires the trusted root boundary"
        )
    if (
        isinstance(local_task_id, bool)
        or not isinstance(local_task_id, int)
        or local_task_id < 0
        or not callable(subject_observer)
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "rank subject identity is invalid"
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
    if node_name not in plan.expected_nodes:
        raise ProductionDistributedSlurmHookHelperError(
            "rank subject is outside the frozen allocation"
        )
    try:
        cgroup_metadata = step_cgroup.lstat()
        subject = subject_observer(
            run_id=plan.run_id,
            cluster_name=plan.cluster_name,
            job_id=job_id,
            step_id=step_id,
            node_name=node_name,
            pid=task_pid,
            expected_cgroup_id=cgroup_metadata.st_ino,
            proc_root=proc_root,
            cgroup_root=cgroup_root,
            boot_id_path=boot_id_path,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        detail = " ".join(str(exc).split())
        if not detail:
            detail = "no-detail"
        detail = detail[:256]
        raise ProductionDistributedSlurmHookHelperError(
            "rank subject observation failed; "
            f"caused_by={type(exc).__name__}: {detail}"
        ) from exc
    expected_cgroup = cgroup_root.joinpath(
        *PurePosixPath(subject.cgroup_path).parts[1:]
    ) if isinstance(subject, ProductionRuntimeSubject) else None
    if (
        not isinstance(subject, ProductionRuntimeSubject)
        or subject.run_id != plan.run_id
        or subject.cluster_name != plan.cluster_name
        or subject.job_id != job_id
        or subject.step_id != step_id
        or subject.node_name != node_name
        or subject.pid != task_pid
        or subject.tgid != task_pid
        or subject.cgroup_id != cgroup_metadata.st_ino
        or expected_cgroup != step_cgroup
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "rank subject disagrees with the scheduler task"
        )
    lifetime_sha256 = hashlib.sha256(
        subject.process_lifetime_identity.encode("ascii")
    ).hexdigest()
    fork = ProductionSlurmTaskForkObservation(
        run_id=plan.run_id,
        job_id=job_id,
        step_id=step_id,
        node_name=node_name,
        local_task_id=local_task_id,
        task_pid=task_pid,
        boot_id=subject.boot_id,
        process_start_ticks=subject.process_start_ticks,
        step_cgroup_path=subject.cgroup_path,
        step_cgroup_id=subject.cgroup_id,
        process_lifetime_identity_sha256=lifetime_sha256,
        observed_at_utc=observed_at_utc,
    )
    write_production_runtime_subject(
        spool.subjects / f"{node_name}.{local_task_id}.json", subject
    )
    write_production_distributed_slurm_launch_record(
        spool.forks / f"{node_name}.{local_task_id}.json", fork
    )
    return fork


def publish_production_slurm_activation_subject(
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
    """Publish the representative rank-zero sensor-activation identity."""

    if isinstance(local_task_id, bool) or local_task_id != 0:
        raise ProductionDistributedSlurmHookHelperError(
            "activation subject identity is invalid"
        )
    return publish_production_slurm_rank_subject(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        local_task_id=local_task_id,
        task_pid=task_pid,
        observed_at_utc=observed_at_utc,
        effective_uid=effective_uid,
        trusted_uid=trusted_uid,
        observed_host_name=observed_host_name,
        proc_root=proc_root,
        cgroup_root=cgroup_root,
        boot_id_path=boot_id_path,
        subject_observer=subject_observer,
    )


def load_production_slurm_task_subject(
    *,
    spool: ProductionSlurmHookSpool,
    node_name: str,
    local_task_id: int,
    trusted_uid: int = 0,
) -> ProductionRuntimeSubject:
    """Load the exact write-once runtime subject bound to a fork record."""

    if (
        not isinstance(node_name, str)
        or not node_name
        or "/" in node_name
        or any(character.isspace() for character in node_name)
        or isinstance(local_task_id, bool)
        or not isinstance(local_task_id, int)
        or local_task_id < 0
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "task subject identity is invalid"
        )
    try:
        subject = decode_production_runtime_subject(
            _trusted_bytes(
                spool.subjects / f"{node_name}.{local_task_id}.json",
                trusted_uid,
            )
        )
        fork = decode_production_distributed_slurm_launch_record(
            _trusted_bytes(
                spool.forks / f"{node_name}.{local_task_id}.json",
                trusted_uid,
            )
        )
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedSlurmHookHelperError(
            "trusted task subject is invalid"
        ) from exc
    plan, _ = _plan(spool, trusted_uid)
    lifetime_sha256 = hashlib.sha256(
        subject.process_lifetime_identity.encode("ascii")
    ).hexdigest()
    if (
        not isinstance(fork, ProductionSlurmTaskForkObservation)
        or subject.run_id != plan.run_id
        or subject.job_id != plan.job_id
        or subject.step_id != fork.step_id
        or subject.node_name != node_name
        or subject.pid != fork.task_pid
        or subject.boot_id != fork.boot_id
        or subject.process_start_ticks != fork.process_start_ticks
        or subject.cgroup_id != fork.step_cgroup_id
        or lifetime_sha256 != fork.process_lifetime_identity_sha256
    ):
        raise ProductionDistributedSlurmHookHelperError(
            "task subject disagrees with trusted fork evidence"
        )
    return subject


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
    event_waiter: Callable[..., bool] = wait_for_production_path_event,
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
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            fork_payload = _trusted_bytes(fork_path, trusted_uid)
            break
        except ProductionDistributedSlurmHookHelperError:
            try:
                fork_path.lstat()
            except FileNotFoundError:
                pass
            except OSError:
                raise
            else:
                raise
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not event_waiter(
                target=fork_path, timeout_seconds=remaining
            ):
                raise ProductionDistributedSlurmHookHelperError(
                    "task fork was not published before the deadline"
                ) from None
    try:
        fork = decode_production_distributed_slurm_launch_record(
            fork_payload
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
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not event_waiter(
                target=authorization_path, timeout_seconds=remaining
            ):
                raise ProductionDistributedSlurmHookHelperError(
                    "task authorization was not published before the deadline"
                ) from None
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
