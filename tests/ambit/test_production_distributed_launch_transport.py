from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportError,
    accept_production_distributed_launch_transport_payload,
    make_production_distributed_launch_transport_envelope,
    verify_production_distributed_launch_transport_session,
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
from src.ambit.storage.json_production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportDecodeError,
    decode_production_distributed_launch_transport_frame,
    decode_production_distributed_launch_transport_record,
    encode_production_distributed_launch_transport_frame,
    encode_production_distributed_launch_transport_record,
)
from src.ambit.storage.json_production_distributed_network_scope import (
    encode_production_distributed_network_scope_record,
)
from src.ambit.storage.json_production_distributed_slurm_launch import (
    encode_production_distributed_slurm_launch_record,
)


NOW = datetime(2026, 10, 27, 21, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"
BOOT = "11111111-1111-4111-8111-111111111111"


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
        run_id="transport-001", nonce="a" * 64, cluster_name="white-lion",
        job_id=14243, expected_nodes=(NODE,), release_sha256="b" * 64,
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
    allocation = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id, job_id=plan.job_id, plan_sha256=plan_sha256,
        registration_set_sha256="e" * 64, expected_nodes=plan.expected_nodes,
        authorized_at_utc=NOW,
    )
    allocation_sha256 = _sha256(
        encode_production_distributed_capture_record(allocation)
    )
    session = ProductionDistributedLaunchTransportSession(
        run_id=plan.run_id, job_id=plan.job_id, step_id="14243.0",
        node_name=NODE, boot_id=BOOT, session_nonce="f" * 64,
        plan_sha256=plan_sha256,
        allocation_authorization_sha256=allocation_sha256,
        peer_certificate_sha256="1" * 64,
        transport_implementation_sha256="2" * 64,
        established_at_utc=NOW,
    )
    return plan, plan_sha256, allocation, allocation_sha256, session


def _payloads():
    registration = ProductionNetworkStepRegistration(
        run_id="transport-001", job_id=14243, step_id="14243.0",
        node_name=NODE, boot_id=BOOT,
        step_cgroup_path="/sys/fs/cgroup/slurm/job_14243/step_0",
        step_cgroup_id=100, local_task_count=1,
        subject_identity_sha256="3" * 64, registered_at_utc=NOW,
    )
    fork = ProductionSlurmTaskForkObservation(
        run_id="transport-001", job_id=14243, step_id="14243.0",
        node_name=NODE, local_task_id=0, task_pid=700, boot_id=BOOT,
        process_start_ticks=900,
        step_cgroup_path=registration.step_cgroup_path,
        step_cgroup_id=registration.step_cgroup_id,
        process_lifetime_identity_sha256=registration.subject_identity_sha256,
        observed_at_utc=NOW,
    )
    authorization = ProductionSlurmNodeTaskAuthorization(
        run_id="transport-001", job_id=14243, step_id="14243.0",
        node_name=NODE, local_task_id=0, task_pid=700, step_cgroup_id=100,
        process_lifetime_identity_sha256="3" * 64, plan_sha256="4" * 64,
        allocation_authorization_sha256="5" * 64,
        network_scope_admission_sha256="6" * 64,
        task_fork_set_sha256="7" * 64, authorized_at_utc=NOW,
    )
    abort = ProductionDistributedLaunchTransportAbort(
        run_id="transport-001", job_id=14243, step_id="14243.0",
        node_name=NODE, reason_code="missing-node-fork",
        detail_sha256="8" * 64, observed_at_utc=NOW,
    )
    return (
        (ProductionLaunchTransportMessageType.NETWORK_REGISTRATION,
         ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
         encode_production_distributed_network_scope_record(registration), registration),
        (ProductionLaunchTransportMessageType.TASK_FORK,
         ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
         encode_production_distributed_slurm_launch_record(fork), fork),
        (ProductionLaunchTransportMessageType.TASK_AUTHORIZATION,
         ProductionLaunchTransportDirection.COORDINATOR_TO_NODE,
         encode_production_distributed_slurm_launch_record(authorization), authorization),
        (ProductionLaunchTransportMessageType.ABORT,
         ProductionLaunchTransportDirection.COORDINATOR_TO_NODE,
         encode_production_distributed_launch_transport_record(abort), abort),
    )


