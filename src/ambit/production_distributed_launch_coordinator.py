"""Allocation-wide state machine for authenticated pre-exec task launch."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime

from .production_distributed_launch_transport import (
    accept_production_distributed_launch_transport_payload,
    make_production_distributed_launch_transport_envelope,
    verify_production_distributed_launch_transport_session,
)
from .production_distributed_network_scope import (
    admit_production_distributed_network_scope,
)
from .production_distributed_slurm_launch import (
    authorize_production_distributed_slurm_tasks,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionDistributedLaunchAuthorization,
)
from .schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportAbort,
    ProductionDistributedLaunchTransportEnvelope,
    ProductionDistributedLaunchTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)
from .schemas.production_distributed_network_scope import (
    ProductionDistributedNetworkScopeAdmission,
    ProductionNetworkStepRegistration,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
    ProductionSlurmTaskForkObservation,
)
from .storage.json_production_distributed_launch_transport import (
    encode_production_distributed_launch_transport_record,
)
from .storage.json_production_distributed_network_scope import (
    encode_production_distributed_network_scope_record,
)
from .storage.json_production_distributed_slurm_launch import (
    encode_production_distributed_slurm_launch_record,
)


class ProductionDistributedLaunchCoordinatorError(RuntimeError):
    """Raised when allocation-wide launch coordination cannot remain sound."""


@dataclass(frozen=True)
class ProductionDistributedLaunchOutboundFrame:
    """One response bound to a particular authenticated node session."""

    node_name: str
    envelope: ProductionDistributedLaunchTransportEnvelope
    payload: bytes


@dataclass(frozen=True)
class ProductionDistributedLaunchCoordinatorAuthorization:
    """Complete network admission and per-node task authorizations."""

    network_admission: ProductionDistributedNetworkScopeAdmission
    task_authorizations: tuple[ProductionSlurmNodeTaskAuthorization, ...]
    outbound_frames: tuple[ProductionDistributedLaunchOutboundFrame, ...]


class ProductionDistributedLaunchCoordinator:
    """Collect exactly one authenticated registration and fork from every node."""

    def __init__(
        self,
        *,
        plan: ProductionDistributedCapturePlan,
        plan_sha256: str,
        allocation_authorization: ProductionDistributedLaunchAuthorization,
        allocation_authorization_sha256: str,
        step_id: str,
        expected_peer_certificate_sha256: tuple[tuple[str, str], ...],
        expected_transport_implementation_sha256: str,
        deadline_monotonic: float,
    ) -> None:
        if (
            not isinstance(plan, ProductionDistributedCapturePlan)
            or not isinstance(allocation_authorization, ProductionDistributedLaunchAuthorization)
            or not isinstance(step_id, str)
            or step_id.split(".", 1)[0] != str(plan.job_id)
            or not isinstance(deadline_monotonic, (int, float))
            or isinstance(deadline_monotonic, bool)
            or deadline_monotonic <= 0
            or not math.isfinite(float(deadline_monotonic))
        ):
            raise ProductionDistributedLaunchCoordinatorError(
                "coordinator configuration is invalid"
            )
        if (
            not isinstance(expected_transport_implementation_sha256, str)
            or len(expected_transport_implementation_sha256) != 64
            or any(
                character not in "0123456789abcdef"
                for character in expected_transport_implementation_sha256
            )
        ):
            raise ProductionDistributedLaunchCoordinatorError(
                "transport implementation digest is invalid"
            )
        if (
            not isinstance(expected_peer_certificate_sha256, tuple)
            or tuple(node for node, _ in expected_peer_certificate_sha256)
            != plan.expected_nodes
            or any(
                not isinstance(digest, str)
                or len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
                for _, digest in expected_peer_certificate_sha256
            )
        ):
            raise ProductionDistributedLaunchCoordinatorError(
                "peer certificate map must exactly cover the allocation"
            )
        self.plan = plan
        self.plan_sha256 = plan_sha256
        self.allocation_authorization = allocation_authorization
        self.allocation_authorization_sha256 = allocation_authorization_sha256
        self.step_id = step_id
        self.expected_certificates = dict(expected_peer_certificate_sha256)
        self.expected_transport_implementation_sha256 = (
            expected_transport_implementation_sha256
        )
        self.deadline_monotonic = float(deadline_monotonic)
        self.sessions: dict[str, ProductionDistributedLaunchTransportSession] = {}
        self.next_node_sequence: dict[str, int] = {}
        self.registrations: dict[str, ProductionNetworkStepRegistration] = {}
        self.forks: dict[str, ProductionSlurmTaskForkObservation] = {}
        self.aborted = False
        self.authorized = False

    def _active(self, now_monotonic: float) -> None:
        if (
            not isinstance(now_monotonic, (int, float))
            or isinstance(now_monotonic, bool)
            or not math.isfinite(float(now_monotonic))
        ):
            raise ProductionDistributedLaunchCoordinatorError(
                "coordinator clock is invalid"
            )
        if self.aborted:
            raise ProductionDistributedLaunchCoordinatorError(
                "coordinator is aborted"
            )
        if self.authorized:
            raise ProductionDistributedLaunchCoordinatorError(
                "coordinator has already authorized launch"
            )
        if now_monotonic > self.deadline_monotonic:
            raise ProductionDistributedLaunchCoordinatorError(
                "coordinator deadline expired"
            )

    def register_session(
        self,
        *,
        session: ProductionDistributedLaunchTransportSession,
        actual_peer_certificate_sha256: str,
        now_monotonic: float,
    ) -> None:
        self._active(now_monotonic)
        if session.step_id != self.step_id:
            raise ProductionDistributedLaunchCoordinatorError(
                "node session step disagrees"
            )
        if (
            session.transport_implementation_sha256
            != self.expected_transport_implementation_sha256
        ):
            raise ProductionDistributedLaunchCoordinatorError(
                "node transport implementation disagrees"
            )
        expected = self.expected_certificates.get(session.node_name)
        if expected is None or expected != actual_peer_certificate_sha256:
            raise ProductionDistributedLaunchCoordinatorError(
                "node certificate is not frozen for this allocation"
            )
        if session.node_name in self.sessions:
            raise ProductionDistributedLaunchCoordinatorError(
                "node session is duplicated"
            )
        try:
            verify_production_distributed_launch_transport_session(
                session=session,
                plan=self.plan,
                plan_sha256=self.plan_sha256,
                allocation_authorization=self.allocation_authorization,
                allocation_authorization_sha256=(
                    self.allocation_authorization_sha256
                ),
                actual_peer_certificate_sha256=actual_peer_certificate_sha256,
            )
        except ValueError as exc:
            raise ProductionDistributedLaunchCoordinatorError(
                "node session is invalid"
            ) from exc
        self.sessions[session.node_name] = session
        self.next_node_sequence[session.node_name] = 1

    def accept_node_payload(
        self,
        *,
        node_name: str,
        envelope: ProductionDistributedLaunchTransportEnvelope,
        payload: bytes,
        now_monotonic: float,
    ) -> None:
        self._active(now_monotonic)
        session = self.sessions.get(node_name)
        if session is None:
            raise ProductionDistributedLaunchCoordinatorError(
                "node session is absent"
            )
        sequence = self.next_node_sequence[node_name]
        try:
            record = accept_production_distributed_launch_transport_payload(
                session=session,
                envelope=envelope,
                payload=payload,
                expected_direction=(
                    ProductionLaunchTransportDirection.NODE_TO_COORDINATOR
                ),
                expected_sequence=sequence,
            )
        except ValueError as exc:
            raise ProductionDistributedLaunchCoordinatorError(
                "node transport payload is invalid"
            ) from exc
        if isinstance(record, ProductionNetworkStepRegistration):
            if sequence != 1 or node_name in self.registrations:
                raise ProductionDistributedLaunchCoordinatorError(
                    "node network registration is duplicated or reordered"
                )
            self.registrations[node_name] = record
        elif isinstance(record, ProductionSlurmTaskForkObservation):
            if (
                sequence != 2
                or node_name not in self.registrations
                or node_name in self.forks
            ):
                raise ProductionDistributedLaunchCoordinatorError(
                    "node task fork is duplicated or reordered"
                )
            self.forks[node_name] = record
        elif isinstance(record, ProductionDistributedLaunchTransportAbort):
            self.aborted = True
            raise ProductionDistributedLaunchCoordinatorError(
                f"node aborted launch: {record.reason_code}"
            )
        else:
            raise ProductionDistributedLaunchCoordinatorError(
                "node sent a coordinator-only payload"
            )
        self.next_node_sequence[node_name] = sequence + 1

    def authorize(
        self,
        *,
        authorized_at_utc: datetime,
        now_monotonic: float,
    ) -> ProductionDistributedLaunchCoordinatorAuthorization:
        self._active(now_monotonic)
        if (
            tuple(sorted(self.sessions)) != self.plan.expected_nodes
            or tuple(sorted(self.registrations)) != self.plan.expected_nodes
            or tuple(sorted(self.forks)) != self.plan.expected_nodes
        ):
            raise ProductionDistributedLaunchCoordinatorError(
                "authenticated fork evidence does not cover the allocation"
            )
        registrations = tuple(
            self.registrations[node] for node in self.plan.expected_nodes
        )
        forks = tuple(self.forks[node] for node in self.plan.expected_nodes)
        try:
            network_admission = admit_production_distributed_network_scope(
                plan=self.plan,
                plan_sha256=self.plan_sha256,
                step_id=self.step_id,
                registrations=registrations,
                admitted_at_utc=authorized_at_utc,
            )
            network_sha256 = hashlib.sha256(
                encode_production_distributed_network_scope_record(
                    network_admission
                )
            ).hexdigest()
            authorizations = authorize_production_distributed_slurm_tasks(
                plan=self.plan,
                plan_sha256=self.plan_sha256,
                allocation_authorization=self.allocation_authorization,
                allocation_authorization_sha256=(
                    self.allocation_authorization_sha256
                ),
                network_admission=network_admission,
                network_admission_sha256=network_sha256,
                registrations=registrations,
                task_forks=forks,
                authorized_at_utc=authorized_at_utc,
            )
        except ValueError as exc:
            raise ProductionDistributedLaunchCoordinatorError(
                "complete fork evidence failed semantic admission"
            ) from exc
        frames = []
        for authorization in authorizations:
            payload = encode_production_distributed_slurm_launch_record(
                authorization
            )
            envelope = make_production_distributed_launch_transport_envelope(
                session=self.sessions[authorization.node_name],
                direction=(
                    ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
                ),
                message_type=(
                    ProductionLaunchTransportMessageType.TASK_AUTHORIZATION
                ),
                sequence=1,
                payload=payload,
                sent_at_utc=authorized_at_utc,
            )
            frames.append(
                ProductionDistributedLaunchOutboundFrame(
                    node_name=authorization.node_name,
                    envelope=envelope,
                    payload=payload,
                )
            )
        self.authorized = True
        return ProductionDistributedLaunchCoordinatorAuthorization(
            network_admission=network_admission,
            task_authorizations=authorizations,
            outbound_frames=tuple(frames),
        )

    def abort(
        self,
        *,
        reason_code: str,
        detail_sha256: str,
        observed_at_utc: datetime,
    ) -> tuple[ProductionDistributedLaunchOutboundFrame, ...]:
        if self.authorized:
            raise ProductionDistributedLaunchCoordinatorError(
                "authorized launch cannot be replaced by abort"
            )
        if self.aborted:
            raise ProductionDistributedLaunchCoordinatorError(
                "coordinator is already aborted"
            )
        frames = []
        for node_name in sorted(self.sessions):
            abort = ProductionDistributedLaunchTransportAbort(
                run_id=self.plan.run_id,
                job_id=self.plan.job_id,
                step_id=self.step_id,
                node_name=node_name,
                reason_code=reason_code,
                detail_sha256=detail_sha256,
                observed_at_utc=observed_at_utc,
            )
            payload = encode_production_distributed_launch_transport_record(abort)
            envelope = make_production_distributed_launch_transport_envelope(
                session=self.sessions[node_name],
                direction=(
                    ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
                ),
                message_type=ProductionLaunchTransportMessageType.ABORT,
                sequence=1,
                payload=payload,
                sent_at_utc=observed_at_utc,
            )
            frames.append(
                ProductionDistributedLaunchOutboundFrame(
                    node_name=node_name, envelope=envelope, payload=payload
                )
            )
        self.aborted = True
        return tuple(frames)
