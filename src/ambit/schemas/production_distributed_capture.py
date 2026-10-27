"""Canonical contracts for one Slurm-native distributed AMBIT capture."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath

from .sensor_bundle import SensorChannel


PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01 = (
    "ambit.production-distributed-capture/v0.1"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_REASON = re.compile(r"^[a-z0-9][a-z0-9-]{0,127}$")


class ProductionDistributedCaptureValidationError(ValueError):
    """Raised when distributed activation identity or accounting is incomplete."""


class ProductionChannelCaptureScope(str, enum.Enum):
    """The concrete observation scope admitted for one channel."""

    EXACT_CGROUP = "exact-cgroup"
    TARGET_AND_DESCENDANTS = "target-and-descendants"
    NODE_SNAPSHOT = "node-snapshot"
    ALLOCATION = "allocation"
    INVOCATION = "invocation"
    RESOURCE_CONDITIONAL = "resource-conditional"


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionDistributedCaptureValidationError(
            f"{field} must be SHA-256"
        )


def _identity(
    *, run_id: object, nonce: object, cluster_name: object, job_id: object
) -> None:
    if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
        raise ProductionDistributedCaptureValidationError("run_id is invalid")
    _digest(nonce, "nonce")
    if not isinstance(cluster_name, str) or _NAME.fullmatch(cluster_name) is None:
        raise ProductionDistributedCaptureValidationError(
            "cluster_name is invalid"
        )
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
        raise ProductionDistributedCaptureValidationError("job_id is invalid")


def _node(value: object, field: str = "node_name") -> None:
    if not isinstance(value, str) or _NAME.fullmatch(value) is None:
        raise ProductionDistributedCaptureValidationError(f"{field} is invalid")


def _boot_id(value: object) -> None:
    try:
        parsed = uuid.UUID(value)  # type: ignore[arg-type]
    except (AttributeError, TypeError, ValueError) as exc:
        raise ProductionDistributedCaptureValidationError(
            "boot_id must be a canonical UUID"
        ) from exc
    if str(parsed) != value:
        raise ProductionDistributedCaptureValidationError(
            "boot_id must be a canonical UUID"
        )


def _utc(value: object, field: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise ProductionDistributedCaptureValidationError(
            f"{field} must use UTC"
        )


def _nodes(value: object, field: str, *, allow_empty: bool) -> None:
    if (
        not isinstance(value, tuple)
        or (not allow_empty and not value)
        or any(not isinstance(item, str) for item in value)
        or tuple(sorted(set(value))) != value
    ):
        raise ProductionDistributedCaptureValidationError(
            f"{field} must be unique and ordered"
        )
    for item in value:
        _node(item, field)


def _reason_codes(value: object, *, qualified: bool | None = None) -> None:
    if (
        not isinstance(value, tuple)
        or any(
            not isinstance(item, str) or _REASON.fullmatch(item) is None
            for item in value
        )
        or tuple(sorted(set(value))) != value
    ):
        raise ProductionDistributedCaptureValidationError(
            "failure_codes must be unique and ordered"
        )
    if qualified is not None and qualified == bool(value):
        raise ProductionDistributedCaptureValidationError(
            "qualification and failure codes disagree"
        )


@dataclass(frozen=True)
class ProductionDistributedChannelScope:
    """One channel's admitted distributed capture boundary."""

    channel: SensorChannel
    scope: ProductionChannelCaptureScope

    def __post_init__(self) -> None:
        if not isinstance(self.channel, SensorChannel) or not isinstance(
            self.scope, ProductionChannelCaptureScope
        ):
            raise ProductionDistributedCaptureValidationError(
                "channel scope is invalid"
            )


@dataclass(frozen=True)
class ProductionDistributedCapturePlan:
    """Frozen allocation membership and implementation identity before activation."""

    run_id: str
    nonce: str
    cluster_name: str
    job_id: int
    expected_nodes: tuple[str, ...]
    release_sha256: str
    compatibility_manifest_sha256: str
    sensor_bundle_plan_sha256: str
    channel_scopes: tuple[ProductionDistributedChannelScope, ...]
    created_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01:
            raise ProductionDistributedCaptureValidationError(
                "unsupported distributed capture schema"
            )
        _identity(
            run_id=self.run_id,
            nonce=self.nonce,
            cluster_name=self.cluster_name,
            job_id=self.job_id,
        )
        _nodes(self.expected_nodes, "expected_nodes", allow_empty=False)
        _digest(self.release_sha256, "release_sha256")
        _digest(
            self.compatibility_manifest_sha256,
            "compatibility_manifest_sha256",
        )
        _digest(self.sensor_bundle_plan_sha256, "sensor_bundle_plan_sha256")
        if (
            not isinstance(self.channel_scopes, tuple)
            or len(self.channel_scopes) != len(tuple(SensorChannel))
            or not all(
                isinstance(item, ProductionDistributedChannelScope)
                for item in self.channel_scopes
            )
            or tuple(item.channel for item in self.channel_scopes)
            != tuple(SensorChannel)
        ):
            raise ProductionDistributedCaptureValidationError(
                "channel scopes must contain every channel in frozen order"
            )
        _utc(self.created_at_utc, "created_at_utc")


