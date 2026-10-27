from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_launch_coordinator import (
    ProductionDistributedLaunchCoordinator,
    ProductionDistributedLaunchCoordinatorError,
)
from src.ambit.production_distributed_launch_transport import (
    accept_production_distributed_launch_transport_payload,
    make_production_distributed_launch_transport_envelope,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
)
from src.ambit.schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportAbort,
    ProductionDistributedLaunchTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)
from src.ambit.schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from src.ambit.schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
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
    encode_production_distributed_slurm_launch_record,
)


NOW = datetime(2026, 10, 27, 22, 0, tzinfo=timezone.utc)
NODES = ("white-lion-node1", "white-lion-node3")
CERTIFICATES = ((NODES[0], "1" * 64), (NODES[1], "3" * 64))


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
        run_id="coordinator-001", nonce="a" * 64,
        cluster_name="white-lion", job_id=14245, expected_nodes=NODES,
        release_sha256="b" * 64, compatibility_manifest_sha256="c" * 64,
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
    allocation = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id, job_id=plan.job_id, plan_sha256=plan_sha256,
        registration_set_sha256="e" * 64, expected_nodes=plan.expected_nodes,
        authorized_at_utc=NOW,
    )
    allocation_sha256 = _sha256(
        encode_production_distributed_capture_record(allocation)
    )
    coordinator = ProductionDistributedLaunchCoordinator(
        plan=plan, plan_sha256=plan_sha256,
        allocation_authorization=allocation,
        allocation_authorization_sha256=allocation_sha256,
        step_id="14245.0",
        expected_peer_certificate_sha256=CERTIFICATES,
        expected_transport_implementation_sha256="f" * 64,
        deadline_monotonic=100,
    )
    return coordinator, plan, plan_sha256, allocation_sha256


def _session(node: str, plan_sha256: str, allocation_sha256: str):
    index = 1 if node.endswith("1") else 3
    return ProductionDistributedLaunchTransportSession(
        run_id="coordinator-001", job_id=14245, step_id="14245.0",
        node_name=node,
        boot_id=(
            "11111111-1111-4111-8111-111111111111"
            if index == 1
            else "33333333-3333-4333-8333-333333333333"
        ),
        session_nonce=str(index) * 64, plan_sha256=plan_sha256,
        allocation_authorization_sha256=allocation_sha256,
        peer_certificate_sha256=str(index) * 64,
        transport_implementation_sha256="f" * 64,
        established_at_utc=NOW,
    )


def _records(session: ProductionDistributedLaunchTransportSession):
    index = 1 if session.node_name.endswith("1") else 3
    registration = ProductionNetworkStepRegistration(
        run_id=session.run_id, job_id=session.job_id,
        step_id=session.step_id, node_name=session.node_name,
        boot_id=session.boot_id,
        step_cgroup_path=(
            f"/sys/fs/cgroup/slurm/job_14245/step_0/{session.node_name}"
        ),
        step_cgroup_id=100 + index, local_task_count=1,
        subject_identity_sha256=str(index) * 64, registered_at_utc=NOW,
    )
    fork = ProductionSlurmTaskForkObservation(
        run_id=session.run_id, job_id=session.job_id,
        step_id=session.step_id, node_name=session.node_name,
        local_task_id=0, task_pid=700 + index, boot_id=session.boot_id,
        process_start_ticks=900 + index,
        step_cgroup_path=registration.step_cgroup_path,
        step_cgroup_id=registration.step_cgroup_id,
        process_lifetime_identity_sha256=registration.subject_identity_sha256,
        observed_at_utc=NOW,
    )
    return registration, fork


def _submit(coordinator, session, record, sequence, message_type):
    if isinstance(record, ProductionNetworkStepRegistration):
        payload = encode_production_distributed_network_scope_record(record)
    else:
        payload = encode_production_distributed_slurm_launch_record(record)
    envelope = make_production_distributed_launch_transport_envelope(
        session=session,
        direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
        message_type=message_type, sequence=sequence, payload=payload,
        sent_at_utc=NOW,
    )
    coordinator.accept_node_payload(
        node_name=session.node_name, envelope=envelope, payload=payload,
        now_monotonic=10,
    )


