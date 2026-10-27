"""Canonical identities for authenticated distributed launch transport."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01 = (
    "ambit.production-distributed-launch-transport/v0.1"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_STEP_ID = re.compile(r"^[1-9][0-9]{0,19}[.][0-9]{1,10}$")
_REASON = re.compile(r"^[a-z0-9][a-z0-9-]{0,127}$")


class ProductionDistributedLaunchTransportValidationError(ValueError):
    """Raised when authenticated transport identity is incomplete."""


class ProductionLaunchTransportDirection(str, enum.Enum):
    NODE_TO_COORDINATOR = "node-to-coordinator"
    COORDINATOR_TO_NODE = "coordinator-to-node"


class ProductionLaunchTransportMessageType(str, enum.Enum):
    NODE_READINESS = "node-readiness"
    NODE_FAILURE = "node-failure"
    ALLOCATION_AUTHORIZATION = "allocation-authorization"
    NETWORK_REGISTRATION = "network-registration"
    TASK_FORK = "task-fork"
    TASK_AUTHORIZATION = "task-authorization"
    ABORT = "abort"


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionDistributedLaunchTransportValidationError(
            f"{field} must be SHA-256"
        )


def _identity(
    run_id: object, job_id: object, step_id: object, node_name: object
) -> None:
    if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
        raise ProductionDistributedLaunchTransportValidationError(
            "run_id is invalid"
        )
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
        raise ProductionDistributedLaunchTransportValidationError(
            "job_id is invalid"
        )
    if not isinstance(step_id, str) or _STEP_ID.fullmatch(step_id) is None:
        raise ProductionDistributedLaunchTransportValidationError(
            "step_id is invalid"
        )
    if int(step_id.split(".", 1)[0]) != job_id:
        raise ProductionDistributedLaunchTransportValidationError(
            "step_id disagrees with job_id"
        )
    if not isinstance(node_name, str) or _NAME.fullmatch(node_name) is None:
        raise ProductionDistributedLaunchTransportValidationError(
            "node_name is invalid"
        )


def _utc(value: object, field: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise ProductionDistributedLaunchTransportValidationError(
            f"{field} must use UTC"
        )


@dataclass(frozen=True)
class ProductionDistributedLaunchTransportSession:
    """One TLS peer identity bound to an exact frozen Slurm step."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    boot_id: str
    session_nonce: str
    plan_sha256: str
    allocation_authorization_sha256: str
    peer_certificate_sha256: str
    transport_implementation_sha256: str
    established_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01:
            raise ProductionDistributedLaunchTransportValidationError(
                "unsupported launch transport schema"
            )
        _identity(self.run_id, self.job_id, self.step_id, self.node_name)
        try:
            parsed = uuid.UUID(self.boot_id)
        except (AttributeError, TypeError, ValueError) as exc:
            raise ProductionDistributedLaunchTransportValidationError(
                "boot_id is invalid"
            ) from exc
        if str(parsed) != self.boot_id:
            raise ProductionDistributedLaunchTransportValidationError(
                "boot_id is invalid"
            )
        for field in (
            "session_nonce", "plan_sha256", "allocation_authorization_sha256",
            "peer_certificate_sha256", "transport_implementation_sha256",
        ):
            _digest(getattr(self, field), field)
        _utc(self.established_at_utc, "established_at_utc")


@dataclass(frozen=True)
class ProductionDistributedReadinessTransportSession:
    """One pre-authorization TLS peer bound to a frozen Slurm step."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    boot_id: str
    session_nonce: str
    plan_sha256: str
    peer_certificate_sha256: str
    transport_implementation_sha256: str
    established_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01:
            raise ProductionDistributedLaunchTransportValidationError(
                "unsupported readiness transport schema"
            )
        _identity(self.run_id, self.job_id, self.step_id, self.node_name)
        try:
            parsed = uuid.UUID(self.boot_id)
        except (AttributeError, TypeError, ValueError) as exc:
            raise ProductionDistributedLaunchTransportValidationError(
                "boot_id is invalid"
            ) from exc
        if str(parsed) != self.boot_id:
            raise ProductionDistributedLaunchTransportValidationError(
                "boot_id is invalid"
            )
        for field in (
            "session_nonce",
            "plan_sha256",
            "peer_certificate_sha256",
            "transport_implementation_sha256",
        ):
            _digest(getattr(self, field), field)
        _utc(self.established_at_utc, "established_at_utc")


@dataclass(frozen=True)
class ProductionDistributedLaunchTransportEnvelope:
    """Sequence- and digest-bound metadata for one TLS frame payload."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    session_sha256: str
    direction: ProductionLaunchTransportDirection
    message_type: ProductionLaunchTransportMessageType
    sequence: int
    payload_sha256: str
    sent_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01:
            raise ProductionDistributedLaunchTransportValidationError(
                "unsupported launch transport schema"
            )
        _identity(self.run_id, self.job_id, self.step_id, self.node_name)
        _digest(self.session_sha256, "session_sha256")
        if not isinstance(self.direction, ProductionLaunchTransportDirection):
            raise ProductionDistributedLaunchTransportValidationError(
                "transport direction is invalid"
            )
        if not isinstance(self.message_type, ProductionLaunchTransportMessageType):
            raise ProductionDistributedLaunchTransportValidationError(
                "transport message type is invalid"
            )
        if (
            isinstance(self.sequence, bool)
            or not isinstance(self.sequence, int)
            or self.sequence < 1
        ):
            raise ProductionDistributedLaunchTransportValidationError(
                "transport sequence is invalid"
            )
        _digest(self.payload_sha256, "payload_sha256")
        _utc(self.sent_at_utc, "sent_at_utc")


@dataclass(frozen=True)
class ProductionDistributedLaunchTransportAbort:
    """Explicit fail-closed termination propagated over the trusted channel."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    reason_code: str
    detail_sha256: str
    observed_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01:
            raise ProductionDistributedLaunchTransportValidationError(
                "unsupported launch transport schema"
            )
        _identity(self.run_id, self.job_id, self.step_id, self.node_name)
        if (
            not isinstance(self.reason_code, str)
            or _REASON.fullmatch(self.reason_code) is None
        ):
            raise ProductionDistributedLaunchTransportValidationError(
                "reason_code is invalid"
            )
        _digest(self.detail_sha256, "detail_sha256")
        _utc(self.observed_at_utc, "observed_at_utc")
