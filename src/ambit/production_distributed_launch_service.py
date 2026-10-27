"""Executable coordinator and node exchanges over authenticated TLS streams."""

from __future__ import annotations

import hashlib
import math
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .production_distributed_launch_coordinator import (
    ProductionDistributedLaunchCoordinator,
    ProductionDistributedLaunchCoordinatorAuthorization,
)
from .production_distributed_readiness_coordinator import (
    ProductionDistributedReadinessCoordinator,
    ProductionDistributedReadinessCoordinatorResult,
)
from .production_distributed_launch_transport import (
    accept_production_distributed_readiness_transport_payload,
    accept_production_distributed_launch_transport_payload,
    make_production_distributed_readiness_transport_envelope,
    make_production_distributed_launch_transport_envelope,
)
from .production_distributed_launch_transport_tls import (
    TransportSocket,
    production_launch_peer_certificate_sha256,
    receive_production_distributed_launch_transport_frame,
    receive_production_distributed_launch_transport_session,
    receive_production_distributed_readiness_transport_session,
    send_production_distributed_launch_transport_frame,
    send_production_distributed_launch_transport_session,
    send_production_distributed_readiness_transport_session,
)
from .production_distributed_slurm_launch import (
    require_production_slurm_task_init_authorization,
)
from .schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportAbort,
    ProductionDistributedLaunchTransportSession,
    ProductionDistributedReadinessTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedLaunchAuthorization,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
)
from .storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
)
from .schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
    ProductionSlurmTaskForkObservation,
)
from .storage.json_production_distributed_network_scope import (
    encode_production_distributed_network_scope_record,
)
from .storage.json_production_distributed_slurm_launch import (
    encode_production_distributed_slurm_launch_record,
    write_production_distributed_slurm_launch_record,
)


class ProductionDistributedLaunchServiceError(RuntimeError):
    """Raised when a live coordinator or node exchange fails closed."""

    def __init__(
        self, message: str, *, delivered_nodes: tuple[str, ...] = ()
    ) -> None:
        super().__init__(message)
        self.delivered_nodes = delivered_nodes


@dataclass(frozen=True)
class ProductionDistributedLaunchCoordinatorServiceResult:
    """Authorized products and nodes that received their response frame."""

    authorization: ProductionDistributedLaunchCoordinatorAuthorization
    delivered_nodes: tuple[str, ...]


@dataclass(frozen=True)
class ProductionDistributedReadinessCoordinatorServiceResult:
    """Allocation readiness decision and nodes that received it."""

    coordination: ProductionDistributedReadinessCoordinatorResult
    delivered_nodes: tuple[str, ...]


