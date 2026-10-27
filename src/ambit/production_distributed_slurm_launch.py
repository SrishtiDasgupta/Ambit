"""Pure fail-closed authorization for trusted Slurm task launch hooks."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionDistributedLaunchAuthorization,
)
from .schemas.production_distributed_network_scope import (
    ProductionDistributedNetworkScopeAdmission,
    ProductionNetworkStepRegistration,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
    ProductionSlurmTaskForkObservation,
)
from .storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
)
from .storage.json_production_distributed_network_scope import (
    encode_production_distributed_network_scope_record,
)
from .storage.json_production_distributed_slurm_launch import (
    encode_production_distributed_slurm_launch_record,
)


class ProductionDistributedSlurmLaunchError(ValueError):
    """Raised when trusted task launch cannot be positively authorized."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def authorize_production_distributed_slurm_tasks(
    *,
    plan: ProductionDistributedCapturePlan,
    plan_sha256: str,
    allocation_authorization: ProductionDistributedLaunchAuthorization,
    allocation_authorization_sha256: str,
    network_admission: ProductionDistributedNetworkScopeAdmission,
    network_admission_sha256: str,
    registrations: tuple[ProductionNetworkStepRegistration, ...],
    task_forks: tuple[ProductionSlurmTaskForkObservation, ...],
    authorized_at_utc: datetime,
) -> tuple[ProductionSlurmNodeTaskAuthorization, ...]:
    """Authorize exactly one pre-exec task per frozen allocation node."""

    if production_distributed_capture_sha256(plan) != plan_sha256:
        raise ProductionDistributedSlurmLaunchError("plan digest disagrees")
    if _sha256(encode_production_distributed_capture_record(
        allocation_authorization
    )) != allocation_authorization_sha256:
        raise ProductionDistributedSlurmLaunchError(
            "allocation authorization digest disagrees"
        )
    if (
        allocation_authorization.run_id != plan.run_id
        or allocation_authorization.job_id != plan.job_id
        or allocation_authorization.plan_sha256 != plan_sha256
        or allocation_authorization.expected_nodes != plan.expected_nodes
    ):
        raise ProductionDistributedSlurmLaunchError(
            "allocation authorization disagrees"
        )
    if _sha256(encode_production_distributed_network_scope_record(
        network_admission
    )) != network_admission_sha256:
        raise ProductionDistributedSlurmLaunchError(
            "network admission digest disagrees"
        )
    if (
        network_admission.run_id != plan.run_id
        or network_admission.job_id != plan.job_id
        or network_admission.plan_sha256 != plan_sha256
        or network_admission.expected_nodes != plan.expected_nodes
    ):
        raise ProductionDistributedSlurmLaunchError("network admission disagrees")
    if (
        not isinstance(registrations, tuple)
        or not isinstance(task_forks, tuple)
        or len(registrations) != len(plan.expected_nodes)
        or len(task_forks) != len(plan.expected_nodes)
    ):
        raise ProductionDistributedSlurmLaunchError(
            "task launch does not cover the allocation"
        )
    ordered_registrations = tuple(sorted(registrations, key=lambda item: item.node_name))
    registration_digest = hashlib.sha256()
    for item in ordered_registrations:
        registration_digest.update(
            encode_production_distributed_network_scope_record(item)
        )
    if (
        tuple(item.node_name for item in ordered_registrations) != plan.expected_nodes
        or registration_digest.hexdigest() != network_admission.registration_set_sha256
    ):
        raise ProductionDistributedSlurmLaunchError(
            "network registration set disagrees"
        )
    ordered_forks = tuple(sorted(task_forks, key=lambda item: item.node_name))
    if tuple(item.node_name for item in ordered_forks) != plan.expected_nodes:
        raise ProductionDistributedSlurmLaunchError(
            "task fork set does not cover the allocation"
        )
    fork_set_digest = hashlib.sha256()
    for item in ordered_forks:
        fork_set_digest.update(encode_production_distributed_slurm_launch_record(item))
    for registration, fork in zip(ordered_registrations, ordered_forks):
        if (
            fork.run_id != plan.run_id
            or fork.job_id != plan.job_id
            or fork.step_id != network_admission.step_id
            or fork.local_task_id != 0
            or registration.run_id != fork.run_id
            or registration.job_id != fork.job_id
            or registration.step_id != fork.step_id
            or registration.node_name != fork.node_name
            or registration.boot_id != fork.boot_id
            or registration.step_cgroup_path != fork.step_cgroup_path
            or registration.step_cgroup_id != fork.step_cgroup_id
            or registration.local_task_count != 1
            or registration.subject_identity_sha256
            != fork.process_lifetime_identity_sha256
        ):
            raise ProductionDistributedSlurmLaunchError(
                "task fork disagrees with exact network subject"
            )
    if (
        not isinstance(authorized_at_utc, datetime)
        or authorized_at_utc.tzinfo is None
        or authorized_at_utc.utcoffset()
        != timezone.utc.utcoffset(authorized_at_utc)
    ):
        raise ProductionDistributedSlurmLaunchError(
            "authorization time must use UTC"
        )
    fork_set_sha256 = fork_set_digest.hexdigest()
    return tuple(
        ProductionSlurmNodeTaskAuthorization(
            run_id=fork.run_id,
            job_id=fork.job_id,
            step_id=fork.step_id,
            node_name=fork.node_name,
            local_task_id=fork.local_task_id,
            task_pid=fork.task_pid,
            step_cgroup_id=fork.step_cgroup_id,
            process_lifetime_identity_sha256=(
                fork.process_lifetime_identity_sha256
            ),
            plan_sha256=plan_sha256,
            allocation_authorization_sha256=allocation_authorization_sha256,
            network_scope_admission_sha256=network_admission_sha256,
            task_fork_set_sha256=fork_set_sha256,
            authorized_at_utc=authorized_at_utc,
        )
        for fork in ordered_forks
    )


def require_production_slurm_task_init_authorization(
    *,
    authorization: ProductionSlurmNodeTaskAuthorization,
    task_fork: ProductionSlurmTaskForkObservation,
) -> None:
    """Fail unless task-init consumes authorization for this exact fork."""

    if (
        authorization.run_id != task_fork.run_id
        or authorization.job_id != task_fork.job_id
        or authorization.step_id != task_fork.step_id
        or authorization.node_name != task_fork.node_name
        or authorization.local_task_id != task_fork.local_task_id
        or authorization.task_pid != task_fork.task_pid
        or authorization.step_cgroup_id != task_fork.step_cgroup_id
        or authorization.process_lifetime_identity_sha256
        != task_fork.process_lifetime_identity_sha256
    ):
        raise ProductionDistributedSlurmLaunchError(
            "task-init authorization does not match the fork"
        )
