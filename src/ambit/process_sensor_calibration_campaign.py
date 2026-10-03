"""Pure construction of predeclared process-sensor calibration campaigns."""

from __future__ import annotations

from datetime import datetime

from .schemas.process_sensor_calibration import (
    CalibrationStage,
    ProcessSensorCalibrationCell,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from .schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignEntry,
    ProcessSensorCalibrationCampaignPlan,
)
from .schemas.process_sensor_records import ProcessSensorScopeMatch


_FUNCTIONAL_RING_CAPACITIES = (1 << 16, 1 << 18, 1 << 20, 1 << 22)
_FUNCTIONAL_DRAIN_INTERVALS = (1_000, 10_000, 100_000)
_FUNCTIONAL_WORKLOADS = (
    ProcessStressWorkload(
        profile=StressWorkloadProfile.SEQUENTIAL,
        operation_count=3,
    ),
    ProcessStressWorkload(
        profile=StressWorkloadProfile.BURST,
        operation_count=5,
        burst_size=3,
    ),
    ProcessStressWorkload(
        profile=StressWorkloadProfile.EXEC_HEAVY,
        worker_count=2,
        execs_per_worker=3,
    ),
)

_SCREENING_SENTINEL_CONFIGURATIONS = (
    ("weak", 1 << 16, 100_000),
    ("strong", 1 << 22, 1_000),
)
_SCREENING_SENTINEL_WORKLOADS = (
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
        for load in (16, 64, 256, 1_024)
    ),
    *(
        ProcessStressWorkload(
            profile=StressWorkloadProfile.EXEC_HEAVY,
            worker_count=workers,
            execs_per_worker=8,
        )
        for workers in (4, 16, 64, 256)
    ),
)


def build_functional_candidate_campaign(
    *, campaign_id: str, created_at_utc: datetime
) -> ProcessSensorCalibrationCampaignPlan:
    """Build the fixed 36-run D062e1 functional candidate matrix."""

    entries: list[CalibrationCampaignEntry] = []
    for ring_capacity in _FUNCTIONAL_RING_CAPACITIES:
        for drain_interval in _FUNCTIONAL_DRAIN_INTERVALS:
            for workload in _FUNCTIONAL_WORKLOADS:
                ordinal = len(entries) + 1
                profile = workload.profile.value
                cell = ProcessSensorCalibrationCell(
                    cell_id=(
                        f"functional-{profile}-{ring_capacity}-"
                        f"{drain_interval}us"
                    ),
                    stage=CalibrationStage.CORRECTNESS,
                    workload=workload,
                    scope_match=(
                        ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
                    ),
                    ring_capacity_bytes=ring_capacity,
                    drain_interval_microseconds=drain_interval,
                    workload_cpu=0,
                    collector_cpu=1,
                    timeout_seconds=30,
                    expected_events=workload.expected_events,
                )
                entries.append(
                    CalibrationCampaignEntry(
                        ordinal=ordinal,
                        run_id=f"{campaign_id}-run-{ordinal:03d}",
                        experimental_repeat=1,
                        cell=cell,
                    )
                )
    return ProcessSensorCalibrationCampaignPlan(
        campaign_id=campaign_id,
        created_at_utc=created_at_utc,
        entries=tuple(entries),
    )


def build_screening_sentinel_campaign(
    *, campaign_id: str, created_at_utc: datetime
) -> ProcessSensorCalibrationCampaignPlan:
    """Build the fixed 54-run D062e2 Phase A endpoint campaign."""

    entries: list[CalibrationCampaignEntry] = []
    for block_index, workload in enumerate(_SCREENING_SENTINEL_WORKLOADS):
        for repeat in range(1, 4):
            configurations = _SCREENING_SENTINEL_CONFIGURATIONS
            if (block_index + repeat - 1) % 2 != 0:
                configurations = tuple(reversed(configurations))
            for endpoint, ring_capacity, drain_interval in configurations:
                ordinal = len(entries) + 1
                profile = workload.profile.value
                load = (
                    workload.operation_count
                    if workload.operation_count is not None
                    else workload.worker_count
                )
                cell = ProcessSensorCalibrationCell(
                    cell_id=f"screening-{profile}-{load}-{endpoint}",
                    stage=CalibrationStage.SCREENING,
                    workload=workload,
                    scope_match=(
                        ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
                    ),
                    ring_capacity_bytes=ring_capacity,
                    drain_interval_microseconds=drain_interval,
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