@dataclass(frozen=True)
class ProductionNodeCaptureReady:
    """Trusted readiness for one exact allocation node and job cgroup."""

    run_id: str
    nonce: str
    cluster_name: str
    job_id: int
    node_name: str
    boot_id: str
    job_cgroup_path: str
    job_cgroup_id: int
    activation_implementation_sha256: str
    channel_precondition_sha256: tuple[tuple[SensorChannel, str], ...]
    ready_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01:
            raise ProductionDistributedCaptureValidationError(
                "unsupported distributed capture schema"
            )
        _identity(
            run_id=self.run_id,
            nonce=self.nonce,
            cluster_name=self.cluster_name,
            job_id=self.job_id,
        )
        _node(self.node_name)
        _boot_id(self.boot_id)
        path = PurePosixPath(self.job_cgroup_path)
        if (
            not isinstance(self.job_cgroup_path, str)
            or not path.is_absolute()
            or self.job_cgroup_path == "/"
            or path.as_posix() != self.job_cgroup_path
            or ".." in path.parts
        ):
            raise ProductionDistributedCaptureValidationError(
                "job_cgroup_path must be canonical and absolute"
            )
        if (
            isinstance(self.job_cgroup_id, bool)
            or not isinstance(self.job_cgroup_id, int)
            or not 1 <= self.job_cgroup_id <= (1 << 64) - 1
        ):
            raise ProductionDistributedCaptureValidationError(
                "job_cgroup_id is invalid"
            )
        _digest(
            self.activation_implementation_sha256,
            "activation_implementation_sha256",
        )
        values = self.channel_precondition_sha256
        if (
            not isinstance(values, tuple)
            or len(values) != len(tuple(SensorChannel))
            or tuple(
                item[0]
                for item in values
                if isinstance(item, tuple) and len(item) == 2
            )
            != tuple(SensorChannel)
        ):
            raise ProductionDistributedCaptureValidationError(
                "channel preconditions must contain every channel in frozen order"
            )
        for item in values:
            if (
                not isinstance(item, tuple)
                or len(item) != 2
                or not isinstance(item[0], SensorChannel)
            ):
                raise ProductionDistributedCaptureValidationError(
                    "channel precondition is invalid"
                )
            _digest(item[1], "channel precondition")
        _utc(self.ready_at_utc, "ready_at_utc")


@dataclass(frozen=True)
class ProductionNodeCaptureFailure:
    """Evidence-backed failure before one allocation node became ready."""

    run_id: str
    nonce: str
    cluster_name: str
    job_id: int
    node_name: str
    boot_id: str
    reason_code: str
    evidence_sha256: str
    failed_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01:
            raise ProductionDistributedCaptureValidationError(
                "unsupported distributed capture schema"
            )
        _identity(
            run_id=self.run_id,
            nonce=self.nonce,
            cluster_name=self.cluster_name,
            job_id=self.job_id,
        )
        _node(self.node_name)
        _boot_id(self.boot_id)
        if not isinstance(self.reason_code, str) or _REASON.fullmatch(
            self.reason_code
        ) is None:
            raise ProductionDistributedCaptureValidationError(
                "reason_code is invalid"
            )
        _digest(self.evidence_sha256, "evidence_sha256")
        _utc(self.failed_at_utc, "failed_at_utc")


