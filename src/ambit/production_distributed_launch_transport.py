"""Fail-closed identity and sequence checks for authenticated launch frames."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Union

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
    ProductionNetworkStepRegistration,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmNodeTaskAuthorization,
    ProductionSlurmTaskForkObservation,
)
from .storage.json_production_distributed_capture import (
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
)
from .storage.json_production_distributed_launch_transport import (
    encode_production_distributed_launch_transport_record,
)
from .storage.json_production_distributed_network_scope import (
    decode_production_distributed_network_scope_record,
)
from .storage.json_production_distributed_slurm_launch import (
    decode_production_distributed_slurm_launch_record,
)


class ProductionDistributedLaunchTransportError(ValueError):
    """Raised when peer identity, ordering, or payload semantics disagree."""


TransportPayload = Union[
    ProductionNetworkStepRegistration,
    ProductionSlurmTaskForkObservation,
    ProductionSlurmNodeTaskAuthorization,
    ProductionDistributedLaunchTransportAbort,
]


def production_distributed_launch_transport_session_sha256(
    session: ProductionDistributedLaunchTransportSession,
) -> str:
    return hashlib.sha256(
        encode_production_distributed_launch_transport_record(session)
    ).hexdigest()


def verify_production_distributed_launch_transport_session(
    *,
    session: ProductionDistributedLaunchTransportSession,
    plan: ProductionDistributedCapturePlan,
    plan_sha256: str,
    allocation_authorization: ProductionDistributedLaunchAuthorization,
    allocation_authorization_sha256: str,
    actual_peer_certificate_sha256: str,
) -> None:
    """Bind one TLS peer certificate to the frozen plan and authorization."""

    if production_distributed_capture_sha256(plan) != plan_sha256:
        raise ProductionDistributedLaunchTransportError("plan digest disagrees")
    if hashlib.sha256(
        encode_production_distributed_capture_record(allocation_authorization)
    ).hexdigest() != allocation_authorization_sha256:
        raise ProductionDistributedLaunchTransportError(
            "allocation authorization digest disagrees"
        )
    if (
        session.run_id != plan.run_id
        or session.job_id != plan.job_id
        or session.step_id.split(".", 1)[0] != str(plan.job_id)
        or session.node_name not in plan.expected_nodes
        or session.plan_sha256 != plan_sha256
        or session.allocation_authorization_sha256
        != allocation_authorization_sha256
        or session.peer_certificate_sha256 != actual_peer_certificate_sha256
        or allocation_authorization.run_id != plan.run_id
        or allocation_authorization.job_id != plan.job_id
        or allocation_authorization.plan_sha256 != plan_sha256
        or allocation_authorization.expected_nodes != plan.expected_nodes
    ):
        raise ProductionDistributedLaunchTransportError(
            "transport session identity disagrees"
        )


def make_production_distributed_launch_transport_envelope(
    *,
    session: ProductionDistributedLaunchTransportSession,
    direction: ProductionLaunchTransportDirection,
    message_type: ProductionLaunchTransportMessageType,
    sequence: int,
    payload: bytes,
    sent_at_utc: datetime,
) -> ProductionDistributedLaunchTransportEnvelope:
    """Bind one payload to its session, direction, and exact sequence."""

    return ProductionDistributedLaunchTransportEnvelope(
        run_id=session.run_id,
        job_id=session.job_id,
        step_id=session.step_id,
        node_name=session.node_name,
        session_sha256=production_distributed_launch_transport_session_sha256(
            session
        ),
        direction=direction,
        message_type=message_type,
        sequence=sequence,
        payload_sha256=hashlib.sha256(payload).hexdigest(),
        sent_at_utc=sent_at_utc,
    )


def accept_production_distributed_launch_transport_payload(
    *,
    session: ProductionDistributedLaunchTransportSession,
    envelope: ProductionDistributedLaunchTransportEnvelope,
    payload: bytes,
    expected_direction: ProductionLaunchTransportDirection,
    expected_sequence: int,
) -> TransportPayload:
    """Accept one expected, digest-bound payload and reject replay or reordering."""

    if (
        envelope.run_id != session.run_id
        or envelope.job_id != session.job_id
        or envelope.step_id != session.step_id
        or envelope.node_name != session.node_name
        or envelope.session_sha256
        != production_distributed_launch_transport_session_sha256(session)
        or envelope.direction is not expected_direction
        or envelope.sequence != expected_sequence
        or envelope.payload_sha256 != hashlib.sha256(payload).hexdigest()
    ):
        raise ProductionDistributedLaunchTransportError(
            "transport envelope identity, sequence, or digest disagrees"
        )
    try:
        if envelope.message_type is ProductionLaunchTransportMessageType.NETWORK_REGISTRATION:
            result: TransportPayload = decode_production_distributed_network_scope_record(payload)
            if not isinstance(result, ProductionNetworkStepRegistration):
                raise TypeError("registration")
        elif envelope.message_type is ProductionLaunchTransportMessageType.TASK_FORK:
            result = decode_production_distributed_slurm_launch_record(payload)
            if not isinstance(result, ProductionSlurmTaskForkObservation):
                raise TypeError("fork")
        elif envelope.message_type is ProductionLaunchTransportMessageType.TASK_AUTHORIZATION:
            result = decode_production_distributed_slurm_launch_record(payload)
            if not isinstance(result, ProductionSlurmNodeTaskAuthorization):
                raise TypeError("authorization")
        else:
            from .storage.json_production_distributed_launch_transport import (
                decode_production_distributed_launch_transport_record,
            )
            result = decode_production_distributed_launch_transport_record(payload)
            if not isinstance(result, ProductionDistributedLaunchTransportAbort):
                raise TypeError("abort")
    except (TypeError, ValueError) as exc:
        raise ProductionDistributedLaunchTransportError(
            "transport payload type or encoding disagrees"
        ) from exc
    if (
        result.run_id != session.run_id
        or result.job_id != session.job_id
        or result.step_id != session.step_id
        or result.node_name != session.node_name
    ):
        raise ProductionDistributedLaunchTransportError(
            "transport payload identity disagrees"
        )
    return result
