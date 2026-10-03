from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_functional_candidate_campaign,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationStage,
    ProcessEventCounts,
    StressWorkloadProfile,
)
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignEntry,
    ProcessSensorCalibrationCampaignPlan,
    ProcessSensorCalibrationCampaignValidationError,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    read_calibration_campaign_plan,
    write_calibration_campaign_plan,
)


NOW = datetime(2026, 10, 3, 14, 0, tzinfo=timezone.utc)
CAMPAIGN_ID = "white-lion-process-functional-001"
RING_CAPACITIES = (1 << 16, 1 << 18, 1 << 20, 1 << 22)
DRAIN_INTERVALS = (1_000, 10_000, 100_000)
PROFILES = (
    StressWorkloadProfile.SEQUENTIAL,
    StressWorkloadProfile.BURST,
    StressWorkloadProfile.EXEC_HEAVY,
)


def campaign() -> ProcessSensorCalibrationCampaignPlan:
    return build_functional_candidate_campaign(
        campaign_id=CAMPAIGN_ID,
        created_at_utc=NOW,
    )


def test_functional_campaign_freezes_all_36_candidate_cells_once() -> None:
    plan = campaign()

    assert plan.campaign_id == CAMPAIGN_ID
    assert plan.created_at_utc == NOW
    assert len(plan.entries) == 36
    assert {
        (
            entry.cell.ring_capacity_bytes,
            entry.cell.drain_interval_microseconds,
            entry.cell.workload.profile,
        )
        for entry in plan.entries
    } == {
        (ring, drain, profile)
        for ring in RING_CAPACITIES
        for drain in DRAIN_INTERVALS
        for profile in PROFILES
    }


def test_functional_campaign_uses_the_predeclared_small_workloads() -> None:
    by_profile = {
        entry.cell.workload.profile: entry.cell.workload
        for entry in campaign().entries
    }

    sequential = by_profile[StressWorkloadProfile.SEQUENTIAL]
    assert sequential.operation_count == 3
    assert sequential.expected_events == ProcessEventCounts(3, 3, 4)

    burst = by_profile[StressWorkloadProfile.BURST]
    assert burst.operation_count == 5
    assert burst.burst_size == 3
    assert burst.expected_events == ProcessEventCounts(5, 5, 6)

    exec_heavy = by_profile[StressWorkloadProfile.EXEC_HEAVY]
    assert exec_heavy.worker_count == 2
    assert exec_heavy.execs_per_worker == 3
    assert exec_heavy.expected_events == ProcessEventCounts(2, 6, 3)


def test_functional_campaign_freezes_shared_execution_controls() -> None:
    for entry in campaign().entries:
        cell = entry.cell
        assert cell.stage is CalibrationStage.CORRECTNESS
        assert cell.scope_match is ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
        assert cell.workload_cpu == 0
        assert cell.collector_cpu == 1
        assert cell.timeout_seconds == 30
        assert cell.expected_events == cell.workload.expected_events
        assert entry.experimental_repeat == 1


def test_functional_campaign_order_and_run_ids_are_deterministic() -> None:
    first = campaign()
    second = campaign()

    assert first == second
    assert [entry.ordinal for entry in first.entries] == list(range(1, 37))
    assert [entry.run_id for entry in first.entries] == [
        f"{CAMPAIGN_ID}-run-{ordinal:03d}" for ordinal in range(1, 37)
    ]
    assert [
        (
            entry.cell.ring_capacity_bytes,
            entry.cell.drain_interval_microseconds,
            entry.cell.workload.profile,
        )
        for entry in first.entries
    ] == [
        (ring, drain, profile)
        for ring in RING_CAPACITIES
        for drain in DRAIN_INTERVALS
        for profile in PROFILES
    ]


def test_campaign_plan_rejects_non_utc_creation_time() -> None:
    with pytest.raises(
        ProcessSensorCalibrationCampaignValidationError,
        match="created_at_utc",
    ):
        replace(campaign(), created_at_utc=NOW.replace(tzinfo=None))

    with pytest.raises(
        ProcessSensorCalibrationCampaignValidationError,
        match="created_at_utc",
    ):
        replace(
            campaign(),
            created_at_utc=NOW.astimezone(timezone(timedelta(hours=2))),
        )


@pytest.mark.parametrize(
    "entries",
    [
        (),
        None,
    ],
)
def test_campaign_plan_requires_a_nonempty_entry_tuple(entries: object) -> None:
    with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
        replace(campaign(), entries=entries)  # type: ignore[arg-type]


def test_campaign_plan_rejects_noncontiguous_ordinals() -> None:
    plan = campaign()
    changed = replace(plan.entries[1], ordinal=3)

    with pytest.raises(
        ProcessSensorCalibrationCampaignValidationError,
        match="contiguous",
    ):
        replace(plan, entries=(plan.entries[0], changed, *plan.entries[2:]))


def test_campaign_plan_rejects_duplicate_run_ids() -> None:
    plan = campaign()
    duplicate = replace(plan.entries[1], run_id=plan.entries[0].run_id)

    with pytest.raises(
        ProcessSensorCalibrationCampaignValidationError,
        match="run_id",
    ):
        replace(plan, entries=(plan.entries[0], duplicate, *plan.entries[2:]))


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("ordinal", 0),
        ("run_id", "contains/slash"),
        ("experimental_repeat", 0),
        ("cell", None),
    ),
)
def test_campaign_entry_validates_identity_repeat_and_cell(
    field: str, value: object
) -> None:
    entry = campaign().entries[0]

    with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
        replace(entry, **{field: value})


def test_campaign_plan_json_round_trip_is_canonical_and_no_overwrite(
    tmp_path: Path,
) -> None:
    expected = campaign()
    path = tmp_path / "campaign-plan.json"

    write_calibration_campaign_plan(path, expected)

    assert read_calibration_campaign_plan(path) == expected
    assert path.read_bytes().endswith(b"\n")
    assert json.loads(path.read_text(encoding="utf-8"))["campaign_id"] == CAMPAIGN_ID
    first_bytes = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_calibration_campaign_plan(path, expected)
    assert path.read_bytes() == first_bytes


def test_campaign_plan_digest_is_stable_and_sensitive_to_the_plan() -> None:
    expected = campaign()
    changed = replace(expected, campaign_id="white-lion-process-functional-002")

    assert calibration_campaign_plan_sha256(expected) == (
        calibration_campaign_plan_sha256(campaign())
    )
    assert calibration_campaign_plan_sha256(expected) != (
        calibration_campaign_plan_sha256(changed)
    )


def test_campaign_plan_reader_rejects_unknown_fields(tmp_path: Path) -> None:
    path = tmp_path / "campaign-plan.json"
    write_calibration_campaign_plan(path, campaign())
    value = json.loads(path.read_text(encoding="utf-8"))
    value["unexpected"] = True
    path.write_text(json.dumps(value), encoding="utf-8")

    with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
        read_calibration_campaign_plan(path)
