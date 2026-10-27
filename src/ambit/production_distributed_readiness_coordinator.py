"""Allocation-wide state machine for pre-authorization node readiness."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime

from .production_distributed_capture import (
    assess_production_distributed_readiness,
    authorize_production_distributed_launch,
)
from .production_distributed_launch_transport import (
    accept_production_distributed_readiness_transport_payload,
    make_production_distributed_readiness_transport_envelope,
    verify_production_distributed_readiness_transport_session,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionDistributedLaunchAuthorization,
    ProductionDistributedReadiness,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
)
from .schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportAbort,
    ProductionDistributedLaunchTransportEnvelope,
    ProductionDistributedReadinessTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)
from .storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
)
from .storage.json_production_distributed_launch_transport import (
    encode_production_distributed_launch_transport_record,
)


class ProductionDistributedReadinessCoordinatorError(RuntimeError):
    """Raised when readiness coordination cannot remain fail closed."""


@dataclass(frozen=True)
class ProductionDistributedReadinessOutboundFrame:
    """One readiness decision bound to an authenticated node session."""

    node_name: str
    envelope: ProductionDistributedLaunchTransportEnvelope
    payload: bytes


@dataclass(frozen=True)
class ProductionDistributedReadinessCoordinatorResult:
    """Complete readiness assessment and its node-directed decision frames."""

    assessment: ProductionDistributedReadiness
    authorization: ProductionDistributedLaunchAuthorization | None
    outbound_frames: tuple[ProductionDistributedReadinessOutboundFrame, ...]


class ProductionDistributedReadinessCoordinator:
    """Collect one authenticated readiness outcome from every frozen node."""

    def __init__(
        self,
        *,
        plan: ProductionDistributedCapturePlan,
        plan_sha256: str,
        step_id: str,
        expected_peer_certificate_sha256: tuple[tuple[str, str], ...],
        expected_transport_implementation_sha256: str,
        deadline_monotonic: float,
    ) -> None:
        if (
            not isinstance(plan, ProductionDistributedCapturePlan)
            or production_distributed_capture_sha256(plan) != plan_sha256
            or not isinstance(step_id, str)
            or step_id.split(".", 1)[0] != str(plan.job_id)
            or not isinstance(deadline_monotonic, (int, float))
            or isinstance(deadline_monotonic, bool)
            or deadline_monotonic <= 0
            or not math.isfinite(float(deadline_monotonic))
        ):
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness coordinator configuration is invalid"
            )
        if (
            not isinstance(expected_transport_implementation_sha256, str)
            or len(expected_transport_implementation_sha256) != 64
            or any(
                character not in "0123456789abcdef"
                for character in expected_transport_implementation_sha256
            )
        ):
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness transport implementation digest is invalid"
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
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness certificate map must exactly cover the allocation"
            )
        self.plan = plan
        self.plan_sha256 = plan_sha256
        self.step_id = step_id
        self.expected_certificates = dict(expected_peer_certificate_sha256)
        self.expected_transport_implementation_sha256 = (
            expected_transport_implementation_sha256
        )
        self.deadline_monotonic = float(deadline_monotonic)
        self.sessions: dict[str, ProductionDistributedReadinessTransportSession] = {}
        self.readiness: dict[str, ProductionNodeCaptureReady] = {}
        self.failures: dict[str, ProductionNodeCaptureFailure] = {}
        self.completed = False

    def _now(self, now_monotonic: float) -> float:
        if (
            not isinstance(now_monotonic, (int, float))
            or isinstance(now_monotonic, bool)
            or not math.isfinite(float(now_monotonic))
        ):
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness coordinator clock is invalid"
            )
        if self.completed:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness coordinator is already complete"
            )
        return float(now_monotonic)

    def _mutable(self, now_monotonic: float) -> None:
        if self._now(now_monotonic) > self.deadline_monotonic:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness coordinator deadline expired"
            )

    def register_session(
        self,
        *,
        session: ProductionDistributedReadinessTransportSession,
        actual_peer_certificate_sha256: str,
        now_monotonic: float,
    ) -> None:
        self._mutable(now_monotonic)
        if not isinstance(session, ProductionDistributedReadinessTransportSession):
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness session is invalid"
            )
        expected = self.expected_certificates.get(session.node_name)
        if expected is None or expected != actual_peer_certificate_sha256:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness peer certificate is not frozen for the allocation"
            )
        if session.step_id != self.step_id or session.node_name in self.sessions:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness session is duplicated or names the wrong step"
            )
        try:
            verify_production_distributed_readiness_transport_session(
                session=session,
                plan=self.plan,
                plan_sha256=self.plan_sha256,
                actual_peer_certificate_sha256=actual_peer_certificate_sha256,
                expected_transport_implementation_sha256=(
                    self.expected_transport_implementation_sha256
                ),
            )
        except ValueError as exc:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness session is invalid"
            ) from exc
        self.sessions[session.node_name] = session

    def accept_node_outcome(
        self,
        *,
        node_name: str,
        envelope: ProductionDistributedLaunchTransportEnvelope,
        payload: bytes,
        now_monotonic: float,
    ) -> None:
        self._mutable(now_monotonic)
        session = self.sessions.get(node_name)
        if session is None:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness session is absent"
            )
        if node_name in self.readiness or node_name in self.failures:
            raise ProductionDistributedReadinessCoordinatorError(
                "node readiness outcome is duplicated"
            )
        try:
            outcome = accept_production_distributed_readiness_transport_payload(
                session=session,
                envelope=envelope,
                payload=payload,
                expected_direction=(
                    ProductionLaunchTransportDirection.NODE_TO_COORDINATOR
                ),
                expected_sequence=1,
            )
        except ValueError as exc:
            raise ProductionDistributedReadinessCoordinatorError(
                "node readiness outcome is invalid"
            ) from exc
        if isinstance(outcome, ProductionNodeCaptureReady):
            self.readiness[node_name] = outcome
        elif isinstance(outcome, ProductionNodeCaptureFailure):
            self.failures[node_name] = outcome
        else:
            raise ProductionDistributedReadinessCoordinatorError(
                "node sent a coordinator-only readiness payload"
            )

    def complete(
        self,
        *,
        assessed_at_utc: datetime,
        now_monotonic: float,
    ) -> ProductionDistributedReadinessCoordinatorResult:
        now = self._now(now_monotonic)
        observed_nodes = tuple(sorted(set(self.readiness) | set(self.failures)))
        complete = (
            tuple(sorted(self.sessions)) == self.plan.expected_nodes
            and observed_nodes == self.plan.expected_nodes
        )
        if not complete and now < self.deadline_monotonic:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness outcomes are still pending"
            )
        try:
            assessment = assess_production_distributed_readiness(
                plan=self.plan,
                plan_sha256=self.plan_sha256,
                registrations=tuple(
                    self.readiness[node]
                    for node in self.plan.expected_nodes
                    if node in self.readiness
                ),
                failures=tuple(
                    self.failures[node]
                    for node in self.plan.expected_nodes
                    if node in self.failures
                ),
                assessed_at_utc=assessed_at_utc,
            )
        except ValueError as exc:
            raise ProductionDistributedReadinessCoordinatorError(
                "readiness outcomes failed semantic assessment"
            ) from exc
        frames: list[ProductionDistributedReadinessOutboundFrame] = []
        authorization: ProductionDistributedLaunchAuthorization | None = None
        if assessment.authorized:
            authorization = authorize_production_distributed_launch(
                self.plan, assessment
            )
            payload = encode_production_distributed_capture_record(authorization)
            message_type = (
                ProductionLaunchTransportMessageType.ALLOCATION_AUTHORIZATION
            )
        else:
            payload = b""
            message_type = ProductionLaunchTransportMessageType.ABORT
        for node_name in self.plan.expected_nodes:
            if node_name not in self.sessions:
                continue
            session = self.sessions[node_name]
            node_payload = payload
            if authorization is None:
                abort = ProductionDistributedLaunchTransportAbort(
                    run_id=self.plan.run_id,
                    job_id=self.plan.job_id,
                    step_id=self.step_id,
                    node_name=node_name,
                    reason_code="readiness-not-authorized",
                    detail_sha256=hashlib.sha256(
                        encode_production_distributed_capture_record(assessment)
                    ).hexdigest(),
                    observed_at_utc=assessed_at_utc,
                )
                node_payload = (
                    encode_production_distributed_launch_transport_record(abort)
                )
            envelope = make_production_distributed_readiness_transport_envelope(
                session=session,
                direction=(
                    ProductionLaunchTransportDirection.COORDINATOR_TO_NODE
                ),
                message_type=message_type,
                sequence=1,
                payload=node_payload,
                sent_at_utc=assessed_at_utc,
            )
            frames.append(
                ProductionDistributedReadinessOutboundFrame(
                    node_name=node_name,
                    envelope=envelope,
                    payload=node_payload,
                )
            )
        self.completed = True
        return ProductionDistributedReadinessCoordinatorResult(
            assessment=assessment,
            authorization=authorization,
            outbound_frames=tuple(frames),
        )
