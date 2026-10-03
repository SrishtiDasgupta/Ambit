"""Pure source-bound construction of the process-sensor Phase B campaign."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .process_sensor_screening_analysis import (
    ProcessSensorScreeningAnalysisReport,
    ProcessSensorScreeningGroup,
)
from .schemas.process_sensor_boundary import (
    PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01,
    ProcessSensorBoundarySelection,
)
from .schemas.process_sensor_calibration import (
    CalibrationStage,
    CalibrationTraceDisposition,
    ProcessSensorCalibrationCell,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from .schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignEntry,
    ProcessSensorCalibrationCampaignPlan,
)
from .schemas.process_sensor_records import ProcessSensorScopeMatch
from .storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
)


_RING_CAPACITIES = (1 << 16, 1 << 18, 1 << 20, 1 << 22)
_DRAIN_INTERVALS = (1_000, 10_000, 100_000)
_WEAK = (1 << 16, 100_000)
_STRONG = (1 << 22, 1_000)
_BURST_LADDER = (16, 64, 256, 1_024)
_EXEC_LADDER = (4, 16, 64, 256)


class ProcessSensorBoundaryCampaignError(ValueError):
    """Raised when Phase A cannot produce the frozen Phase B campaign."""


@dataclass(frozen=True)
class ProcessSensorBoundaryCampaignDesign:
    """The source-bound selection record and the plan it identifies."""

    selection: ProcessSensorBoundarySelection
    plan: ProcessSensorCalibrationCampaignPlan


def _group_load(group: ProcessSensorScreeningGroup) -> int:
    if group.profile is StressWorkloadProfile.EXEC_HEAVY:
        if group.worker_count is None or group.execs_per_worker != 8:
            raise ProcessSensorBoundaryCampaignError(
                "exec-heavy Phase A group has an invalid workload"
            )
        return group.worker_count
    if group.operation_count is None:
        raise ProcessSensorBoundaryCampaignError(
            f"{group.profile.value} Phase A group has no operation count"
        )
    if (
        group.profile is StressWorkloadProfile.BURST
        and group.burst_size != group.operation_count
    ):
        raise ProcessSensorBoundaryCampaignError(
            "burst Phase A group must use equal operation and burst counts"
        )
    return group.operation_count


def _index_groups(
    analysis: ProcessSensorScreeningAnalysisReport,
) -> dict[tuple[StressWorkloadProfile, int, tuple[int, int]], ProcessSensorScreeningGroup]:
    if not isinstance(analysis, ProcessSensorScreeningAnalysisReport):
        raise ProcessSensorBoundaryCampaignError(
            "analysis must be a ProcessSensorScreeningAnalysisReport"
        )
    indexed = {}
    for group in analysis.groups:
        endpoint = (
            group.ring_capacity_bytes,
            group.drain_interval_microseconds,
        )
        if endpoint not in (_WEAK, _STRONG):
            raise ProcessSensorBoundaryCampaignError(
                "Phase A contains a non-sentinel sensor configuration"
            )
        if (
            group.experimental_repeats != (1, 2, 3)
            or len(group.trace_dispositions) != 3
            or any(
                item is CalibrationTraceDisposition.UNQUALIFIED
                for item in group.trace_dispositions
            )
        ):
            raise ProcessSensorBoundaryCampaignError(
                "Phase A group must contain three qualified repetitions"
            )
        key = (group.profile, _group_load(group), endpoint)
        if key in indexed:
            raise ProcessSensorBoundaryCampaignError(
                "Phase A contains a duplicate sentinel group"
            )
        indexed[key] = group
    return indexed


def _selected_pair(
    *,
    indexed: dict[
        tuple[StressWorkloadProfile, int, tuple[int, int]],
        ProcessSensorScreeningGroup,
    ],
    profile: StressWorkloadProfile,
    ladder: tuple[int, ...],
) -> tuple[int, int]:
    label = profile.value
    for load in ladder:
        for endpoint in (_WEAK, _STRONG):
            if (profile, load, endpoint) not in indexed:
                raise ProcessSensorBoundaryCampaignError(
                    f"{label} Phase A does not contain the complete sentinel ladder"
                )
    lowest_strong = indexed[(profile, ladder[0], _STRONG)]
    if any(
        item is not CalibrationTraceDisposition.CLEAN
        for item in lowest_strong.trace_dispositions
    ):
        raise ProcessSensorBoundaryCampaignError(
            f"{label} strong endpoint loses at the lowest load"
        )
    first_loss_index = None
    for index, load in enumerate(ladder):
        weak = indexed[(profile, load, _WEAK)]
        if any(
            item is CalibrationTraceDisposition.DETECTED_INCOMPLETE
            for item in weak.trace_dispositions
        ):
            first_loss_index = index
            break
    if first_loss_index is None:
        raise ProcessSensorBoundaryCampaignError(
            f"{label} Phase A does not bracket a weak-endpoint loss"
        )
    if first_loss_index == 0:
        raise ProcessSensorBoundaryCampaignError(
            f"{label} first weak loss has no preceding load"
        )
    return (ladder[first_loss_index - 1], ladder[first_loss_index])


def _workloads(
    burst: tuple[int, int], execution: tuple[int, int]
) -> tuple[ProcessStressWorkload, ...]:
    return (
        ProcessStressWorkload(
            profile=StressWorkloadProfile.SEQUENTIAL,
            operation_count=2_048,
        ),
        *(
            ProcessStressWorkload(
                profile=StressWorkloadProfile.BURST,
                operation_count=load,
                burst_size=load,
            )
            for load in burst
        ),
        *(
            ProcessStressWorkload(
                profile=StressWorkloadProfile.EXEC_HEAVY,
                worker_count=workers,
                execs_per_worker=8,
            )
            for workers in execution
        ),
    )


def _build_plan(
    *,
    campaign_id: str,
    created_at_utc: datetime,
    burst: tuple[int, int],
    execution: tuple[int, int],
) -> ProcessSensorCalibrationCampaignPlan:
    base = tuple(
        (ring, drain) for ring in _RING_CAPACITIES for drain in _DRAIN_INTERVALS
    )
    entries: list[CalibrationCampaignEntry] = []
    for workload in _workloads(burst, execution):
        load = (
            workload.operation_count
            if workload.operation_count is not None
            else workload.worker_count
        )
        assert load is not None
        for repeat, offset in enumerate((0, 4, 8), start=1):
            configurations = base[offset:] + base[:offset]
            for ring, drain in configurations:
                ordinal = len(entries) + 1
                cell = ProcessSensorCalibrationCell(
                    cell_id=(
                        f"boundary-{workload.profile.value}-{load}-"
                        f"{ring}-{drain}us"
                    ),
                    stage=CalibrationStage.BOUNDARY,
                    workload=workload,
                    scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
                    ring_capacity_bytes=ring,
                    drain_interval_microseconds=drain,
                    workload_cpu=0,
                    collector_cpu=1,
                    timeout_seconds=30,
                    expected_events=workload.expected_events,
                )
                entries.append(
                    CalibrationCampaignEntry(
                        ordinal=ordinal,
                        run_id=f"{campaign_id}-run-{ordinal:03d}",
                        experimental_repeat=repeat,
                        cell=cell,
                    )
                )
    return ProcessSensorCalibrationCampaignPlan(
        campaign_id=campaign_id,
        created_at_utc=created_at_utc,
        entries=tuple(entries),
    )


def build_process_sensor_boundary_campaign(
    *,
    analysis: ProcessSensorScreeningAnalysisReport,
    source_analysis_sha256: str,
    campaign_id: str,
    created_at_utc: datetime,
) -> ProcessSensorBoundaryCampaignDesign:
    """Derive and freeze Phase B from the predeclared Phase A rule."""

    indexed = _index_groups(analysis)
    burst = _selected_pair(
        indexed=indexed,
        profile=StressWorkloadProfile.BURST,
        ladder=_BURST_LADDER,
    )
    execution = _selected_pair(
        indexed=indexed,
        profile=StressWorkloadProfile.EXEC_HEAVY,
        ladder=_EXEC_LADDER,
    )
    plan = _build_plan(
        campaign_id=campaign_id,
        created_at_utc=created_at_utc,
        burst=burst,
        execution=execution,
    )
    selection = ProcessSensorBoundarySelection(
        campaign_id=campaign_id,
        source_campaign_id=analysis.campaign_id,
        source_analysis_sha256=source_analysis_sha256,
        selection_policy=PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01,
        burst_operation_counts=burst,
        exec_heavy_worker_counts=execution,
        execs_per_worker=8,
        campaign_plan_sha256=calibration_campaign_plan_sha256(plan),
    )
    return ProcessSensorBoundaryCampaignDesign(selection=selection, plan=plan)
