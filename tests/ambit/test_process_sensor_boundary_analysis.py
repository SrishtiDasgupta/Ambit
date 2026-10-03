from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ambit.process_sensor_boundary_analysis import (
    ProcessSensorBoundaryAnalysisError,
    analyze_process_boundary_campaign,
    read_process_boundary_analysis,
    write_process_boundary_analysis,
)
from src.ambit.process_sensor_boundary_analysis_cli import main
from src.ambit.process_sensor_boundary_campaign import (
    build_process_sensor_boundary_campaign,
)
from src.ambit.schemas.process_sensor_boundary_outcome import (
    CalibrationBoundaryTermination,
    ProcessSensorCalibrationBoundaryOutcome,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationResult,
)
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignRunIndexEntry,
)
from src.ambit.schemas.process_sensor_records import (
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from src.ambit.storage.json_process_sensor_boundary import (
    boundary_selection_sha256,
    write_boundary_selection,
)
from src.ambit.storage.json_process_sensor_boundary_outcome import (
    write_boundary_outcome,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
    write_calibration_result,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    write_calibration_campaign_plan,
)
from src.ambit.storage.json_run_artifacts import sha256_file
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)
from tests.ambit.test_process_sensor_boundary_campaign import (
    CREATED,
    SOURCE_ANALYSIS_SHA256,
    phase_a_report,
)


def make_campaign(root: Path) -> Path:
    design = build_process_sensor_boundary_campaign(
        analysis=phase_a_report(),
        source_analysis_sha256=SOURCE_ANALYSIS_SHA256,
        campaign_id="boundary-analysis-001",
        created_at_utc=CREATED,
    )
    campaign = root / design.plan.campaign_id
    runs = campaign / "runs"
    runs.mkdir(parents=True)
    write_calibration_campaign_plan(campaign / "campaign-plan.json", design.plan)
    write_boundary_selection(campaign / "boundary-selection.json", design.selection)

    indexed = []
    incomplete_ordinal = next(
        entry.ordinal
        for entry in design.plan.entries
        if entry.cell.ring_capacity_bytes == 65_536
        and entry.cell.drain_interval_microseconds == 100_000
    )
    for entry in design.plan.entries:
        incomplete = entry.ordinal == incomplete_ordinal
        disposition = (
            CalibrationTraceDisposition.DETECTED_INCOMPLETE
            if incomplete
            else CalibrationTraceDisposition.CLEAN
        )
        run = runs / entry.run_id
        (run / "derived").mkdir(parents=True)
        (run / "raw").mkdir()
        (run / "run-outcome.json").write_text("{}\n", encoding="utf-8")
        expected = entry.cell.expected_events
        observed = (
            ProcessEventCounts(expected.fork - 1, expected.exec, expected.exit)
            if incomplete
            else expected
        )
        result = ProcessSensorCalibrationResult(
            run_id=entry.run_id,
            calibration_cell_sha256=calibration_cell_sha256(entry.cell),
            workload_completed=True,
            trace_disposition=disposition,
            observed_events=observed,
            event_span_nanoseconds=2_000_000 + entry.experimental_repeat,
            peak_event_counts=PeakEventCounts(1, 2, 3),
            failures=(
                (CalibrationFailure.RING_RESERVATION_LOSS,)
                if incomplete
                else ()
            ),
        )
        validation = run / "derived/calibration-validation.json"
        write_calibration_result(validation, result)
        submitted = expected.total - (1 if incomplete else 0)
        health = ProcessSensorHealth(
            sensor_instance_id=f"sensor:{entry.ordinal}",
            status=(
                ProcessSensorStatus.FAILED
                if incomplete
                else ProcessSensorStatus.STOPPED
            ),
            boot_ns=10,
            kernel_events_observed=expected.total,
            ring_events_submitted=submitted,
            ring_reservation_failures=1 if incomplete else 0,
            userspace_events_received=submitted,
            abi_records_rejected=0,
            events_written=submitted,
            userspace_write_failures=0,
            error_code="ring-reservation-loss" if incomplete else None,
        )
        (run / "raw/process.jsonl").write_bytes(
            encode_process_sensor_record(health)
        )
        (run / "raw/workload.json").write_text(
            json.dumps(
                {
                    "started_monotonic_ns": 1_000_000_000,
                    "finished_monotonic_ns": (
                        1_003_000_000 + entry.experimental_repeat
                    ),
                    "status": "completed",
                    "expected_total_events": expected.total,
                },
                separators=(",", ":"),
            )
            + "\n",
            encoding="utf-8",
        )
        indexed.append(
            CalibrationCampaignRunIndexEntry(
                ordinal=entry.ordinal,
                run_id=entry.run_id,
                relative_path=f"runs/{entry.run_id}",
                trace_disposition=disposition,
                run_outcome_sha256=sha256_file(run / "run-outcome.json"),
                calibration_validation_sha256=sha256_file(validation),
            )
        )

    outcome = ProcessSensorCalibrationBoundaryOutcome(
        campaign_id=design.plan.campaign_id,
        boundary_selection_sha256=boundary_selection_sha256(design.selection),
        campaign_plan_sha256=calibration_campaign_plan_sha256(design.plan),
        completed_at_utc=CREATED,
        termination=CalibrationBoundaryTermination.COMPLETED,
        planned_runs=180,
        attempted_runs=180,
        clean_runs=179,
        detected_incomplete_runs=1,
        unqualified_runs=0,
        stopping_run_id=None,
        runs=tuple(indexed),
    )
    write_boundary_outcome(campaign / "boundary-outcome.json", outcome)
    return campaign


