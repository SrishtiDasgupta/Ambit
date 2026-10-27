from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_network_scope import (
    admit_production_distributed_network_scope,
)
from src.ambit.production_distributed_slurm_launch import (
    ProductionDistributedSlurmLaunchError,
    authorize_production_distributed_slurm_tasks,
    require_production_slurm_task_init_authorization,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
)
from src.ambit.schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from src.ambit.schemas.production_distributed_slurm_launch import (
    ProductionSlurmTaskForkObservation,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
)
from src.ambit.storage.json_production_distributed_network_scope import (
    encode_production_distributed_network_scope_record,
)
from src.ambit.storage.json_production_distributed_slurm_launch import (
    ProductionDistributedSlurmLaunchDecodeError,
    decode_production_distributed_slurm_launch_record,
    encode_production_distributed_slurm_launch_record,
    write_production_distributed_slurm_launch_record,
)


NOW = datetime(2026, 10, 27, 18, 0, tzinfo=timezone.utc)
NODES = ("white-lion-node1", "white-lion-node3")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _plan() -> ProductionDistributedCapturePlan:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    return ProductionDistributedCapturePlan(
        run_id="distributed-launch-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14240,
        expected_nodes=NODES,
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _registration(node: str, index: int) -> ProductionNetworkStepRegistration:
    boot_id = {
        1: "11111111-1111-4111-8111-111111111111",
        3: "33333333-3333-4333-8333-333333333333",
    }[index]
    return ProductionNetworkStepRegistration(
        run_id="distributed-launch-001",
        job_id=14240,
        step_id="14240.0",
        node_name=node,
        boot_id=boot_id,
        step_cgroup_path=f"/sys/fs/cgroup/slurm/job_14240/step_0/{node}",
        step_cgroup_id=100 + index,
        local_task_count=1,
        subject_identity_sha256=str(index) * 64,
        registered_at_utc=NOW,
    )


def _records():
    plan = _plan()
    plan_digest = production_distributed_capture_sha256(plan)
    registrations = (
        _registration("white-lion-node1", 1),
        _registration("white-lion-node3", 3),
    )
    network = admit_production_distributed_network_scope(
        plan=plan,
        plan_sha256=plan_digest,
        step_id="14240.0",
        registrations=registrations,
        admitted_at_utc=NOW,
    )
    allocation = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id,
        job_id=plan.job_id,
        plan_sha256=plan_digest,
        registration_set_sha256="e" * 64,
        expected_nodes=plan.expected_nodes,
        authorized_at_utc=NOW,
    )
    forks = tuple(
        ProductionSlurmTaskForkObservation(
            run_id=plan.run_id,
            job_id=plan.job_id,
            step_id="14240.0",
            node_name=registration.node_name,
            local_task_id=0,
            task_pid=500 + index,
            boot_id=registration.boot_id,
            process_start_ticks=900 + index,
            step_cgroup_path=registration.step_cgroup_path,
            step_cgroup_id=registration.step_cgroup_id,
            process_lifetime_identity_sha256=registration.subject_identity_sha256,
            observed_at_utc=NOW,
        )
        for index, registration in enumerate(registrations)
    )
    return plan, plan_digest, allocation, network, registrations, forks


def _authorize(*, forks=None, registrations=None):
    plan, digest, allocation, network, actual_registrations, actual_forks = _records()
    allocation_digest = _sha256(
        encode_production_distributed_capture_record(allocation)
    )
    network_digest = _sha256(
        encode_production_distributed_network_scope_record(network)
    )
    result = authorize_production_distributed_slurm_tasks(
        plan=plan,
        plan_sha256=digest,
        allocation_authorization=allocation,
        allocation_authorization_sha256=allocation_digest,
        network_admission=network,
        network_admission_sha256=network_digest,
        registrations=actual_registrations if registrations is None else registrations,
        task_forks=actual_forks if forks is None else forks,
        authorized_at_utc=NOW,
    )
    return result, actual_forks


def test_authorizes_and_round_trips_one_exact_task_per_node() -> None:
    result, forks = _authorize()

    assert tuple(item.node_name for item in result) == NODES
    for authorization, fork in zip(result, forks):
        require_production_slurm_task_init_authorization(
            authorization=authorization,
            task_fork=fork,
        )
        for value in (fork, authorization):
            payload = encode_production_distributed_slurm_launch_record(value)
            assert decode_production_distributed_slurm_launch_record(payload) == value


def test_rejects_substituted_pre_exec_process_lifetime() -> None:
    *_, forks = _records()
    changed = replace(forks[0], process_lifetime_identity_sha256="f" * 64)
    with pytest.raises(
        ProductionDistributedSlurmLaunchError,
        match="task fork disagrees",
    ):
        _authorize(forks=(changed, forks[1]))


def test_task_init_rejects_authorization_for_another_pid() -> None:
    result, forks = _authorize()
    with pytest.raises(
        ProductionDistributedSlurmLaunchError,
        match="does not match",
    ):
        require_production_slurm_task_init_authorization(
            authorization=result[0],
            task_fork=replace(forks[0], task_pid=forks[0].task_pid + 1),
        )


def test_rejects_missing_node_fork() -> None:
    *_, forks = _records()
    with pytest.raises(
        ProductionDistributedSlurmLaunchError,
        match="does not cover",
    ):
        _authorize(forks=(forks[0],))


def test_decoder_rejects_noncanonical_record() -> None:
    _, forks = _authorize()
    payload = encode_production_distributed_slurm_launch_record(forks[0])
    with pytest.raises(ProductionDistributedSlurmLaunchDecodeError):
        decode_production_distributed_slurm_launch_record(payload.replace(b"\n", b" \n"))


def test_writer_is_write_once(tmp_path) -> None:
    _, forks = _authorize()
    destination = tmp_path / "task-fork.json"
    write_production_distributed_slurm_launch_record(destination, forks[0])
    assert decode_production_distributed_slurm_launch_record(
        destination.read_bytes()
    ) == forks[0]
    with pytest.raises(FileExistsError):
        write_production_distributed_slurm_launch_record(destination, forks[0])
