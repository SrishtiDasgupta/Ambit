"""Immutable selection contract for process-sensor boundary campaigns."""

from __future__ import annotations

import re
from dataclasses import dataclass


PROCESS_SENSOR_BOUNDARY_SELECTION_SCHEMA_V01 = (
    "ambit.process-sensor-boundary-selection/v0.1"
)
PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01 = (
    "ambit.process-sensor-boundary-selection-policy/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ProcessSensorBoundarySelectionValidationError(ValueError):
    """Raised when a boundary selection violates its immutable contract."""


def _simple_name(value: str, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value in (".", "..")
        or "/" in value
        or "\x00" in value
    ):
        raise ProcessSensorBoundarySelectionValidationError(
            f"{field} must be a simple non-empty name"
        )


def _digest(value: str, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ProcessSensorBoundarySelectionValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


def _increasing_pair(value: tuple[int, ...], field: str) -> None:
    if (
        not isinstance(value, tuple)
        or len(value) != 2
        or any(
            not isinstance(item, int) or isinstance(item, bool) or item < 1
            for item in value
        )
        or value[0] >= value[1]
    ):
        raise ProcessSensorBoundarySelectionValidationError(
            f"{field} must be an increasing pair of positive integers"
        )


@dataclass(frozen=True)
class ProcessSensorBoundarySelection:
    """Source-bound Phase B loads and resulting frozen campaign identity."""

    campaign_id: str
    source_campaign_id: str
    source_analysis_sha256: str
    selection_policy: str
    burst_operation_counts: tuple[int, int]
    exec_heavy_worker_counts: tuple[int, int]
    execs_per_worker: int
    campaign_plan_sha256: str
    schema_version: str = PROCESS_SENSOR_BOUNDARY_SELECTION_SCHEMA_V01

    def __post_init__(self) -> None:
        _simple_name(self.campaign_id, "campaign_id")
        _simple_name(self.source_campaign_id, "source_campaign_id")
        _digest(self.source_analysis_sha256, "source_analysis_sha256")
        _digest(self.campaign_plan_sha256, "campaign_plan_sha256")
        if self.schema_version != PROCESS_SENSOR_BOUNDARY_SELECTION_SCHEMA_V01:
            raise ProcessSensorBoundarySelectionValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if self.selection_policy != PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01:
            raise ProcessSensorBoundarySelectionValidationError(
                f"unsupported selection_policy: {self.selection_policy!r}"
            )
        _increasing_pair(self.burst_operation_counts, "burst_operation_counts")
        _increasing_pair(
            self.exec_heavy_worker_counts, "exec_heavy_worker_counts"
        )
        if self.execs_per_worker != 8:
            raise ProcessSensorBoundarySelectionValidationError(
                "execs_per_worker must equal the frozen Phase A value 8"
            )