def test_analysis_preserves_runs_builds_matrix_and_selects_by_frozen_rule(
    tmp_path: Path,
) -> None:
    campaign = make_campaign(tmp_path)

    report = analyze_process_boundary_campaign(campaign)

    assert len(report.runs) == 180
    assert len(report.workload_groups) == 60
    assert len(report.setting_qualifications) == 12
    weak = next(
        item
        for item in report.setting_qualifications
        if item.ring_capacity_bytes == 65_536
        and item.drain_interval_microseconds == 100_000
    )
    assert weak.clean_runs == 14
    assert weak.detected_incomplete_runs == 1
    assert not weak.qualified
    assert report.selected_setting is not None
    assert report.selected_setting.ring_capacity_bytes == 262_144
    assert report.selected_setting.drain_interval_microseconds == 100_000
    incomplete = next(
        row
        for row in report.runs
        if row.trace_disposition
        is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    )
    assert incomplete.kernel_events_observed - incomplete.events_written == 1
    group = next(
        item for item in report.workload_groups
        if incomplete.ordinal in item.run_ordinals
    )
    assert group.clean_count == 2
    assert group.detected_incomplete_count == 1
    assert group.ring_reservation_failures == (1, 0, 0)
    assert group.workload_duration_range_nanoseconds == (3_000_001, 3_000_003)
    assert group.workload_duration_median_nanoseconds == 3_000_002


def test_analysis_is_canonical_no_overwrite_and_source_bound(tmp_path: Path) -> None:
    campaign = make_campaign(tmp_path)
    report = analyze_process_boundary_campaign(campaign)
    destination = tmp_path / "derived" / "phase-b.json"
    destination.parent.mkdir()

    write_process_boundary_analysis(destination, report)

    assert destination.read_bytes().endswith(b"\n")
    assert read_process_boundary_analysis(destination) == report
    assert report.campaign_plan_sha256 == sha256_file(
        campaign / "campaign-plan.json"
    )
    assert report.boundary_selection_sha256 == sha256_file(
        campaign / "boundary-selection.json"
    )
    assert report.boundary_outcome_sha256 == sha256_file(
        campaign / "boundary-outcome.json"
    )
    with pytest.raises(FileExistsError):
        write_process_boundary_analysis(destination, report)


def test_reader_rejects_a_tampered_qualification(tmp_path: Path) -> None:
    report = analyze_process_boundary_campaign(make_campaign(tmp_path))
    destination = tmp_path / "phase-b.json"
    write_process_boundary_analysis(destination, report)
    value = json.loads(destination.read_text(encoding="utf-8"))
    value["setting_qualifications"][0]["qualified"] = False
    destination.write_text(json.dumps(value) + "\n", encoding="utf-8")

    with pytest.raises(ProcessSensorBoundaryAnalysisError):
        read_process_boundary_analysis(destination)


def test_cli_writes_external_report_and_prints_qualification(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    campaign = make_campaign(tmp_path)
    destination = tmp_path / "analysis" / "phase-b.json"
    destination.parent.mkdir()

    assert main([str(campaign), str(destination)]) == 0

    assert destination.is_file()
    assert capsys.readouterr().out == (
        "campaign=boundary-analysis-001 runs=180 workload-groups=60 "
        "qualified-settings=11 selected=262144/100000us\n"
    )
