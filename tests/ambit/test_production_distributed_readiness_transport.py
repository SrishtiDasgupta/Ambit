from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportError,
    accept_production_distributed_readiness_transport_payload,
    make_production_distributed_readiness_transport_envelope,
    verify_production_distributed_readiness_transport_session,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
    ProductionNodeCaptureReady,
)
from src.ambit.schemas.production_distributed_launch_transport import (
    ProductionDistributedReadinessTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
)
from src.ambit.storage.json_production_distributed_launch_transport import (
    decode_production_distributed_launch_transport_record,
    encode_production_distributed_launch_transport_record,
)


NOW = datetime(2026, 10, 27, 23, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"
BOOT = "33333333-3333-4333-8333-333333333333"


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
        run_id="readiness-transport-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14250,
        expected_nodes=(NODE,),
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
    session = ProductionDistributedReadinessTransportSession(
        run_id=plan.run_id,
        job_id=plan.job_id,
        step_id="14250.0",
        node_name=NODE,
        boot_id=BOOT,
        session_nonce="e" * 64,
        plan_sha256=plan_sha256,
        peer_certificate_sha256="f" * 64,
        transport_implementation_sha256="1" * 64,
        established_at_utc=NOW,
    )
    return plan, plan_sha256, session


def _ready(plan: ProductionDistributedCapturePlan) -> ProductionNodeCaptureReady:
    return ProductionNodeCaptureReady(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name=NODE,
        boot_id=BOOT,
        job_cgroup_path="/sys/fs/cgroup/slurm/job_14250",
        job_cgroup_id=1234,
        activation_implementation_sha256="2" * 64,
        channel_precondition_sha256=tuple(
            (channel, str(index + 3) * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=NOW,
    )


def test_readiness_session_is_canonical_and_does_not_claim_authorization() -> None:
    plan, plan_sha256, session = _context()
    payload = encode_production_distributed_launch_transport_record(session)
    assert decode_production_distributed_launch_transport_record(payload) == session
    assert b"allocation_authorization_sha256" not in payload
    verify_production_distributed_readiness_transport_session(
        session=session,
        plan=plan,
        plan_sha256=plan_sha256,
        actual_peer_certificate_sha256="f" * 64,
        expected_transport_implementation_sha256="1" * 64,
    )


def test_node_readiness_then_allocation_authorization_are_direction_bound() -> None:
    plan, _, session = _context()
    ready = _ready(plan)
    ready_payload = encode_production_distributed_capture_record(ready)
    ready_envelope = make_production_distributed_readiness_transport_envelope(
        session=session,
        direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
        message_type=ProductionLaunchTransportMessageType.NODE_READINESS,
        sequence=1,
        payload=ready_payload,
        sent_at_utc=NOW,
    )
    assert accept_production_distributed_readiness_transport_payload(
        session=session,
        envelope=ready_envelope,
        payload=ready_payload,
        expected_direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
        expected_sequence=1,
    ) == ready

    authorization = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id,
        job_id=plan.job_id,
        plan_sha256=session.plan_sha256,
        registration_set_sha256=hashlib.sha256(ready_payload).hexdigest(),
        expected_nodes=plan.expected_nodes,
        authorized_at_utc=NOW,
    )
    authorization_payload = encode_production_distributed_capture_record(
        authorization
    )
    authorization_envelope = (
        make_production_distributed_readiness_transport_envelope(
            session=session,
            direction=ProductionLaunchTransportDirection.COORDINATOR_TO_NODE,
            message_type=(
                ProductionLaunchTransportMessageType.ALLOCATION_AUTHORIZATION
            ),
            sequence=1,
            payload=authorization_payload,
            sent_at_utc=NOW,
        )
    )
    assert accept_production_distributed_readiness_transport_payload(
        session=session,
        envelope=authorization_envelope,
        payload=authorization_payload,
        expected_direction=ProductionLaunchTransportDirection.COORDINATOR_TO_NODE,
        expected_sequence=1,
    ) == authorization


def test_readiness_transport_rejects_replay_substitution_and_wrong_peer() -> None:
    plan, plan_sha256, session = _context()
    with pytest.raises(
        ProductionDistributedLaunchTransportError,
        match="session identity disagrees",
    ):
        verify_production_distributed_readiness_transport_session(
            session=session,
            plan=plan,
            plan_sha256=plan_sha256,
            actual_peer_certificate_sha256="9" * 64,
            expected_transport_implementation_sha256="1" * 64,
        )
    with pytest.raises(
        ProductionDistributedLaunchTransportError,
        match="session identity disagrees",
    ):
        verify_production_distributed_readiness_transport_session(
            session=session,
            plan=plan,
            plan_sha256=plan_sha256,
            actual_peer_certificate_sha256="f" * 64,
            expected_transport_implementation_sha256="9" * 64,
        )
    ready_payload = encode_production_distributed_capture_record(_ready(plan))
    envelope = make_production_distributed_readiness_transport_envelope(
        session=session,
        direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
        message_type=ProductionLaunchTransportMessageType.NODE_READINESS,
        sequence=1,
        payload=ready_payload,
        sent_at_utc=NOW,
    )
    with pytest.raises(ProductionDistributedLaunchTransportError, match="disagrees"):
        accept_production_distributed_readiness_transport_payload(
            session=session,
            envelope=envelope,
            payload=ready_payload,
            expected_direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
            expected_sequence=2,
        )
    wrong = replace(
        envelope,
        message_type=(
            ProductionLaunchTransportMessageType.ALLOCATION_AUTHORIZATION
        ),
    )
    with pytest.raises(
        ProductionDistributedLaunchTransportError,
        match="payload type or encoding",
    ):
        accept_production_distributed_readiness_transport_payload(
            session=session,
            envelope=wrong,
            payload=ready_payload,
            expected_direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
            expected_sequence=1,
        )
