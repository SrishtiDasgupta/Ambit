from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_capture import (
    ProductionDistributedCaptureError,
    assemble_production_distributed_capture_outcome,
    assess_production_distributed_readiness,
    authorize_production_distributed_launch,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


NOW = datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc)
DIGEST_A = "a" * 64
DIGEST_B = "b" * 64
DIGEST_C = "c" * 64
DIGEST_D = "d" * 64
BOOT_1 = "11111111-1111-4111-8111-111111111111"
BOOT_2 = "22222222-2222-4222-8222-222222222222"


def _scopes() -> tuple[ProductionDistributedChannelScope, ...]:
    values = {
        SensorChannel.PROCESS_LIFECYCLE: (
            ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS
        ),
        SensorChannel.FILESYSTEM: (
            ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS
        ),
        SensorChannel.NETWORK_SERVICE: ProductionChannelCaptureScope.EXACT_CGROUP,
        SensorChannel.CREDENTIAL_CONTEXT: ProductionChannelCaptureScope.NODE_SNAPSHOT,
        SensorChannel.SLURM: ProductionChannelCaptureScope.ALLOCATION,
        SensorChannel.APPTAINER: ProductionChannelCaptureScope.INVOCATION,
        SensorChannel.DEVICE_ACCELERATOR: (
            ProductionChannelCaptureScope.RESOURCE_CONDITIONAL
        ),
    }
    return tuple(
        ProductionDistributedChannelScope(channel=channel, scope=values[channel])
        for channel in SensorChannel
    )


def _plan() -> ProductionDistributedCapturePlan:
    return ProductionDistributedCapturePlan(
        run_id="distributed-lammps-001",
        nonce=DIGEST_A,
        cluster_name="white-lion",
        job_id=14230,
        expected_nodes=("white-lion-node1", "white-lion-node3"),
        release_sha256=DIGEST_B,
        compatibility_manifest_sha256=DIGEST_C,
        sensor_bundle_plan_sha256=DIGEST_D,
        channel_scopes=_scopes(),
        created_at_utc=NOW,
    )


def _ready(node: str, boot_id: str, cgroup_id: int) -> ProductionNodeCaptureReady:
    return ProductionNodeCaptureReady(
        run_id="distributed-lammps-001",
        nonce=DIGEST_A,
        cluster_name="white-lion",
        job_id=14230,
        node_name=node,
        boot_id=boot_id,
        job_cgroup_path=f"/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14230/{node}",
        job_cgroup_id=cgroup_id,
        activation_implementation_sha256=DIGEST_B,
        channel_precondition_sha256=tuple(
            (channel, chr(ord("1") + index) * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=NOW,
    )


def _terminal(
    node: str, boot_id: str, *, qualified: bool = True
) -> ProductionNodeCaptureTerminal:
    return ProductionNodeCaptureTerminal(
        run_id="distributed-lammps-001",
        job_id=14230,
        node_name=node,
        boot_id=boot_id,
        evidence_manifest_sha256=DIGEST_C,
        sensor_bundle_outcome_sha256=DIGEST_D,
        qualified=qualified,
        failure_codes=() if qualified else ("network-service-failed",),
        finished_at_utc=NOW,
    )


def test_complete_readiness_authorizes_exact_expected_node_set() -> None:
    plan = _plan()
    registrations = (
        _ready("white-lion-node1", BOOT_1, 101),
        _ready("white-lion-node3", BOOT_2, 303),
    )

    assessment = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256=DIGEST_A,
        registrations=registrations,
        failures=(),
        assessed_at_utc=NOW,
    )
    authorization = authorize_production_distributed_launch(plan, assessment)

    assert assessment.authorized is True
    assert assessment.ready_nodes == plan.expected_nodes
    assert assessment.missing_nodes == ()
    assert assessment.failed_nodes == ()
    assert authorization.expected_nodes == plan.expected_nodes
    assert authorization.registration_set_sha256 == assessment.registration_set_sha256


def test_missing_node_is_recorded_and_cannot_authorize_launch() -> None:
    plan = _plan()
    assessment = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256=DIGEST_A,
        registrations=(_ready("white-lion-node1", BOOT_1, 101),),
        failures=(),
        assessed_at_utc=NOW,
    )

    assert assessment.authorized is False
    assert assessment.missing_nodes == ("white-lion-node3",)
    assert assessment.failure_codes == ("missing-node-registration",)
    with pytest.raises(
        ProductionDistributedCaptureError,
        match="readiness does not authorize launch",
    ):
        authorize_production_distributed_launch(plan, assessment)


def test_explicit_node_failure_is_not_reclassified_as_missing() -> None:
    plan = _plan()
    failure = ProductionNodeCaptureFailure(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name="white-lion-node3",
        boot_id=BOOT_2,
        reason_code="network-descendant-scope-not-qualified",
        evidence_sha256=DIGEST_D,
        failed_at_utc=NOW,
    )
    assessment = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256=DIGEST_A,
        registrations=(_ready("white-lion-node1", BOOT_1, 101),),
        failures=(failure,),
        assessed_at_utc=NOW,
    )

    assert assessment.missing_nodes == ()
    assert assessment.failed_nodes == ("white-lion-node3",)
    assert assessment.failure_codes == ("node-activation-failed",)


def test_registration_outside_frozen_allocation_is_rejected() -> None:
    with pytest.raises(
        ProductionDistributedCaptureError,
        match="registration node set is not contained",
    ):
        assess_production_distributed_readiness(
            plan=_plan(),
            plan_sha256=DIGEST_A,
            registrations=(_ready("white-lion-node9", BOOT_1, 909),),
            failures=(),
            assessed_at_utc=NOW,
        )


def test_terminal_assembly_retains_missing_and_failed_nodes() -> None:
    plan = _plan()
    registrations = (
        _ready("white-lion-node1", BOOT_1, 101),
        _ready("white-lion-node3", BOOT_2, 303),
    )
    assessment = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256=DIGEST_A,
        registrations=registrations,
        failures=(),
        assessed_at_utc=NOW,
    )
    authorization = authorize_production_distributed_launch(plan, assessment)

    outcome = assemble_production_distributed_capture_outcome(
        plan=plan,
        authorization=authorization,
        authorization_sha256=DIGEST_B,
        terminals=(
            _terminal("white-lion-node1", BOOT_1),
            _terminal("white-lion-node3", BOOT_2, qualified=False),
        ),
        finished_at_utc=NOW,
    )

    assert outcome.qualified is False
    assert outcome.terminal_nodes == plan.expected_nodes
    assert outcome.missing_nodes == ()
    assert outcome.failed_nodes == ("white-lion-node3",)
    assert outcome.failure_codes == ("node-terminal-unqualified",)


def test_plan_rejects_unsorted_or_incomplete_channel_scope() -> None:
    with pytest.raises(ValueError):
        ProductionDistributedCapturePlan(
            run_id="distributed-lammps-001",
            nonce=DIGEST_A,
            cluster_name="white-lion",
            job_id=14230,
            expected_nodes=("white-lion-node3", "white-lion-node1"),
            release_sha256=DIGEST_B,
            compatibility_manifest_sha256=DIGEST_C,
            sensor_bundle_plan_sha256=DIGEST_D,
            channel_scopes=_scopes()[:-1],
            created_at_utc=NOW,
        )
