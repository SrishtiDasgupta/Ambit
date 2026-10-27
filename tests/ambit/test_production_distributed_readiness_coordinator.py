from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_launch_transport import (
    accept_production_distributed_readiness_transport_payload,
    make_production_distributed_readiness_transport_envelope,
)
from src.ambit.production_distributed_readiness_coordinator import (
    ProductionDistributedReadinessCoordinator,
    ProductionDistributedReadinessCoordinatorError,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
)
from src.ambit.schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportAbort,
    ProductionDistributedReadinessTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
)


NOW = datetime(2026, 10, 28, 0, 0, tzinfo=timezone.utc)
NODES = ("white-lion-node1", "white-lion-node3")
BOOTS = (
    "11111111-1111-4111-8111-111111111111",
    "33333333-3333-4333-8333-333333333333",
)
CERTIFICATES = ((NODES[0], "1" * 64), (NODES[1], "3" * 64))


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
        run_id="readiness-coordinator-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14251,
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


def _context():
    plan = _plan()
    plan_sha256 = production_distributed_capture_sha256(plan)
    coordinator = ProductionDistributedReadinessCoordinator(
        plan=plan,
        plan_sha256=plan_sha256,
        step_id="14251.0",
        expected_peer_certificate_sha256=CERTIFICATES,
        expected_transport_implementation_sha256="f" * 64,
        deadline_monotonic=100,
    )
    sessions = tuple(
        ProductionDistributedReadinessTransportSession(
            run_id=plan.run_id,
            job_id=plan.job_id,
            step_id="14251.0",
            node_name=node,
            boot_id=boot,
            session_nonce=str(index + 5) * 64,
            plan_sha256=plan_sha256,
            peer_certificate_sha256=certificate,
            transport_implementation_sha256="f" * 64,
            established_at_utc=NOW,
        )
        for index, ((node, certificate), boot) in enumerate(
            zip(CERTIFICATES, BOOTS)
        )
    )
    return coordinator, plan, sessions


def _ready(plan, node, boot, index):
    return ProductionNodeCaptureReady(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name=node,
        boot_id=boot,
        job_cgroup_path=f"/sys/fs/cgroup/slurm/job_{plan.job_id}/{node}",
        job_cgroup_id=100 + index,
        activation_implementation_sha256=str(index + 4) * 64,
        channel_precondition_sha256=tuple(
            (channel, str(index + channel_index + 1) * 64)
            for channel_index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=NOW,
    )


def _submit(coordinator, session, outcome, message_type):
    payload = encode_production_distributed_capture_record(outcome)
    envelope = make_production_distributed_readiness_transport_envelope(
        session=session,
        direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
        message_type=message_type,
        sequence=1,
        payload=payload,
        sent_at_utc=NOW,
    )
    coordinator.accept_node_outcome(
        node_name=session.node_name,
        envelope=envelope,
        payload=payload,
        now_monotonic=10,
    )


def test_complete_authenticated_readiness_authorizes_allocation() -> None:
    coordinator, plan, sessions = _context()
    for index, (session, (_, certificate)) in enumerate(
        zip(sessions, CERTIFICATES)
    ):
        coordinator.register_session(
            session=session,
            actual_peer_certificate_sha256=certificate,
            now_monotonic=1,
        )
        _submit(
            coordinator,
            session,
            _ready(plan, session.node_name, session.boot_id, index),
            ProductionLaunchTransportMessageType.NODE_READINESS,
        )

    result = coordinator.complete(assessed_at_utc=NOW, now_monotonic=20)

    assert result.assessment.authorized is True
    assert isinstance(result.authorization, ProductionDistributedLaunchAuthorization)
    assert tuple(frame.node_name for frame in result.outbound_frames) == NODES
    for session, frame in zip(sessions, result.outbound_frames):
        assert accept_production_distributed_readiness_transport_payload(
            session=session,
            envelope=frame.envelope,
            payload=frame.payload,
            expected_direction=(
                ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
            ),
            expected_sequence=1,
        ) == result.authorization


def test_explicit_node_failure_aborts_every_authenticated_node() -> None:
    coordinator, plan, sessions = _context()
    for session, (_, certificate) in zip(sessions, CERTIFICATES):
        coordinator.register_session(
            session=session,
            actual_peer_certificate_sha256=certificate,
            now_monotonic=1,
        )
    _submit(
        coordinator,
        sessions[0],
        _ready(plan, sessions[0].node_name, sessions[0].boot_id, 0),
        ProductionLaunchTransportMessageType.NODE_READINESS,
    )
    failure = ProductionNodeCaptureFailure(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name=sessions[1].node_name,
        boot_id=sessions[1].boot_id,
        reason_code="node-activation-failed",
        evidence_sha256="9" * 64,
        failed_at_utc=NOW,
    )
    _submit(
        coordinator,
        sessions[1],
        failure,
        ProductionLaunchTransportMessageType.NODE_FAILURE,
    )

    result = coordinator.complete(assessed_at_utc=NOW, now_monotonic=20)

    assert result.assessment.authorized is False
    assert result.authorization is None
    assert result.assessment.failed_nodes == (NODES[1],)
    for session, frame in zip(sessions, result.outbound_frames):
        decoded = accept_production_distributed_readiness_transport_payload(
            session=session,
            envelope=frame.envelope,
            payload=frame.payload,
            expected_direction=(
                ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
            ),
            expected_sequence=1,
        )
        assert isinstance(decoded, ProductionDistributedLaunchTransportAbort)


def test_missing_node_is_pending_then_aborted_at_deadline() -> None:
    coordinator, plan, sessions = _context()
    coordinator.register_session(
        session=sessions[0],
        actual_peer_certificate_sha256=CERTIFICATES[0][1],
        now_monotonic=1,
    )
    with pytest.raises(
        ProductionDistributedReadinessCoordinatorError,
        match="duplicated",
    ):
        coordinator.register_session(
            session=sessions[0],
            actual_peer_certificate_sha256=CERTIFICATES[0][1],
            now_monotonic=2,
        )
    _submit(
        coordinator,
        sessions[0],
        _ready(plan, sessions[0].node_name, sessions[0].boot_id, 0),
        ProductionLaunchTransportMessageType.NODE_READINESS,
    )
    with pytest.raises(
        ProductionDistributedReadinessCoordinatorError,
        match="still pending",
    ):
        coordinator.complete(assessed_at_utc=NOW, now_monotonic=20)

    result = coordinator.complete(assessed_at_utc=NOW, now_monotonic=100)

    assert result.assessment.authorized is False
    assert result.assessment.missing_nodes == (NODES[1],)
    assert result.authorization is None
    assert tuple(frame.node_name for frame in result.outbound_frames) == (
        NODES[0],
    )
    decoded = accept_production_distributed_readiness_transport_payload(
        session=sessions[0],
        envelope=result.outbound_frames[0].envelope,
        payload=result.outbound_frames[0].payload,
        expected_direction=(
            ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
        ),
        expected_sequence=1,
    )
    assert isinstance(decoded, ProductionDistributedLaunchTransportAbort)
