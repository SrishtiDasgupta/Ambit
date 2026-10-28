"""Synchronous post-fork bridge from Slurm SPANK to node coordination."""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .production_distributed_launch_daemon_linux import (
    run_production_distributed_launch_node_daemon,
    run_production_distributed_readiness_node_daemon,
)
from .production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
    ProductionDistributedNodeSupervisorLinuxError,
    activate_production_distributed_node_supervisor,
)
from .production_distributed_slurm_hook_helper import (
    load_production_slurm_hook_plan,
    load_production_slurm_node_launch_configuration,
    load_production_slurm_node_capture_failure,
    production_slurm_hook_spool,
    publish_production_slurm_post_fork,
)
from .schemas.production_distributed_launch_timing import (
    ProductionDistributedLaunchTiming,
    ProductionDistributedLaunchTimingMilestone,
)
from .storage.json_production_distributed_launch_timing import (
    write_production_distributed_launch_timing,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
)


class ProductionDistributedSlurmHookCoordinationError(RuntimeError):
    """Raised when the synchronous post-fork exchange cannot be authorized."""


def coordinate_production_slurm_post_fork(
    *,
    coordination_root: Path,
    job_id: int,
    step_number: int,
    local_task_id: int,
    task_pid: int,
    effective_uid: int | None = None,
    trusted_uid: int = 0,
) -> ProductionSlurmNodeTaskAuthorization:
    """Publish exact task identity and synchronously obtain its authorization."""

    uid = os.geteuid() if effective_uid is None else effective_uid
    if uid != 0:
        raise ProductionDistributedSlurmHookCoordinationError(
            "post-fork coordination requires the trusted root boundary"
        )
    spool = production_slurm_hook_spool(
        coordination_root=coordination_root,
        job_id=job_id,
        step_number=step_number,
        trusted_uid=trusted_uid,
    )
    configuration = load_production_slurm_node_launch_configuration(
        spool=spool, trusted_uid=trusted_uid
    )
    if configuration.node_name != os.uname().nodename:
        raise ProductionDistributedSlurmHookCoordinationError(
            "node launch configuration disagrees with the executing host"
        )
    plan, _ = load_production_slurm_hook_plan(
        spool=spool, trusted_uid=trusted_uid
    )
    started_at_utc = datetime.now(timezone.utc)
    started_monotonic_ns = time.monotonic_ns()
    milestones: list[ProductionDistributedLaunchTimingMilestone] = []
    readiness_delivered: tuple[str, ...] = ()
    authorization_delivered: tuple[str, ...] = ()
    stage = "supervisor"
    readiness_deadline = (
        time.monotonic() + configuration.readiness_timeout_seconds
    )
    timing_destination = (
        spool.step / f"node-timing.{configuration.node_name}.json"
    )
    try:
        publish_production_slurm_post_fork(
            coordination_root=coordination_root,
            job_id=job_id,
            step_number=step_number,
            local_task_id=local_task_id,
            task_pid=task_pid,
            observed_at_utc=datetime.now(timezone.utc),
            effective_uid=uid,
            trusted_uid=trusted_uid,
        )
        try:
            ready = activate_production_distributed_node_supervisor(
                socket_path=spool.step / "supervisor.sock",
                activation=ProductionDistributedNodeActivationRequest(
                    job_id=job_id,
                    step_number=step_number,
                    local_task_id=local_task_id,
                    task_pid=task_pid,
                ),
                expected_run_id=configuration.run_id,
                expected_node_name=configuration.node_name,
                timeout_seconds=max(
                    readiness_deadline - time.monotonic(), 0.000001
                ),
                trusted_uid=trusted_uid,
            )
        except ProductionDistributedNodeSupervisorLinuxError:
            try:
                outcome = load_production_slurm_node_capture_failure(
                    spool=spool,
                    node_name=configuration.node_name,
                    trusted_uid=trusted_uid,
                )
            except Exception as failure_exc:
                raise ProductionDistributedSlurmHookCoordinationError(
                    "node capture supervisor activation failed without evidence"
                ) from failure_exc
        else:
            outcome = ready
            milestones.append(ProductionDistributedLaunchTimingMilestone(
                name="supervisor-ready",
                elapsed_monotonic_ns=(
                    time.monotonic_ns() - started_monotonic_ns
                ),
            ))
        shared = {
            "coordination_root": coordination_root,
            "job_id": job_id,
            "step_number": step_number,
            "node_name": configuration.node_name,
            "coordinator_address": configuration.coordinator_address,
            "coordinator_port": configuration.coordinator_port,
            "coordinator_server_hostname": (
                configuration.coordinator_server_hostname
            ),
            "certificate": Path(configuration.certificate),
            "certificate_sha256": configuration.certificate_sha256,
            "private_key": Path(configuration.private_key),
            "private_key_sha256": configuration.private_key_sha256,
            "certificate_authority": Path(configuration.certificate_authority),
            "certificate_authority_sha256": (
                configuration.certificate_authority_sha256
            ),
            "coordinator_certificate": Path(
                configuration.coordinator_certificate
            ),
            "coordinator_certificate_sha256": (
                configuration.coordinator_certificate_sha256
            ),
            "transport_implementation": Path(
                configuration.transport_implementation
            ),
            "transport_implementation_sha256": (
                configuration.transport_implementation_sha256
            ),
            "effective_uid": uid,
            "trusted_uid": trusted_uid,
        }
        stage = "readiness"
        try:
            run_production_distributed_readiness_node_daemon(
                **shared,
                outcome=outcome,
                timeout_seconds=max(
                    readiness_deadline - time.monotonic(), 0.000001
                ),
            )
        except Exception as exc:
            raise ProductionDistributedSlurmHookCoordinationError(
                "allocation readiness was not authorized"
            ) from exc
        readiness_delivered = (configuration.node_name,)
        milestones.append(ProductionDistributedLaunchTimingMilestone(
            name="readiness-authorized",
            elapsed_monotonic_ns=time.monotonic_ns() - started_monotonic_ns,
        ))
        stage = "authorization"
        authorization = run_production_distributed_launch_node_daemon(
            **shared,
            local_task_id=local_task_id,
            timeout_seconds=configuration.authorization_timeout_seconds,
        )
        authorization_delivered = (configuration.node_name,)
        milestones.append(ProductionDistributedLaunchTimingMilestone(
            name="launch-authorized",
            elapsed_monotonic_ns=time.monotonic_ns() - started_monotonic_ns,
        ))
        write_production_distributed_launch_timing(
            timing_destination,
            ProductionDistributedLaunchTiming(
                run_id=plan.run_id,
                job_id=plan.job_id,
                step_id=f"{job_id}.{step_number}",
                role="node",
                node_name=configuration.node_name,
                expected_nodes=plan.expected_nodes,
                readiness_delivered_nodes=readiness_delivered,
                authorization_delivered_nodes=authorization_delivered,
                readiness_timeout_seconds=(
                    configuration.readiness_timeout_seconds
                ),
                authorization_timeout_seconds=(
                    configuration.authorization_timeout_seconds
                ),
                milestones=tuple(milestones),
                disposition="authorized",
                terminal_stage="launch-authorized",
                reason_code=None,
                started_at_utc=started_at_utc,
                completed_at_utc=datetime.now(timezone.utc),
            ),
        )
        return authorization
    except Exception:
        write_production_distributed_launch_timing(
            timing_destination,
            ProductionDistributedLaunchTiming(
                run_id=plan.run_id,
                job_id=plan.job_id,
                step_id=f"{job_id}.{step_number}",
                role="node",
                node_name=configuration.node_name,
                expected_nodes=plan.expected_nodes,
                readiness_delivered_nodes=readiness_delivered,
                authorization_delivered_nodes=authorization_delivered,
                readiness_timeout_seconds=(
                    configuration.readiness_timeout_seconds
                ),
                authorization_timeout_seconds=(
                    configuration.authorization_timeout_seconds
                ),
                milestones=tuple(milestones),
                disposition="failed",
                terminal_stage=stage,
                reason_code=f"{stage}-failed",
                started_at_utc=started_at_utc,
                completed_at_utc=datetime.now(timezone.utc),
            ),
        )
        raise