def test_session_binds_actual_tls_certificate_and_frozen_authorization() -> None:
    plan, plan_digest, allocation, allocation_digest, session = _context()
    verify_production_distributed_launch_transport_session(
        session=session, plan=plan, plan_sha256=plan_digest,
        allocation_authorization=allocation,
        allocation_authorization_sha256=allocation_digest,
        actual_peer_certificate_sha256="1" * 64,
    )
    for value in (session,):
        payload = encode_production_distributed_launch_transport_record(value)
        assert decode_production_distributed_launch_transport_record(payload) == value
    with pytest.raises(
        ProductionDistributedLaunchTransportError,
        match="session identity disagrees",
    ):
        verify_production_distributed_launch_transport_session(
            session=session, plan=plan, plan_sha256=plan_digest,
            allocation_authorization=allocation,
            allocation_authorization_sha256=allocation_digest,
            actual_peer_certificate_sha256="9" * 64,
        )


def test_each_payload_type_is_framed_and_semantically_checked() -> None:
    *_, session = _context()
    for sequence, (message_type, direction, payload, expected) in enumerate(
        _payloads(), start=1
    ):
        envelope = make_production_distributed_launch_transport_envelope(
            session=session, direction=direction, message_type=message_type,
            sequence=sequence, payload=payload, sent_at_utc=NOW,
        )
        frame = encode_production_distributed_launch_transport_frame(
            envelope, payload
        )
        decoded_envelope, decoded_payload = (
            decode_production_distributed_launch_transport_frame(frame)
        )
        assert accept_production_distributed_launch_transport_payload(
            session=session, envelope=decoded_envelope, payload=decoded_payload,
            expected_direction=direction, expected_sequence=sequence,
        ) == expected


def test_rejects_replay_digest_change_and_payload_type_substitution() -> None:
    *_, session = _context()
    message_type, direction, payload, _ = _payloads()[0]
    envelope = make_production_distributed_launch_transport_envelope(
        session=session, direction=direction, message_type=message_type,
        sequence=1, payload=payload, sent_at_utc=NOW,
    )
    with pytest.raises(ProductionDistributedLaunchTransportError, match="disagrees"):
        accept_production_distributed_launch_transport_payload(
            session=session, envelope=envelope, payload=payload,
            expected_direction=direction, expected_sequence=2,
        )
    with pytest.raises(ProductionDistributedLaunchTransportError, match="disagrees"):
        accept_production_distributed_launch_transport_payload(
            session=session, envelope=envelope, payload=payload + b"x",
            expected_direction=direction, expected_sequence=1,
        )
    wrong = replace(
        envelope, message_type=ProductionLaunchTransportMessageType.TASK_FORK,
        payload_sha256=_sha256(payload),
    )
    with pytest.raises(
        ProductionDistributedLaunchTransportError,
        match="payload type",
    ):
        accept_production_distributed_launch_transport_payload(
            session=session, envelope=wrong, payload=payload,
            expected_direction=direction, expected_sequence=1,
        )


def test_authorized_launch_envelope_rejects_readiness_message_types() -> None:
    *_, session = _context()
    with pytest.raises(
        ProductionDistributedLaunchTransportError,
        match="outside authorized launch transport",
    ):
        make_production_distributed_launch_transport_envelope(
            session=session,
            direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
            message_type=ProductionLaunchTransportMessageType.NODE_READINESS,
            sequence=1,
            payload=b"readiness\n",
            sent_at_utc=NOW,
        )


def test_frame_rejects_trailing_and_oversized_bytes() -> None:
    *_, session = _context()
    message_type, direction, payload, _ = _payloads()[0]
    envelope = make_production_distributed_launch_transport_envelope(
        session=session, direction=direction, message_type=message_type,
        sequence=1, payload=payload, sent_at_utc=NOW,
    )
    frame = encode_production_distributed_launch_transport_frame(envelope, payload)
    with pytest.raises(
        ProductionDistributedLaunchTransportDecodeError,
        match="length disagrees",
    ):
        decode_production_distributed_launch_transport_frame(frame + b"x")
    with pytest.raises(ValueError, match="oversized"):
        encode_production_distributed_launch_transport_frame(
            envelope, b"x" * (1024 * 1024 + 1)
        )
