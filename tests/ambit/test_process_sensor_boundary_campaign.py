from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_boundary_campaign import (
    ProcessSensorBoundaryCampaignError,
    build_process_sensor_boundary_campaign,
)
from src.ambit.process_sensor_boundary_campaign_cli import main
from src.ambit.process_sensor_screening_analysis import (
    ProcessSensorScreeningAnalysisReport,
    ProcessSensorScreeningGroup,
)
from src.ambit.schemas.process_sensor_boundary import (
    PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01,
    ProcessSensorBoundarySelection,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationStage,
    CalibrationTraceDisposition,
    PeakEventCounts,
    StressWorkloadProfile,
)
from src.ambit.storage.json_process_sensor_boundary import (
    boundary_selection_sha256,
    read_boundary_selection,
    write_boundary_selection,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    read_calibration_campaign_plan,
)
from src.ambit.storage.json_run_artifacts import sha256_file


CREATED = datetime(2026, 10, 3, 21, 0, tzinfo=timezone.utc)
SOURCE_ANALYSIS_SHA256 = "a" * 64
RINGS = (1 << 16, 1 << 18, 1 << 20, 1 << 22)
DRAINS = (1_000, 10_000, 100_000)


def group(
    *,
    profile: StressWorkloadProfile,
    load: int,
    weak: bool,
    incomplete: bool,
) -> ProcessSensorScreeningGroup:
    dispositions = (
        (CalibrationTraceDisposition.DETECTED_INCOMPLETE,) * 3
        if incomplete
        else (CalibrationTraceDisposition.CLEAN,) * 3
    )
    return ProcessSensorScreeningGroup(
        profile=profile,
        operation_count=(
            load if profile is not StressWorkloadProfile.EXEC_HEAVY else None
        ),
        burst_size=(load if profile is StressWorkloadProfile.BURST else None),
        worker_count=(
            load if profile is StressWorkloadProfile.EXEC_HEAVY else None
        ),
        execs_per_worker=(
            8 if profile is StressWorkloadProfile.EXEC_HEAVY else None
        ),
        ring_capacity_bytes=(1 << 16) if weak else (1 << 22),
        drain_interval_microseconds=100_000 if weak else 1_000,
        run_ordinals=(1, 2, 3),
        experimental_repeats=(1, 2, 3),
        trace_dispositions=dispositions,
        ring_reservation_failures=(1, 1, 1) if incomplete else (0, 0, 0),
        workload_durations_nanoseconds=(1, 1, 1),
        peak_event_counts=(PeakEventCounts(1, 1, 1),) * 3,
    )


def phase_a_report(
    *,
    burst_first_loss: int | None = 256,
    exec_first_loss: int | None = 16,
    strong_lowest_loss: bool = False,
) -> ProcessSensorScreeningAnalysisReport:
    groups = []
    for weak in (True, False):
        groups.append(
            group(
                profile=StressWorkloadProfile.SEQUENTIAL,
                load=2_048,
                weak=weak,
                incomplete=weak,
            )
        )
    for load in (16, 64, 256, 1_024):
        for weak in (True, False):
            groups.append(
                group(
                    profile=StressWorkloadProfile.BURST,
                    load=load,
                    weak=weak,
                    incomplete=(
                        (weak and burst_first_loss is not None and load >= burst_first_loss)
                        or (not weak and strong_lowest_loss and load == 16)
                    ),
                )
            )
    for load in (4, 16, 64, 256):
        for weak in (True, False):
            groups.append(
                group(
                    profile=StressWorkloadProfile.EXEC_HEAVY,
                    load=load,
                    weak=weak,
                    incomplete=(
                        weak and exec_first_loss is not None and load >= exec_first_loss
                    ),
                )
            )
    return ProcessSensorScreeningAnalysisReport(
        campaign_id="phase-a-source",
        campaign_plan_sha256="b" * 64,
        screening_outcome_sha256="c" * 64,
        runs=(),
        groups=tuple(groups),
    )


def configuration(entry) -> tuple[int, int]:
    return (
        entry.cell.ring_capacity_bytes,
        entry.cell.drain_interval_microseconds,
    )


