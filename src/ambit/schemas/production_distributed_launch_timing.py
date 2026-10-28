"""Canonical monotonic timing evidence for distributed launch calibration."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone


PRODUCTION_DISTRIBUTED_LAUNCH_TIMING_SCHEMA_V01 = (
    "ambit.production-distributed-launch-timing/v0.1"
)

_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_STEP_ID = re.compile(r"^[1-9][0-9]{0,19}[.][0-9]{1,10}$")
_REASON = re.compile(r"^[a-z0-9][a-z0-9-]{0,127}$")
_MILESTONES = {
    "coordinator": (
        "listener-ready", "readiness-authorized", "launch-authorized",
    ),
    "node": (
        "supervisor-ready", "readiness-authorized", "launch-authorized",
    ),
}


class ProductionDistributedLaunchTimingValidationError(ValueError):
    """Raised when calibration timing evidence is incomplete or ambiguous."""


@dataclass(frozen=True)
class ProductionDistributedLaunchTimingMilestone:
    """One process-local monotonic duration from timing start."""

    name: str
    elapsed_monotonic_ns: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.name, str)
            or _REASON.fullmatch(self.name) is None
            or isinstance(self.elapsed_monotonic_ns, bool)
            or not isinstance(self.elapsed_monotonic_ns, int)
            or self.elapsed_monotonic_ns < 0
        ):
            raise ProductionDistributedLaunchTimingValidationError(
                "launch timing milestone is invalid"
            )


@dataclass(frozen=True)
class ProductionDistributedLaunchTiming:
    """Terminal coordinator or node timing record, including failed attempts."""

    run_id: str
    job_id: int
    step_id: str
    role: str
    node_name: str
    expected_nodes: tuple[str, ...]
    readiness_delivered_nodes: tuple[str, ...]
    authorization_delivered_nodes: tuple[str, ...]
    readiness_timeout_seconds: int
    authorization_timeout_seconds: int
    milestones: tuple[ProductionDistributedLaunchTimingMilestone, ...]
    disposition: str
    terminal_stage: str
    reason_code: str | None
    started_at_utc: datetime
    completed_at_utc: datetime
    schema_version: str = PRODUCTION_DISTRIBUTED_LAUNCH_TIMING_SCHEMA_V01

    def __post_init__(self) -> None:
        if (
            self.schema_version != PRODUCTION_DISTRIBUTED_LAUNCH_TIMING_SCHEMA_V01
            or not isinstance(self.run_id, str)
            or _RUN_ID.fullmatch(self.run_id) is None
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or not isinstance(self.step_id, str)
            or _STEP_ID.fullmatch(self.step_id) is None
            or int(self.step_id.split(".", 1)[0]) != self.job_id
            or self.role not in _MILESTONES
            or not isinstance(self.node_name, str)
            or _NAME.fullmatch(self.node_name) is None
            or self.disposition not in {"authorized", "failed"}
            or not isinstance(self.terminal_stage, str)
            or _REASON.fullmatch(self.terminal_stage) is None
        ):
            raise ProductionDistributedLaunchTimingValidationError(
                "launch timing identity is invalid"
            )
        for field in (
            "expected_nodes", "readiness_delivered_nodes",
            "authorization_delivered_nodes",
        ):
            value = getattr(self, field)
            if (
                not isinstance(value, tuple)
                or tuple(sorted(set(value))) != value
                or any(_NAME.fullmatch(item) is None for item in value)
            ):
                raise ProductionDistributedLaunchTimingValidationError(
                    f"{field} is invalid"
                )
        expected = set(self.expected_nodes)
        if (
            not self.expected_nodes
            or self.node_name not in expected
            or not set(self.readiness_delivered_nodes) <= expected
            or not set(self.authorization_delivered_nodes) <= expected
        ):
            raise ProductionDistributedLaunchTimingValidationError(
                "timing node partitions disagree"
            )
        for field in (
            "readiness_timeout_seconds", "authorization_timeout_seconds"
        ):
            value = getattr(self, field)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 300
            ):
                raise ProductionDistributedLaunchTimingValidationError(
                    f"{field} is invalid"
                )
        names = tuple(item.name for item in self.milestones)
        allowed = _MILESTONES[self.role]
        if (
            not isinstance(self.milestones, tuple)
            or names != allowed[: len(names)]
            or any(
                left.elapsed_monotonic_ns > right.elapsed_monotonic_ns
                for left, right in zip(self.milestones, self.milestones[1:])
            )
        ):
            raise ProductionDistributedLaunchTimingValidationError(
                "timing milestones are reordered or invalid"
            )
        success = self.disposition == "authorized"
        if (
            (success and (
                names != allowed
                or self.reason_code is not None
                or self.terminal_stage != "launch-authorized"
                or (
                    self.role == "coordinator"
                    and self.readiness_delivered_nodes != self.expected_nodes
                )
                or (
                    self.role == "coordinator"
                    and self.authorization_delivered_nodes
                    != self.expected_nodes
                )
                or (
                    self.role == "node"
                    and self.readiness_delivered_nodes != (self.node_name,)
                )
                or (
                    self.role == "node"
                    and self.authorization_delivered_nodes != (self.node_name,)
                )
            ))
            or (not success and (
                self.reason_code is None
                or _REASON.fullmatch(self.reason_code) is None
            ))
        ):
            raise ProductionDistributedLaunchTimingValidationError(
                "timing terminal outcome is invalid"
            )
        for field in ("started_at_utc", "completed_at_utc"):
            value = getattr(self, field)
            if (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() != timezone.utc.utcoffset(value)
            ):
                raise ProductionDistributedLaunchTimingValidationError(
                    f"{field} must use UTC"
                )
        if self.completed_at_utc < self.started_at_utc:
            raise ProductionDistributedLaunchTimingValidationError(
                "timing UTC interval is reversed"
            )
