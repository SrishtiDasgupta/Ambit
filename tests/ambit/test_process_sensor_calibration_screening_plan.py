from __future__ import annotations

from datetime import datetime, timezone

from src.ambit.process_sensor_calibration_campaign import (
    build_screening_sentinel_campaign,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationStage,
    ProcessEventCounts,
    StressWorkloadProfile,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch


CREATED = datetime(2026, 10, 3, 20, 0, tzinfo=timezone.utc)
CAMPAIGN_ID = "white-lion-screening-sentinel-001"
WEAK = (1 << 16, 100_000)
STRONG = (1 << 22, 1_000)


def campaign():
    return build_screening_sentinel_campaign(
        campaign_id=CAMPAIGN_ID,
        created_at_utc=CREATED,
    )


def test_sentinel_campaign_freezes_exactly_54_runs() -> None:
    plan = campaign()

    assert plan.campaign_id == CAMPAIGN_ID
    assert plan.created_at_utc == CREATED
    assert len(plan.entries) == 54
    assert tuple(entry.ordinal for entry in plan.entries) == tuple(range(1, 55))
    assert tuple(entry.run_id for entry in plan.entries) == tuple(
        f"{CAMPAIGN_ID}-run-{ordinal:03d}" for ordinal in range(1, 55)
    )
    assert {entry.experimental_repeat for entry in plan.entries} == {1, 2, 3}


def test_sentinel_campaign_contains_only_the_two_endpoint_configurations() -> None:
    configurations = {
        (entry.cell.ring_capacity_bytes, entry.cell.drain_interval_microseconds)
        for entry in campaign().entries
    }

    assert configurations == {WEAK, STRONG}
    assert sum(
        (entry.cell.ring_capacity_bytes, entry.cell.drain_interval_microseconds)
        == WEAK
        for entry in campaign().entries
    ) == 27
    assert sum(
        (entry.cell.ring_capacity_bytes, entry.cell.drain_interval_microseconds)
        == STRONG
        for entry in campaign().entries
    ) == 27


def test_sentinel_campaign_freezes_the_agreed_profile_loads() -> None:
    workloads = {entry.cell.workload for entry in campaign().entries}

    sequential = {
        workload.operation_count
        for workload in workloads
        if workload.profile is StressWorkloadProfile.SEQUENTIAL
    }
    burst = {
        (workload.operation_count, workload.burst_size)
        for workload in workloads
        if workload.profile is StressWorkloadProfile.BURST
    }
    exec_heavy = {
        (workload.worker_count, workload.execs_per_worker)
        for workload in workloads
        if workload.profile is StressWorkloadProfile.EXEC_HEAVY
    }

    assert sequential == {2_048}
    assert burst == {(16, 16), (64, 64), (256, 256), (1_024, 1_024)}
    assert exec_heavy == {(4, 8), (16, 8), (64, 8), (256, 8)}


def test_sentinel_campaign_uses_independent_formulas_and_fixed_controls() -> None:
    for entry in campaign().entries:
        cell = entry.cell
        assert cell.stage is CalibrationStage.SCREENING
        assert cell.scope_match is ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
        assert cell.workload_cpu == 0
        assert cell.collector_cpu == 1
        assert cell.timeout_seconds == 30
        assert cell.expected_events == cell.workload.expected_events

    sequential = next(
        entry.cell for entry in campaign().entries
        if entry.cell.workload.profile is StressWorkloadProfile.SEQUENTIAL
    )
    assert sequential.expected_events == ProcessEventCounts(2_048, 2_048, 2_049)
    largest_burst = next(
        entry.cell for entry in campaign().entries
        if entry.cell.workload.profile is StressWorkloadProfile.BURST
        and entry.cell.workload.burst_size == 1_024
    )
    assert largest_burst.expected_events == ProcessEventCounts(1_024, 1_024, 1_025)
    largest_exec = next(
        entry.cell for entry in campaign().entries
        if entry.cell.workload.profile is StressWorkloadProfile.EXEC_HEAVY
        and entry.cell.workload.worker_count == 256
    )
    assert largest_exec.expected_events == ProcessEventCounts(256, 2_048, 257)


def test_sentinel_order_is_deterministic_interleaved_and_balanced() -> None:
    first = campaign()
    second = campaign()

    assert first == second
    blocks: dict[tuple[object, ...], list[tuple[int, int]]] = {}
    for entry in first.entries:
        workload = entry.cell.workload
        load = (
            workload.profile,
            workload.operation_count,
            workload.burst_size,
            workload.worker_count,
            workload.execs_per_worker,
        )
        blocks.setdefault(load, []).append(
            (
                entry.experimental_repeat,
                entry.cell.ring_capacity_bytes,
            )
        )

    assert len(blocks) == 9
    for block_index, entries in enumerate(blocks.values()):
        assert [repeat for repeat, _ in entries] == [1, 1, 2, 2, 3, 3]
        for pair_index in range(3):
            pair = entries[pair_index * 2 : pair_index * 2 + 2]
            assert {ring for _, ring in pair} == {WEAK[0], STRONG[0]}
            weak_first = pair[0][1] == WEAK[0]
            assert weak_first == ((block_index + pair_index) % 2 == 0)
