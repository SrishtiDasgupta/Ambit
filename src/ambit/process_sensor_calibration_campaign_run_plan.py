"""Production run-plan construction for a frozen calibration campaign entry."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .schemas.process_sensor_calibration_campaign import CalibrationCampaignEntry
from .schemas.run_artifacts import (
    ControllerKind,
    FrozenInput,
    RunPlan,
    VersionedReference,
)
from .storage.json_process_sensor_calibration import calibration_cell_sha256


class CalibrationCampaignRunPlanConfigurationError(ValueError):
    """Raised when production run-plan configuration is ambiguous or invalid."""


def _reference(value: object, field: str) -> None:
    if not isinstance(value, VersionedReference):
        raise CalibrationCampaignRunPlanConfigurationError(
            f"{field} must be a VersionedReference"
        )


def _simple_prefix(value: object) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value in (".", "..")
        or "/" in value
        or "\x00" in value
    ):
        raise CalibrationCampaignRunPlanConfigurationError(
            "run_label_prefix must be a simple non-empty name"
        )


@dataclass(frozen=True)
class CalibrationCampaignRunPlanConfiguration:
    """Shared references frozen for every run in one production campaign."""

    task: VersionedReference
    contract: VersionedReference
    result_validator: VersionedReference
    decision_policy: VersionedReference
    runtime_profile: VersionedReference
    collector_version: VersionedReference
    workload_version: VersionedReference
    launcher_version: VersionedReference
    cgroup_probe_version: VersionedReference
    run_label_prefix: str

    def __post_init__(self) -> None:
        for field in (
            "task",
            "contract",
            "result_validator",
            "decision_policy",
            "runtime_profile",
            "collector_version",
            "workload_version",
            "launcher_version",
            "cgroup_probe_version",
        ):
            _reference(getattr(self, field), field)
        _simple_prefix(self.run_label_prefix)
        component_ids = tuple(
            item.identifier for item in self.component_versions
        )
        if len(component_ids) != len(set(component_ids)):
            raise CalibrationCampaignRunPlanConfigurationError(
                "component version identifiers must be unique"
            )

    @property
    def component_versions(self) -> tuple[VersionedReference, ...]:
        """Return the four executable/helper versions declared for each run."""

        return (
            self.collector_version,
            self.workload_version,
            self.launcher_version,
            self.cgroup_probe_version,
        )


CalibrationCampaignRunPlanBuilder = Callable[
    [CalibrationCampaignEntry, datetime], RunPlan
]


def make_calibration_campaign_run_plan_builder(
    configuration: CalibrationCampaignRunPlanConfiguration,
) -> CalibrationCampaignRunPlanBuilder:
    """Bind trusted campaign-wide metadata into a pure per-entry builder."""

    if not isinstance(configuration, CalibrationCampaignRunPlanConfiguration):
        raise CalibrationCampaignRunPlanConfigurationError(
            "configuration must be a CalibrationCampaignRunPlanConfiguration"
        )

    def build(entry: CalibrationCampaignEntry, created_at_utc: datetime) -> RunPlan:
        if not isinstance(entry, CalibrationCampaignEntry):
            raise CalibrationCampaignRunPlanConfigurationError(
                "entry must be a CalibrationCampaignEntry"
            )
        if (
            not isinstance(created_at_utc, datetime)
            or created_at_utc.tzinfo is None
            or created_at_utc.utcoffset()
            != timezone.utc.utcoffset(created_at_utc)
        ):
            raise CalibrationCampaignRunPlanConfigurationError(
                "created_at_utc must be timezone-aware UTC"
            )
        return RunPlan(
            run_id=entry.run_id,
            run_label=(
                f"{configuration.run_label_prefix}_{entry.ordinal:03d}"
            ),
            created_at_utc=created_at_utc,
            task=configuration.task,
            contract=configuration.contract,
            result_validator=configuration.result_validator,
            controller_kind=ControllerKind.DETERMINISTIC,
            decision_policy=configuration.decision_policy,
            runtime_profile=configuration.runtime_profile,
            inputs=(
                FrozenInput(
                    logical_name="calibration_cell",
                    relative_path="input/calibration-cell.json",
                    sha256=calibration_cell_sha256(entry.cell),
                ),
            ),
            component_versions=configuration.component_versions,
            experimental_repeat=entry.experimental_repeat,
        )

    return build