def test_complete_authenticated_node_set_authorizes_every_task() -> None:
    coordinator, _, plan_sha256, allocation_sha256 = _context()
    sessions = tuple(
        _session(node, plan_sha256, allocation_sha256) for node in NODES
    )
    for session, (_, certificate) in zip(sessions, CERTIFICATES):
        coordinator.register_session(
            session=session, actual_peer_certificate_sha256=certificate,
            now_monotonic=1,
        )
        registration, fork = _records(session)
        _submit(
            coordinator, session, registration, 1,
            ProductionLaunchTransportMessageType.NETWORK_REGISTRATION,
        )
        _submit(
            coordinator, session, fork, 2,
            ProductionLaunchTransportMessageType.TASK_FORK,
        )

    result = coordinator.authorize(authorized_at_utc=NOW, now_monotonic=20)

    assert tuple(item.node_name for item in result.task_authorizations) == NODES
    assert tuple(item.node_name for item in result.outbound_frames) == NODES
    for session, frame in zip(sessions, result.outbound_frames):
        decoded = accept_production_distributed_launch_transport_payload(
            session=session, envelope=frame.envelope, payload=frame.payload,
            expected_direction=(
                ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
            ),
            expected_sequence=1,
        )
        assert isinstance(decoded, ProductionSlurmNodeTaskAuthorization)


def test_rejects_duplicate_session_and_fork_before_registration() -> None:
    coordinator, _, plan_sha256, allocation_sha256 = _context()
    session = _session(NODES[0], plan_sha256, allocation_sha256)
    coordinator.register_session(
        session=session, actual_peer_certificate_sha256="1" * 64,
        now_monotonic=1,
    )
    with pytest.raises(
        ProductionDistributedLaunchCoordinatorError,
        match="duplicated",
    ):
        coordinator.register_session(
            session=session, actual_peer_certificate_sha256="1" * 64,
            now_monotonic=2,
        )
    _, fork = _records(session)
    with pytest.raises(
        ProductionDistributedLaunchCoordinatorError,
        match="duplicated or reordered",
    ):
        _submit(
            coordinator, session, fork, 1,
            ProductionLaunchTransportMessageType.TASK_FORK,
        )


def test_missing_node_cannot_authorize_and_abort_is_explicit() -> None:
    coordinator, _, plan_sha256, allocation_sha256 = _context()
    session = _session(NODES[0], plan_sha256, allocation_sha256)
    coordinator.register_session(
        session=session, actual_peer_certificate_sha256="1" * 64,
        now_monotonic=1,
    )
    registration, fork = _records(session)
    _submit(
        coordinator, session, registration, 1,
        ProductionLaunchTransportMessageType.NETWORK_REGISTRATION,
    )
    _submit(
        coordinator, session, fork, 2,
        ProductionLaunchTransportMessageType.TASK_FORK,
    )
    with pytest.raises(
        ProductionDistributedLaunchCoordinatorError,
        match="does not cover",
    ):
        coordinator.authorize(authorized_at_utc=NOW, now_monotonic=20)
    frames = coordinator.abort(
        reason_code="missing-node-fork", detail_sha256="9" * 64,
        observed_at_utc=NOW,
    )
    decoded = accept_production_distributed_launch_transport_payload(
        session=session, envelope=frames[0].envelope,
        payload=frames[0].payload,
        expected_direction=(
            ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
        ),
        expected_sequence=1,
    )
    assert isinstance(decoded, ProductionDistributedLaunchTransportAbort)


def test_deadline_and_certificate_substitution_fail_closed() -> None:
    coordinator, _, plan_sha256, allocation_sha256 = _context()
    session = _session(NODES[0], plan_sha256, allocation_sha256)
    with pytest.raises(
        ProductionDistributedLaunchCoordinatorError,
        match="not frozen",
    ):
        coordinator.register_session(
            session=session, actual_peer_certificate_sha256="8" * 64,
            now_monotonic=1,
        )
    with pytest.raises(
        ProductionDistributedLaunchCoordinatorError,
        match="deadline expired",
    ):
        coordinator.register_session(
            session=session, actual_peer_certificate_sha256="1" * 64,
            now_monotonic=101,
        )
