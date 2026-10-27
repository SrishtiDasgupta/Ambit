from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_network_scope import (
    ProductionDistributedNetworkScopeError,
    admit_production_distributed_network_scope,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
)
from src.ambit.schemas.production_distributed_network_scope import (
    PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_MODE_V01,
    ProductionNetworkStepRegistration,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    production_distributed_capture_sha256,
)
from src.ambit.storage.json_production_distributed_network_scope import (
    ProductionDistributedNetworkScopeDecodeError,
    decode_production_distributed_network_scope_record,
    encode_production_distributed_network_scope_record,
)


NOW = datetime(2026, 10, 27, 16, 0, tzinfo=timezone.utc)


def _plan(
    network_scope: ProductionChannelCaptureScope = (
        ProductionChannelCaptureScope.EXACT_CGROUP
    ),
) -> ProductionDistributedCapturePlan:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        network_scope,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    return ProductionDistributedCapturePlan(
        run_id="distributed-network-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14232,
        expected_nodes=("white-lion-node1", "white-lion-node3"),
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _registration(node: str, index: int, tasks: int = 1):
    return ProductionNetworkStepRegistration(
        run_id="distributed-network-001",
        job_id=14232,
        step_id="14232.0",
        node_name=node,
        boot_id=f"{index}{index}{index}{index}{index}{index}{index}{index}-{index}{index}{index}{index}-4{index}{index}{index}-8{index}{index}{index}-{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}",
        step_cgroup_path=f"/sys/fs/cgroup/slurm/job_14232/step_0/{node}",
        step_cgroup_id=100 + index,
        local_task_count=tasks,
        subject_identity_sha256=str(index) * 64,
        registered_at_utc=NOW,
    )


def test_admits_exact_step_with_one_subject_on_every_node() -> None:
    plan = _plan()
    registrations = (
        _registration("white-lion-node3", 3),
        _registration("white-lion-node1", 1),
    )
    result = admit_production_distributed_network_scope(
        plan=plan,
        plan_sha256=production_distributed_capture_sha256(plan),
        step_id="14232.0",
        registrations=registrations,
        admitted_at_utc=NOW,
    )

    assert result.registered_nodes == plan.expected_nodes
    assert result.scope_mode == PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_MODE_V01
    for value in (*registrations, result):
        payload = encode_production_distributed_network_scope_record(value)
        assert decode_production_distributed_network_scope_record(payload) == value


def test_rejects_missing_node_registration() -> None:
    plan = _plan()
    with pytest.raises(
        ProductionDistributedNetworkScopeError,
        match="do not cover the allocation",
    ):
        admit_production_distributed_network_scope(
            plan=plan,
            plan_sha256=production_distributed_capture_sha256(plan),
            step_id="14232.0",
            registrations=(_registration("white-lion-node1", 1),),
            admitted_at_utc=NOW,
        )


def test_rejects_multiple_local_tasks_until_network_sensor_is_extended() -> None:
    plan = _plan()
    with pytest.raises(
        ProductionDistributedNetworkScopeError,
        match="requires one local task per node",
    ):
        admit_production_distributed_network_scope(
            plan=plan,
            plan_sha256=production_distributed_capture_sha256(plan),
            step_id="14232.0",
            registrations=(
                _registration("white-lion-node1", 1, tasks=2),
                _registration("white-lion-node3", 3),
            ),
            admitted_at_utc=NOW,
        )


def test_rejects_unqualified_descendant_scope_claim() -> None:
    plan = _plan(ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS)
    with pytest.raises(
        ProductionDistributedNetworkScopeError,
        match="descendant scope is not production-qualified",
    ):
        admit_production_distributed_network_scope(
            plan=plan,
            plan_sha256=production_distributed_capture_sha256(plan),
            step_id="14232.0",
            registrations=(
                _registration("white-lion-node1", 1),
                _registration("white-lion-node3", 3),
            ),
            admitted_at_utc=NOW,
        )


def test_codec_rejects_noncanonical_payload() -> None:
    payload = encode_production_distributed_network_scope_record(
        _registration("white-lion-node1", 1)
    )
    with pytest.raises(
        ProductionDistributedNetworkScopeDecodeError,
        match="noncanonical",
    ):
        decode_production_distributed_network_scope_record(
            payload.replace(b"\n", b" \n")
        )


def test_registration_rejects_cgroup_outside_named_step() -> None:
    with pytest.raises(ValueError, match="step_cgroup_path is invalid"):
        ProductionNetworkStepRegistration(
            run_id="distributed-network-001",
            job_id=14232,
            step_id="14232.0",
            node_name="white-lion-node1",
            boot_id="11111111-1111-4111-8111-111111111111",
            step_cgroup_path="/sys/fs/cgroup/slurm/job_14232/step_1",
            step_cgroup_id=101,
            local_task_count=1,
            subject_identity_sha256="1" * 64,
            registered_at_utc=NOW,
        )
