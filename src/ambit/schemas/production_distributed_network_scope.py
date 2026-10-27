"""Contracts for exact per-step distributed network capture admission."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath


PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_SCHEMA_V01 = (
    "ambit.production-distributed-network-scope/v0.1"
)
PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_MODE_V01 = (
    "exact-per-step-single-subject"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_STEP_ID = re.compile(r"^[1-9][0-9]{0,19}[.][0-9]{1,10}$")


class ProductionDistributedNetworkScopeValidationError(ValueError):
    """Raised when exact per-step network identity is incomplete."""


def _utc(value: object, field: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise ProductionDistributedNetworkScopeValidationError(
            f"{field} must use UTC"
        )


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionDistributedNetworkScopeValidationError(
            f"{field} must be SHA-256"
        )


def _identity(run_id: object, job_id: object, step_id: object) -> None:
    if not isinstance(run_id, str) or _RUN_ID.fullmatch(run_id) is None:
        raise ProductionDistributedNetworkScopeValidationError("run_id is invalid")
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
        raise ProductionDistributedNetworkScopeValidationError("job_id is invalid")
    if not isinstance(step_id, str) or _STEP_ID.fullmatch(step_id) is None:
        raise ProductionDistributedNetworkScopeValidationError("step_id is invalid")
    if int(step_id.split(".", 1)[0]) != job_id:
        raise ProductionDistributedNetworkScopeValidationError(
            "step_id disagrees with job_id"
        )


@dataclass(frozen=True)
class ProductionNetworkStepRegistration:
    """One node's exact step cgroup and sole local DNS subject."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    boot_id: str
    step_cgroup_path: str
    step_cgroup_id: int
    local_task_count: int
    subject_identity_sha256: str
    registered_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_SCHEMA_V01:
            raise ProductionDistributedNetworkScopeValidationError(
                "unsupported network scope schema"
            )
        _identity(self.run_id, self.job_id, self.step_id)
        if not isinstance(self.node_name, str) or _NAME.fullmatch(self.node_name) is None:
            raise ProductionDistributedNetworkScopeValidationError(
                "node_name is invalid"
            )
        try:
            parsed_boot = uuid.UUID(self.boot_id)
        except (AttributeError, TypeError, ValueError) as exc:
            raise ProductionDistributedNetworkScopeValidationError(
                "boot_id is invalid"
            ) from exc
        if str(parsed_boot) != self.boot_id:
            raise ProductionDistributedNetworkScopeValidationError(
                "boot_id is invalid"
            )
        path = PurePosixPath(self.step_cgroup_path)
        if (
            not isinstance(self.step_cgroup_path, str)
            or not path.is_absolute()
            or self.step_cgroup_path == "/"
            or path.as_posix() != self.step_cgroup_path
            or ".." in path.parts
            or path.parts.count(f"job_{self.job_id}") != 1
            or path.parts.count(
                f"step_{self.step_id.split('.', 1)[1]}"
            )
            != 1
        ):
            raise ProductionDistributedNetworkScopeValidationError(
                "step_cgroup_path is invalid"
            )
        if (
            isinstance(self.step_cgroup_id, bool)
            or not isinstance(self.step_cgroup_id, int)
            or not 1 <= self.step_cgroup_id <= (1 << 64) - 1
        ):
            raise ProductionDistributedNetworkScopeValidationError(
                "step_cgroup_id is invalid"
            )
        if (
            isinstance(self.local_task_count, bool)
            or not isinstance(self.local_task_count, int)
            or self.local_task_count < 1
        ):
            raise ProductionDistributedNetworkScopeValidationError(
                "local_task_count is invalid"
            )
        _digest(self.subject_identity_sha256, "subject_identity_sha256")
        _utc(self.registered_at_utc, "registered_at_utc")


@dataclass(frozen=True)
class ProductionDistributedNetworkScopeAdmission:
    """Positive-only exact-step network admission for the complete node set."""

    run_id: str
    job_id: int
    step_id: str
    plan_sha256: str
    expected_nodes: tuple[str, ...]
    registered_nodes: tuple[str, ...]
    registration_set_sha256: str
    scope_mode: str
    admitted_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_SCHEMA_V01:
            raise ProductionDistributedNetworkScopeValidationError(
                "unsupported network scope schema"
            )
        _identity(self.run_id, self.job_id, self.step_id)
        _digest(self.plan_sha256, "plan_sha256")
        _digest(self.registration_set_sha256, "registration_set_sha256")
        for field in ("expected_nodes", "registered_nodes"):
            value = getattr(self, field)
            if (
                not isinstance(value, tuple)
                or tuple(sorted(set(value))) != value
                or not value
                or any(
                    not isinstance(item, str) or _NAME.fullmatch(item) is None
                    for item in value
                )
            ):
                raise ProductionDistributedNetworkScopeValidationError(
                    f"{field} is invalid"
                )
        if self.registered_nodes != self.expected_nodes:
            raise ProductionDistributedNetworkScopeValidationError(
                "network registration does not cover the allocation"
            )
        if self.scope_mode != PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_MODE_V01:
            raise ProductionDistributedNetworkScopeValidationError(
                "network scope mode is unsupported"
            )
        _utc(self.admitted_at_utc, "admitted_at_utc")