def test_phase_b_selection_and_plan_are_source_bound_and_complete() -> None:
    design = build_process_sensor_boundary_campaign(
        analysis=phase_a_report(),
        source_analysis_sha256=SOURCE_ANALYSIS_SHA256,
        campaign_id="white-lion-boundary-001",
        created_at_utc=CREATED,
    )

    assert design.selection == ProcessSensorBoundarySelection(
        campaign_id="white-lion-boundary-001",
        source_campaign_id="phase-a-source",
        source_analysis_sha256=SOURCE_ANALYSIS_SHA256,
        selection_policy=PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01,
        burst_operation_counts=(64, 256),
        exec_heavy_worker_counts=(4, 16),
        execs_per_worker=8,
        campaign_plan_sha256=calibration_campaign_plan_sha256(design.plan),
    )
    assert len(design.plan.entries) == 180
    assert all(
        entry.cell.stage is CalibrationStage.BOUNDARY
        for entry in design.plan.entries
    )
    assert tuple(entry.ordinal for entry in design.plan.entries) == tuple(
        range(1, 181)
    )
    assert len({entry.run_id for entry in design.plan.entries}) == 180

    workloads = []
    for entry in design.plan.entries:
        workload = entry.cell.workload
        identity = (
            workload.profile,
            workload.operation_count,
            workload.burst_size,
            workload.worker_count,
            workload.execs_per_worker,
        )
        if identity not in workloads:
            workloads.append(identity)
    assert workloads == [
        (StressWorkloadProfile.SEQUENTIAL, 2_048, None, None, None),
        (StressWorkloadProfile.BURST, 64, 64, None, None),
        (StressWorkloadProfile.BURST, 256, 256, None, None),
        (StressWorkloadProfile.EXEC_HEAVY, None, None, 4, 8),
        (StressWorkloadProfile.EXEC_HEAVY, None, None, 16, 8),
    ]
    assert {
        configuration(entry) for entry in design.plan.entries
    } == {(ring, drain) for ring in RINGS for drain in DRAINS}


def test_each_workload_rotates_configuration_order_across_repetitions() -> None:
    design = build_process_sensor_boundary_campaign(
        analysis=phase_a_report(),
        source_analysis_sha256=SOURCE_ANALYSIS_SHA256,
        campaign_id="white-lion-boundary-rotation",
        created_at_utc=CREATED,
    )
    base = tuple((ring, drain) for ring in RINGS for drain in DRAINS)
    expected = (base, base[4:] + base[:4], base[8:] + base[:8])

    for workload_index in range(5):
        block = design.plan.entries[workload_index * 36 : (workload_index + 1) * 36]
        assert tuple(entry.experimental_repeat for entry in block) == (
            (1,) * 12 + (2,) * 12 + (3,) * 12
        )
        assert tuple(configuration(entry) for entry in block[:12]) == expected[0]
        assert tuple(configuration(entry) for entry in block[12:24]) == expected[1]
        assert tuple(configuration(entry) for entry in block[24:]) == expected[2]


@pytest.mark.parametrize(
    ("report", "message"),
    (
        (phase_a_report(burst_first_loss=None), "burst.*does not bracket"),
        (phase_a_report(exec_first_loss=4), "exec-heavy.*preceding"),
        (phase_a_report(strong_lowest_loss=True), "strong.*lowest"),
    ),
)
def test_phase_b_is_not_generated_when_phase_a_does_not_bracket(
    report: ProcessSensorScreeningAnalysisReport, message: str
) -> None:
    with pytest.raises(ProcessSensorBoundaryCampaignError, match=message):
        build_process_sensor_boundary_campaign(
            analysis=report,
            source_analysis_sha256=SOURCE_ANALYSIS_SHA256,
            campaign_id="white-lion-boundary-invalid",
            created_at_utc=CREATED,
        )


def test_boundary_selection_json_is_canonical_round_trippable_and_no_overwrite(
    tmp_path: Path,
) -> None:
    design = build_process_sensor_boundary_campaign(
        analysis=phase_a_report(),
        source_analysis_sha256=SOURCE_ANALYSIS_SHA256,
        campaign_id="white-lion-boundary-storage",
        created_at_utc=CREATED,
    )
    destination = tmp_path / "boundary-selection.json"

    write_boundary_selection(destination, design.selection)

    assert read_boundary_selection(destination) == design.selection
    assert destination.read_bytes().endswith(b"\n")
    assert len(boundary_selection_sha256(design.selection)) == 64
    with pytest.raises(FileExistsError):
        write_boundary_selection(destination, design.selection)


def test_cli_atomically_writes_source_bound_selection_and_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "phase-a.json"
    source.write_bytes(b'{"test":"source"}\n')
    output = tmp_path / "phase-b-design"
    monkeypatch.setattr(
        "src.ambit.process_sensor_boundary_campaign_cli."
        "read_process_screening_analysis",
        lambda path: phase_a_report(),
    )

    assert main(
        [
            str(source),
            str(output),
            "--campaign-id",
            "white-lion-boundary-cli",
            "--created-at-utc",
            "2026-10-03T21:00:00Z",
        ]
    ) == 0

    selection = read_boundary_selection(output / "boundary-selection.json")
    plan = read_calibration_campaign_plan(output / "campaign-plan.json")
    assert selection.source_analysis_sha256 == sha256_file(source)
    assert selection.campaign_plan_sha256 == calibration_campaign_plan_sha256(plan)
    assert len(plan.entries) == 180
    assert capsys.readouterr().out == (
        "campaign=white-lion-boundary-cli runs=180 "
        "burst=64,256 exec-heavy=4,16 execs-per-worker=8\n"
    )
    with pytest.raises(FileExistsError):
        main(
            [
                str(source),
                str(output),
                "--campaign-id",
                "white-lion-boundary-cli",
                "--created-at-utc",
                "2026-10-03T21:00:00Z",
            ]
        )