class ProductionDistributedReadinessCoordinatorExchange:
    """Incremental readiness exchange retaining authenticated node streams."""

    def __init__(
        self,
        *,
        coordinator: ProductionDistributedReadinessCoordinator,
        response_deadline_monotonic: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (
            not isinstance(
                coordinator, ProductionDistributedReadinessCoordinator
            )
            or not isinstance(response_deadline_monotonic, (int, float))
            or isinstance(response_deadline_monotonic, bool)
            or not math.isfinite(float(response_deadline_monotonic))
            or response_deadline_monotonic <= coordinator.deadline_monotonic
            or not callable(clock)
        ):
            raise ProductionDistributedLaunchServiceError(
                "readiness exchange inputs are invalid"
            )
        self.coordinator = coordinator
        self.response_deadline_monotonic = float(
            response_deadline_monotonic
        )
        self.clock = clock
        self.connections: dict[str, TransportSocket] = {}
        self.delivered: list[str] = []

    @property
    def connected_nodes(self) -> tuple[str, ...]:
        return tuple(sorted(self.connections))

    def accept_connection(self, connection: TransportSocket) -> str:
        """Consume one authenticated readiness session and its one outcome."""

        _enforce_deadline(
            connection, self.coordinator.deadline_monotonic, self.clock
        )
        session = receive_production_distributed_readiness_transport_session(
            connection
        )
        if session.node_name in self.connections:
            raise ProductionDistributedLaunchServiceError(
                "readiness connection node is duplicated"
            )
        certificate_sha256 = production_launch_peer_certificate_sha256(
            connection
        )
        self.coordinator.register_session(
            session=session,
            actual_peer_certificate_sha256=certificate_sha256,
            now_monotonic=self.clock(),
        )
        self.connections[session.node_name] = connection
        _enforce_deadline(
            connection, self.coordinator.deadline_monotonic, self.clock
        )
        envelope, payload = receive_production_distributed_launch_transport_frame(
            connection
        )
        self.coordinator.accept_node_outcome(
            node_name=session.node_name,
            envelope=envelope,
            payload=payload,
            now_monotonic=self.clock(),
        )
        return session.node_name

    def complete(
        self, *, assessed_at_utc: datetime
    ) -> ProductionDistributedReadinessCoordinatorServiceResult:
        """Assess the frozen allocation and deliver its decision where possible."""

        coordination = self.coordinator.complete(
            assessed_at_utc=assessed_at_utc,
            now_monotonic=self.clock(),
        )
        for frame in coordination.outbound_frames:
            connection = self.connections[frame.node_name]
            _enforce_deadline(
                connection, self.response_deadline_monotonic, self.clock
            )
            send_production_distributed_launch_transport_frame(
                connection, frame.envelope, frame.payload
            )
            self.delivered.append(frame.node_name)
        return ProductionDistributedReadinessCoordinatorServiceResult(
            coordination=coordination,
            delivered_nodes=tuple(self.delivered),
        )


def _enforce_deadline(
    connection: TransportSocket,
    deadline_monotonic: float,
    clock: Callable[[], float],
) -> None:
    if (
        not isinstance(deadline_monotonic, (int, float))
        or isinstance(deadline_monotonic, bool)
        or not math.isfinite(float(deadline_monotonic))
    ):
        raise ProductionDistributedLaunchServiceError(
            "transport deadline is invalid"
        )
    remaining = float(deadline_monotonic) - clock()
    if remaining <= 0:
        raise ProductionDistributedLaunchServiceError(
            "transport deadline expired"
        )
    try:
        connection.settimeout(remaining)
    except (AttributeError, OSError) as exc:
        raise ProductionDistributedLaunchServiceError(
            "transport cannot enforce its deadline"
        ) from exc


def run_production_distributed_launch_coordinator_exchange(
    *,
    coordinator: ProductionDistributedLaunchCoordinator,
    connections: tuple[TransportSocket, ...],
    authorized_at_utc: datetime,
    clock: Callable[[], float] = time.monotonic,
) -> ProductionDistributedLaunchCoordinatorServiceResult:
    """Collect every node submission and return one authorization per stream."""

    if (
        not isinstance(coordinator, ProductionDistributedLaunchCoordinator)
        or not isinstance(connections, tuple)
        or not connections
        or len(connections) > len(coordinator.plan.expected_nodes)
        or not callable(clock)
    ):
        raise ProductionDistributedLaunchServiceError(
            "coordinator exchange inputs are invalid"
        )
    by_node: dict[str, TransportSocket] = {}
    delivered: list[str] = []
    try:
        for connection in connections:
            _enforce_deadline(connection, coordinator.deadline_monotonic, clock)
            session = receive_production_distributed_launch_transport_session(
                connection
            )
            certificate_sha256 = production_launch_peer_certificate_sha256(
                connection
            )
            coordinator.register_session(
                session=session,
                actual_peer_certificate_sha256=certificate_sha256,
                now_monotonic=clock(),
            )
            if session.node_name in by_node:
                raise ProductionDistributedLaunchServiceError(
                    "connection node is duplicated"
                )
            by_node[session.node_name] = connection
        for node_name in coordinator.plan.expected_nodes:
            connection = by_node[node_name]
            for _ in range(2):
                _enforce_deadline(
                    connection, coordinator.deadline_monotonic, clock
                )
                envelope, payload = (
                    receive_production_distributed_launch_transport_frame(
                        connection
                    )
                )
                coordinator.accept_node_payload(
                    node_name=node_name,
                    envelope=envelope,
                    payload=payload,
                    now_monotonic=clock(),
                )
        authorization = coordinator.authorize(
            authorized_at_utc=authorized_at_utc,
            now_monotonic=clock(),
        )
        for frame in authorization.outbound_frames:
            _enforce_deadline(
                by_node[frame.node_name], coordinator.deadline_monotonic, clock
            )
            send_production_distributed_launch_transport_frame(
                by_node[frame.node_name], frame.envelope, frame.payload
            )
            delivered.append(frame.node_name)
    except Exception as exc:
        if not coordinator.authorized and not coordinator.aborted:
            detail = hashlib.sha256(
                f"{type(exc).__name__}:{exc}".encode("utf-8")
            ).hexdigest()
            try:
                aborts = coordinator.abort(
                    reason_code="coordination-failed",
                    detail_sha256=detail,
                    observed_at_utc=authorized_at_utc,
                )
                for frame in aborts:
                    try:
                        send_production_distributed_launch_transport_frame(
                            by_node[frame.node_name], frame.envelope, frame.payload
                        )
                    except Exception:
                        pass
            except Exception:
                pass
        raise ProductionDistributedLaunchServiceError(
            "distributed launch coordinator exchange failed",
            delivered_nodes=tuple(delivered),
        ) from exc
    return ProductionDistributedLaunchCoordinatorServiceResult(
        authorization=authorization,
        delivered_nodes=tuple(delivered),
    )


def run_production_distributed_readiness_coordinator_exchange(
    *,
    coordinator: ProductionDistributedReadinessCoordinator,
    connections: tuple[TransportSocket, ...],
    assessed_at_utc: datetime,
    response_deadline_monotonic: float,
    clock: Callable[[], float] = time.monotonic,
) -> ProductionDistributedReadinessCoordinatorServiceResult:
    """Collect one authenticated pre-authorization outcome per connected node."""

    if (
        not isinstance(coordinator, ProductionDistributedReadinessCoordinator)
        or not isinstance(connections, tuple)
        or len(connections) > len(coordinator.plan.expected_nodes)
        or not isinstance(response_deadline_monotonic, (int, float))
        or isinstance(response_deadline_monotonic, bool)
        or not math.isfinite(float(response_deadline_monotonic))
        or response_deadline_monotonic <= coordinator.deadline_monotonic
        or not callable(clock)
    ):
        raise ProductionDistributedLaunchServiceError(
            "readiness coordinator exchange inputs are invalid"
        )
    exchange = ProductionDistributedReadinessCoordinatorExchange(
        coordinator=coordinator,
        response_deadline_monotonic=response_deadline_monotonic,
        clock=clock,
    )
    try:
        for connection in connections:
            exchange.accept_connection(connection)
        return exchange.complete(assessed_at_utc=assessed_at_utc)
    except Exception as exc:
        raise ProductionDistributedLaunchServiceError(
            "distributed readiness coordinator exchange failed",
            delivered_nodes=tuple(exchange.delivered),
        ) from exc


def run_production_distributed_readiness_node_exchange(
    *,
    connection: TransportSocket,
    session: ProductionDistributedReadinessTransportSession,
    expected_coordinator_certificate_sha256: str,
    outcome: ProductionNodeCaptureReady | ProductionNodeCaptureFailure,
    sent_at_utc: datetime,
    deadline_monotonic: float,
    clock: Callable[[], float] = time.monotonic,
) -> ProductionDistributedLaunchAuthorization:
    """Submit local capture readiness and accept only allocation authorization."""

    if (
        production_launch_peer_certificate_sha256(connection)
        != expected_coordinator_certificate_sha256
    ):
        raise ProductionDistributedLaunchServiceError(
            "coordinator certificate disagrees"
        )
    if isinstance(outcome, ProductionNodeCaptureReady):
        message_type = ProductionLaunchTransportMessageType.NODE_READINESS
    elif isinstance(outcome, ProductionNodeCaptureFailure):
        message_type = ProductionLaunchTransportMessageType.NODE_FAILURE
    else:
        raise ProductionDistributedLaunchServiceError(
            "node readiness outcome is invalid"
        )
    try:
        _enforce_deadline(connection, deadline_monotonic, clock)
        send_production_distributed_readiness_transport_session(
            connection, session
        )
        payload = encode_production_distributed_capture_record(outcome)
        envelope = make_production_distributed_readiness_transport_envelope(
            session=session,
            direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
            message_type=message_type,
            sequence=1,
            payload=payload,
            sent_at_utc=sent_at_utc,
        )
        _enforce_deadline(connection, deadline_monotonic, clock)
        send_production_distributed_launch_transport_frame(
            connection, envelope, payload
        )
        _enforce_deadline(connection, deadline_monotonic, clock)
        response_envelope, response_payload = (
            receive_production_distributed_launch_transport_frame(connection)
        )
        response = accept_production_distributed_readiness_transport_payload(
            session=session,
            envelope=response_envelope,
            payload=response_payload,
            expected_direction=(
                ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
            ),
            expected_sequence=1,
        )
        if isinstance(response, ProductionDistributedLaunchTransportAbort):
            raise ProductionDistributedLaunchServiceError(
                f"coordinator aborted readiness: {response.reason_code}"
            )
        if not isinstance(response, ProductionDistributedLaunchAuthorization):
            raise ProductionDistributedLaunchServiceError(
                "coordinator response is not an allocation authorization"
            )
    except ProductionDistributedLaunchServiceError:
        raise
    except Exception as exc:
        raise ProductionDistributedLaunchServiceError(
            "distributed readiness node exchange failed"
        ) from exc
    return response


def run_production_distributed_launch_node_exchange(
    *,
    connection: TransportSocket,
    session: ProductionDistributedLaunchTransportSession,
    expected_coordinator_certificate_sha256: str,
    registration: ProductionNetworkStepRegistration,
    task_fork: ProductionSlurmTaskForkObservation,
    authorization_destination: Path,
    sent_at_utc: datetime,
    deadline_monotonic: float,
    clock: Callable[[], float] = time.monotonic,
) -> ProductionSlurmNodeTaskAuthorization:
    """Submit local evidence and publish only a matching coordinator response."""

    if (
        production_launch_peer_certificate_sha256(connection)
        != expected_coordinator_certificate_sha256
    ):
        raise ProductionDistributedLaunchServiceError(
            "coordinator certificate disagrees"
        )
    try:
        _enforce_deadline(connection, deadline_monotonic, clock)
        send_production_distributed_launch_transport_session(connection, session)
        registration_payload = encode_production_distributed_network_scope_record(
            registration
        )
        registration_envelope = (
            make_production_distributed_launch_transport_envelope(
                session=session,
                direction=(
                    ProductionLaunchTransportDirection.NODE_TO_COORDINATOR
                ),
                message_type=(
                    ProductionLaunchTransportMessageType.NETWORK_REGISTRATION
                ),
                sequence=1,
                payload=registration_payload,
                sent_at_utc=sent_at_utc,
            )
        )
        _enforce_deadline(connection, deadline_monotonic, clock)
        send_production_distributed_launch_transport_frame(
            connection, registration_envelope, registration_payload
        )
        fork_payload = encode_production_distributed_slurm_launch_record(task_fork)
        fork_envelope = make_production_distributed_launch_transport_envelope(
            session=session,
            direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
            message_type=ProductionLaunchTransportMessageType.TASK_FORK,
            sequence=2,
            payload=fork_payload,
            sent_at_utc=sent_at_utc,
        )
        _enforce_deadline(connection, deadline_monotonic, clock)
        send_production_distributed_launch_transport_frame(
            connection, fork_envelope, fork_payload
        )
        _enforce_deadline(connection, deadline_monotonic, clock)
        response_envelope, response_payload = (
            receive_production_distributed_launch_transport_frame(connection)
        )
        response = accept_production_distributed_launch_transport_payload(
            session=session,
            envelope=response_envelope,
            payload=response_payload,
            expected_direction=(
                ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
            ),
            expected_sequence=1,
        )
        if isinstance(response, ProductionDistributedLaunchTransportAbort):
            raise ProductionDistributedLaunchServiceError(
                f"coordinator aborted launch: {response.reason_code}"
            )
        if not isinstance(response, ProductionSlurmNodeTaskAuthorization):
            raise ProductionDistributedLaunchServiceError(
                "coordinator response is not a task authorization"
            )
        require_production_slurm_task_init_authorization(
            authorization=response,
            task_fork=task_fork,
        )
        write_production_distributed_slurm_launch_record(
            authorization_destination, response
        )
    except ProductionDistributedLaunchServiceError:
        raise
    except Exception as exc:
        raise ProductionDistributedLaunchServiceError(
            "distributed launch node exchange failed"
        ) from exc
    return response