@dataclass(frozen=True)
class ProductionDistributedReadiness:
    """Complete assessment of the frozen allocation membership."""

    run_id: str
    job_id: int
    plan_sha256: str
    registration_set_sha256: str
    expected_nodes: tuple[str, ...]
    ready_nodes: tuple[str, ...]
    missing_nodes: tuple[str, ...]
    failed_nodes: tuple[str, ...]
    authorized: bool
    failure_codes: tuple[str, ...]
    assessed_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01:
            raise ProductionDistributedCaptureValidationError(
                "unsupported distributed capture schema"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionDistributedCaptureValidationError("run_id is invalid")
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionDistributedCaptureValidationError("job_id is invalid")
        _digest(self.plan_sha256, "plan_sha256")
        _digest(self.registration_set_sha256, "registration_set_sha256")
        _nodes(self.expected_nodes, "expected_nodes", allow_empty=False)
        _nodes(self.ready_nodes, "ready_nodes", allow_empty=True)
        _nodes(self.missing_nodes, "missing_nodes", allow_empty=True)
        _nodes(self.failed_nodes, "failed_nodes", allow_empty=True)
        sets = tuple(map(set, (self.ready_nodes, self.missing_nodes, self.failed_nodes)))
        if (
            sets[0] & sets[1]
            or sets[0] & sets[2]
            or sets[1] & sets[2]
            or set(self.expected_nodes) != sets[0] | sets[1] | sets[2]
        ):
            raise ProductionDistributedCaptureValidationError(
                "readiness node partition disagrees"
            )
        if not isinstance(self.authorized, bool):
            raise ProductionDistributedCaptureValidationError("authorized is invalid")
        _reason_codes(self.failure_codes)
        if self.authorized != (not self.missing_nodes and not self.failed_nodes):
            raise ProductionDistributedCaptureValidationError(
                "authorization disagrees with node readiness"
            )
        if self.authorized == bool(self.failure_codes):
            raise ProductionDistributedCaptureValidationError(
                "authorization and failure codes disagree"
            )
        _utc(self.assessed_at_utc, "assessed_at_utc")


@dataclass(frozen=True)
class ProductionDistributedLaunchAuthorization:
    """Positive trusted launch decision; absence never implies authorization."""

    run_id: str
    job_id: int
    plan_sha256: str
    registration_set_sha256: str
    expected_nodes: tuple[str, ...]
    authorized_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01:
            raise ProductionDistributedCaptureValidationError(
                "unsupported distributed capture schema"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionDistributedCaptureValidationError("run_id is invalid")
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionDistributedCaptureValidationError("job_id is invalid")
        _digest(self.plan_sha256, "plan_sha256")
        _digest(self.registration_set_sha256, "registration_set_sha256")
        _nodes(self.expected_nodes, "expected_nodes", allow_empty=False)
        _utc(self.authorized_at_utc, "authorized_at_utc")


@dataclass(frozen=True)
class ProductionNodeCaptureTerminal:
    """Sealed terminal identity for one node in the allocation."""

    run_id: str
    job_id: int
    node_name: str
    boot_id: str
    evidence_manifest_sha256: str
    sensor_bundle_outcome_sha256: str
    qualified: bool
    failure_codes: tuple[str, ...]
    finished_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01:
            raise ProductionDistributedCaptureValidationError(
                "unsupported distributed capture schema"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionDistributedCaptureValidationError("run_id is invalid")
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionDistributedCaptureValidationError("job_id is invalid")
        _node(self.node_name)
        _boot_id(self.boot_id)
        _digest(self.evidence_manifest_sha256, "evidence_manifest_sha256")
        _digest(self.sensor_bundle_outcome_sha256, "sensor_bundle_outcome_sha256")
        if not isinstance(self.qualified, bool):
            raise ProductionDistributedCaptureValidationError("qualified is invalid")
        _reason_codes(self.failure_codes, qualified=self.qualified)
        _utc(self.finished_at_utc, "finished_at_utc")


@dataclass(frozen=True)
class ProductionDistributedCaptureOutcome:
    """Allocation-wide terminal accounting without missing-node erasure."""

    run_id: str
    job_id: int
    plan_sha256: str
    authorization_sha256: str
    expected_nodes: tuple[str, ...]
    terminal_nodes: tuple[str, ...]
    missing_nodes: tuple[str, ...]
    failed_nodes: tuple[str, ...]
    qualified: bool
    failure_codes: tuple[str, ...]
    finished_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01:
            raise ProductionDistributedCaptureValidationError(
                "unsupported distributed capture schema"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionDistributedCaptureValidationError("run_id is invalid")
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionDistributedCaptureValidationError("job_id is invalid")
        _digest(self.plan_sha256, "plan_sha256")
        _digest(self.authorization_sha256, "authorization_sha256")
        _nodes(self.expected_nodes, "expected_nodes", allow_empty=False)
        _nodes(self.terminal_nodes, "terminal_nodes", allow_empty=True)
        _nodes(self.missing_nodes, "missing_nodes", allow_empty=True)
        _nodes(self.failed_nodes, "failed_nodes", allow_empty=True)
        if set(self.expected_nodes) != set(self.terminal_nodes) | set(
            self.missing_nodes
        ):
            raise ProductionDistributedCaptureValidationError(
                "terminal node accounting disagrees"
            )
        if not set(self.failed_nodes).issubset(self.terminal_nodes):
            raise ProductionDistributedCaptureValidationError(
                "failed nodes must have terminal evidence"
            )
        if not isinstance(self.qualified, bool):
            raise ProductionDistributedCaptureValidationError("qualified is invalid")
        _reason_codes(self.failure_codes, qualified=self.qualified)
        if self.qualified != (not self.missing_nodes and not self.failed_nodes):
            raise ProductionDistributedCaptureValidationError(
                "distributed qualification disagrees with node outcomes"
            )
        _utc(self.finished_at_utc, "finished_at_utc")
