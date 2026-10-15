"""Observed termination of one released production workload lifetime."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone


PRODUCTION_WORKLOAD_EXECUTION_SCHEMA_V01 = (
    "ambit.production-workload-execution/v0.1"
)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class ProductionWorkloadExecutionValidationError(ValueError):
    """Raised when an execution observation is internally inconsistent."""


class ProductionWorkloadTermination(str, enum.Enum):
    """What the trusted owner actually observed about command termination."""

    EXITED = "exited"
    TIMED_OUT = "timed-out"
    OBSERVATION_FAILED = "observation-failed"


@dataclass(frozen=True)
class ProductionWorkloadExecutionObservation:
    """Exit observation bound to one exact seven-channel release document."""

    run_id: str
    workload_release_sha256: str
    observed_at_utc: datetime
    termination: ProductionWorkloadTermination
    exit_code: int | None
    reason_code: str | None
    schema_version: str = PRODUCTION_WORKLOAD_EXECUTION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_WORKLOAD_EXECUTION_SCHEMA_V01:
            raise ProductionWorkloadExecutionValidationError(
                "unsupported workload execution schema"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionWorkloadExecutionValidationError("run_id is invalid")
        if (
            not isinstance(self.workload_release_sha256, str)
            or _DIGEST.fullmatch(self.workload_release_sha256) is None
        ):
            raise ProductionWorkloadExecutionValidationError(
                "workload release digest is invalid"
            )
        if (
            not isinstance(self.observed_at_utc, datetime)
            or self.observed_at_utc.tzinfo is None
            or self.observed_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.observed_at_utc)
        ):
            raise ProductionWorkloadExecutionValidationError(
                "observation time must be UTC"
            )
        if not isinstance(self.termination, ProductionWorkloadTermination):
            raise ProductionWorkloadExecutionValidationError(
                "termination is invalid"
            )
        if self.termination is ProductionWorkloadTermination.EXITED:
            valid = (
                not isinstance(self.exit_code, bool)
                and isinstance(self.exit_code, int)
                and -(1 << 31) <= self.exit_code <= (1 << 31) - 1
                and self.reason_code is None
            )
        elif self.termination is ProductionWorkloadTermination.TIMED_OUT:
            valid = self.exit_code is None and self.reason_code == "workload-timeout"
        else:
            valid = (
                self.exit_code is None
                and self.reason_code == "workload-wait-failed"
            )
        if not valid:
            raise ProductionWorkloadExecutionValidationError(
                "termination fields disagree"
            )
