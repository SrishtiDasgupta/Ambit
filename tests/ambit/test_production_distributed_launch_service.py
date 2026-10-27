from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_launch_coordinator import (
    ProductionDistributedLaunchCoordinator,
)
from src.ambit.production_distributed_launch_service import (
    ProductionDistributedLaunchServiceError,
    run_production_distributed_launch_coordinator_exchange,
    run_production_distributed_launch_node_exchange,
)
from src.ambit.production_distributed_launch_transport import (
    make_production_distributed_launch_transport_envelope,
)
from src.ambit.production_distributed_launch_transport_tls import (
    send_production_distributed_launch_transport_frame,
    send_production_distributed_launch_transport_session,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
)
from src.ambit.schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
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
    decode_production_distributed_slurm_launch_record,
    encode_production_distributed_slurm_launch_record,
)


NOW = datetime(2026, 10, 27, 23, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"
BOOT = "11111111-1111-4111-8111-111111111111"
NODE_CERTIFICATE = b"node-certificate"
COORDINATOR_CERTIFICATE = b"coordinator-certificate"


class BufferedAuthenticatedConnection:
    def __init__(self, *, incoming: bytes = b"", certificate: bytes):
        self.incoming = bytearray(incoming)
        self.sent = bytearray()
        self.certificate = certificate
        self.timeouts = []

    def settimeout(self, value: float) -> None:
        self.timeouts.append(value)

    def recv(self, size: int) -> bytes:
        if not self.incoming:
            return b""
        count = min(size, 7, len(self.incoming))
        result = bytes(self.incoming[:count])
        del self.incoming[:count]
        return result

    def sendall(self, payload: bytes) -> None:
        self.sent.extend(payload)

    def getpeercert(self, binary_form: bool = False) -> object:
        return self.certificate if binary_form else {}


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
        run_id="service-001", nonce="a" * 64, cluster_name="white-lion",
        job_id=14246, expected_nodes=(NODE,), release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _records():
    plan = _plan()
    plan_sha256 = production_distributed_capture_sha256(plan)
    allocation = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id, job_id=plan.job_id, plan_sha256=plan_sha256,
        registration_set_sha256="e" * 64, expected_nodes=plan.expected_nodes,
        authorized_at_utc=NOW,
    )
    allocation_sha256 = hashlib.sha256(
        encode_production_distributed_capture_record(allocation)
    ).hexdigest()
    node_certificate_sha256 = hashlib.sha256(NODE_CERTIFICATE).hexdigest()
    session = ProductionDistributedLaunchTransportSession(
        run_id=plan.run_id, job_id=plan.job_id, step_id="14246.0",
        node_name=NODE, boot_id=BOOT, session_nonce="f" * 64,
        plan_sha256=plan_sha256,
        allocation_authorization_sha256=allocation_sha256,
        peer_certificate_sha256=node_certificate_sha256,
        transport_implementation_sha256="1" * 64,
        established_at_utc=NOW,
    )
    registration = ProductionNetworkStepRegistration(
        run_id=plan.run_id, job_id=plan.job_id, step_id=session.step_id,
        node_name=NODE, boot_id=BOOT,
        step_cgroup_path="/sys/fs/cgroup/slurm/job_14246/step_0",
        step_cgroup_id=100, local_task_count=1,
        subject_identity_sha256="2" * 64, registered_at_utc=NOW,
    )
    fork = ProductionSlurmTaskForkObservation(
        run_id=plan.run_id, job_id=plan.job_id, step_id=session.step_id,
        node_name=NODE, local_task_id=0, task_pid=700, boot_id=BOOT,
        process_start_ticks=900,
        step_cgroup_path=registration.step_cgroup_path,
        step_cgroup_id=registration.step_cgroup_id,
        process_lifetime_identity_sha256=registration.subject_identity_sha256,
        observed_at_utc=NOW,
    )
    coordinator = ProductionDistributedLaunchCoordinator(
        plan=plan, plan_sha256=plan_sha256,
        allocation_authorization=allocation,
        allocation_authorization_sha256=allocation_sha256,
        step_id=session.step_id,
        expected_peer_certificate_sha256=((NODE, node_certificate_sha256),),
        expected_transport_implementation_sha256="1" * 64,
        deadline_monotonic=100,
    )
    return coordinator, session, registration, fork


def _node_request(session, registration, fork) -> bytes:
    connection = BufferedAuthenticatedConnection(certificate=COORDINATOR_CERTIFICATE)
    send_production_distributed_launch_transport_session(connection, session)
    for sequence, message_type, payload in (
        (
            1,
            ProductionLaunchTransportMessageType.NETWORK_REGISTRATION,
            encode_production_distributed_network_scope_record(registration),
        ),
        (
            2,
            ProductionLaunchTransportMessageType.TASK_FORK,
            encode_production_distributed_slurm_launch_record(fork),
        ),
    ):
        envelope = make_production_distributed_launch_transport_envelope(
            session=session,
            direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
            message_type=message_type, sequence=sequence, payload=payload,
            sent_at_utc=NOW,
        )
        send_production_distributed_launch_transport_frame(
            connection, envelope, payload
        )
    return bytes(connection.sent)


def test_coordinator_and_node_complete_one_authenticated_exchange(
    tmp_path: Path,
) -> None:
    coordinator, session, registration, fork = _records()
    request = _node_request(session, registration, fork)
    server = BufferedAuthenticatedConnection(
        incoming=request, certificate=NODE_CERTIFICATE
    )
    result = run_production_distributed_launch_coordinator_exchange(
        coordinator=coordinator, connections=(server,),
        authorized_at_utc=NOW, clock=lambda: 10,
    )
    assert result.delivered_nodes == (NODE,)

    destination = tmp_path / "authorization.json"
    client = BufferedAuthenticatedConnection(
        incoming=bytes(server.sent), certificate=COORDINATOR_CERTIFICATE
    )
    authorization = run_production_distributed_launch_node_exchange(
        connection=client, session=session,
        expected_coordinator_certificate_sha256=(
            hashlib.sha256(COORDINATOR_CERTIFICATE).hexdigest()
        ),
        registration=registration, task_fork=fork,
        authorization_destination=destination, sent_at_utc=NOW,
        deadline_monotonic=20.0, clock=lambda: 10.0,
    )

    assert bytes(client.sent) == request
    assert decode_production_distributed_slurm_launch_record(
        destination.read_bytes()
    ) == authorization


def test_node_rejects_coordinator_certificate_substitution(tmp_path: Path) -> None:
    _, session, registration, fork = _records()
    destination = tmp_path / "authorization.json"
    with pytest.raises(
        ProductionDistributedLaunchServiceError,
        match="certificate disagrees",
    ):
        run_production_distributed_launch_node_exchange(
            connection=BufferedAuthenticatedConnection(
                certificate=b"substituted"
            ),
            session=session,
            expected_coordinator_certificate_sha256=(
                hashlib.sha256(COORDINATOR_CERTIFICATE).hexdigest()
            ),
            registration=registration,
            task_fork=fork,
            authorization_destination=destination,
            sent_at_utc=NOW,
            deadline_monotonic=20.0,
            clock=lambda: 10.0,
        )
    assert not destination.exists()
