from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_launch_service import (
    ProductionDistributedLaunchServiceError,
    ProductionDistributedReadinessCoordinatorExchange,
    run_production_distributed_readiness_coordinator_exchange,
    run_production_distributed_readiness_node_exchange,
)
from src.ambit.production_distributed_launch_transport import (
    accept_production_distributed_readiness_transport_payload,
    make_production_distributed_readiness_transport_envelope,
)
from src.ambit.production_distributed_launch_transport_tls import (
    ProductionDistributedLaunchTransportTLSError,
    receive_production_distributed_launch_transport_frame,
    send_production_distributed_launch_transport_frame,
    send_production_distributed_readiness_transport_session,
)
from src.ambit.production_distributed_readiness_coordinator import (
    ProductionDistributedReadinessCoordinator,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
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


NOW = datetime(2026, 10, 28, 1, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"
BOOT = "33333333-3333-4333-8333-333333333333"
NODE_CERTIFICATE = b"readiness-node-certificate"
COORDINATOR_CERTIFICATE = b"readiness-coordinator-certificate"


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


def _records():
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    plan = ProductionDistributedCapturePlan(
        run_id="readiness-service-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14252,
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
    plan_sha256 = production_distributed_capture_sha256(plan)
    node_certificate_sha256 = hashlib.sha256(NODE_CERTIFICATE).hexdigest()
    session = ProductionDistributedReadinessTransportSession(
        run_id=plan.run_id,
        job_id=plan.job_id,
        step_id="14252.0",
        node_name=NODE,
        boot_id=BOOT,
        session_nonce="e" * 64,
        plan_sha256=plan_sha256,
        peer_certificate_sha256=node_certificate_sha256,
        transport_implementation_sha256="f" * 64,
        established_at_utc=NOW,
    )
    ready = ProductionNodeCaptureReady(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name=NODE,
        boot_id=BOOT,
        job_cgroup_path="/sys/fs/cgroup/slurm/job_14252",
        job_cgroup_id=14252,
        activation_implementation_sha256="1" * 64,
        channel_precondition_sha256=tuple(
            (channel, str(index + 2) * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=NOW,
    )
    coordinator = ProductionDistributedReadinessCoordinator(
        plan=plan,
        plan_sha256=plan_sha256,
        step_id=session.step_id,
        expected_peer_certificate_sha256=((NODE, node_certificate_sha256),),
        expected_transport_implementation_sha256="f" * 64,
        deadline_monotonic=100,
    )
    return coordinator, session, ready


def _node_request(session, outcome) -> bytes:
    connection = BufferedAuthenticatedConnection(
        certificate=COORDINATOR_CERTIFICATE
    )
    send_production_distributed_readiness_transport_session(connection, session)
    payload = encode_production_distributed_capture_record(outcome)
    if isinstance(outcome, ProductionNodeCaptureReady):
        message_type = ProductionLaunchTransportMessageType.NODE_READINESS
    else:
        message_type = ProductionLaunchTransportMessageType.NODE_FAILURE
    envelope = make_production_distributed_readiness_transport_envelope(
        session=session,
        direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
        message_type=message_type,
        sequence=1,
        payload=payload,
        sent_at_utc=NOW,
    )
    send_production_distributed_launch_transport_frame(
        connection, envelope, payload
    )
    return bytes(connection.sent)


def test_coordinator_and_node_complete_pre_authorization_exchange() -> None:
    coordinator, session, ready = _records()
    request = _node_request(session, ready)
    server = BufferedAuthenticatedConnection(
        incoming=request, certificate=NODE_CERTIFICATE
    )
    result = run_production_distributed_readiness_coordinator_exchange(
        coordinator=coordinator,
        connections=(server,),
        assessed_at_utc=NOW,
        response_deadline_monotonic=110,
        clock=lambda: 10,
    )
    assert result.coordination.assessment.authorized is True
    assert result.delivered_nodes == (NODE,)

    client = BufferedAuthenticatedConnection(
        incoming=bytes(server.sent), certificate=COORDINATOR_CERTIFICATE
    )
    authorization = run_production_distributed_readiness_node_exchange(
        connection=client,
        session=session,
        expected_coordinator_certificate_sha256=(
            hashlib.sha256(COORDINATOR_CERTIFICATE).hexdigest()
        ),
        outcome=ready,
        sent_at_utc=NOW,
        deadline_monotonic=110,
        clock=lambda: 10,
    )
    assert authorization == result.coordination.authorization
    assert bytes(client.sent) == request


def test_node_rejects_readiness_coordinator_certificate_substitution() -> None:
    _, session, ready = _records()
    with pytest.raises(
        ProductionDistributedLaunchServiceError,
        match="certificate disagrees",
    ):
        run_production_distributed_readiness_node_exchange(
            connection=BufferedAuthenticatedConnection(certificate=b"substituted"),
            session=session,
            expected_coordinator_certificate_sha256=(
                hashlib.sha256(COORDINATOR_CERTIFICATE).hexdigest()
            ),
            outcome=ready,
            sent_at_utc=NOW,
            deadline_monotonic=110,
            clock=lambda: 10,
        )


def test_explicit_node_failure_returns_authenticated_abort() -> None:
    coordinator, session, ready = _records()
    failure = ProductionNodeCaptureFailure(
        run_id=ready.run_id,
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=ready.job_id,
        node_name=ready.node_name,
        boot_id=ready.boot_id,
        reason_code="node-activation-failed",
        evidence_sha256="9" * 64,
        failed_at_utc=NOW,
    )
    request = _node_request(session, failure)
    server = BufferedAuthenticatedConnection(
        incoming=request, certificate=NODE_CERTIFICATE
    )
    result = run_production_distributed_readiness_coordinator_exchange(
        coordinator=coordinator,
        connections=(server,),
        assessed_at_utc=NOW,
        response_deadline_monotonic=110,
        clock=lambda: 10,
    )
    assert result.coordination.assessment.authorized is False
    assert result.delivered_nodes == (NODE,)

    client = BufferedAuthenticatedConnection(
        incoming=bytes(server.sent), certificate=COORDINATOR_CERTIFICATE
    )
    with pytest.raises(
        ProductionDistributedLaunchServiceError,
        match="aborted readiness",
    ):
        run_production_distributed_readiness_node_exchange(
            connection=client,
            session=session,
            expected_coordinator_certificate_sha256=(
                hashlib.sha256(COORDINATOR_CERTIFICATE).hexdigest()
            ),
            outcome=failure,
            sent_at_utc=NOW,
            deadline_monotonic=110,
            clock=lambda: 10,
        )


def test_missing_outcome_receives_authenticated_abort_at_deadline() -> None:
    coordinator, session, _ = _records()
    request = BufferedAuthenticatedConnection(
        certificate=COORDINATOR_CERTIFICATE
    )
    send_production_distributed_readiness_transport_session(request, session)
    server = BufferedAuthenticatedConnection(
        incoming=bytes(request.sent), certificate=NODE_CERTIFICATE
    )
    now = [10.0]
    exchange = ProductionDistributedReadinessCoordinatorExchange(
        coordinator=coordinator,
        response_deadline_monotonic=110,
        clock=lambda: now[0],
    )
    with pytest.raises(
        ProductionDistributedLaunchTransportTLSError,
        match="closed before",
    ):
        exchange.accept_connection(server)

    now[0] = 100.0
    result = exchange.complete(assessed_at_utc=NOW)

    assert result.coordination.assessment.missing_nodes == (NODE,)
    assert result.delivered_nodes == (NODE,)
    response_envelope, response_payload = (
        receive_production_distributed_launch_transport_frame(
            BufferedAuthenticatedConnection(
                incoming=bytes(server.sent),
                certificate=COORDINATOR_CERTIFICATE,
            )
        )
    )
    decoded = accept_production_distributed_readiness_transport_payload(
        session=session,
        envelope=response_envelope,
        payload=response_payload,
        expected_direction=(
            ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
        ),
        expected_sequence=1,
    )
    assert isinstance(decoded, ProductionDistributedLaunchTransportAbort)
