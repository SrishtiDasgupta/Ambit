from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_screening_sentinel_campaign,
)
from src.ambit.process_sensor_screening_analysis import (
    ProcessSensorScreeningAnalysisError,
    analyze_process_screening_campaign,
    read_process_screening_analysis,
    write_process_screening_analysis,
)
from src.ambit.process_sensor_screening_analysis_cli import main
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
from src.ambit.schemas.process_sensor_calibration_screening import (
    CalibrationScreeningTermination,
    ProcessSensorCalibrationScreeningOutcome,
)
from src.ambit.schemas.process_sensor_records import (
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
    write_calibration_result,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    write_calibration_campaign_plan,
)
from src.ambit.storage.json_process_sensor_calibration_screening import (
    write_calibration_screening_outcome,
)
from src.ambit.storage.json_run_artifacts import sha256_file
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)


CREATED = datetime(2026, 10, 3, 20, 0, tzinfo=timezone.utc)


def make_campaign(root: Path) -> Path:
    full = build_screening_sentinel_campaign(
        campaign_id="screening-analysis-001",
        created_at_utc=CREATED,
    )
    plan = replace(full, entries=full.entries[:6])
    campaign = root / plan.campaign_id
    runs = campaign / "runs"
    runs.mkdir(parents=True)
    write_calibration_campaign_plan(campaign / "campaign-plan.json", plan)

    indexed = []
    for entry in plan.entries:
        disposition = (
            CalibrationTraceDisposition.DETECTED_INCOMPLETE
            if entry.cell.ring_capacity_bytes == 65_536
            else CalibrationTraceDisposition.CLEAN
        )
        run = runs / entry.run_id
        (run / "derived").mkdir(parents=True)
        (run / "raw").mkdir()
        (run / "run-outcome.json").write_text("{}\n", encoding="utf-8")
        clean = disposition is CalibrationTraceDisposition.CLEAN
        result = ProcessSensorCalibrationResult(
            run_id=entry.run_id,
            calibration_cell_sha256=calibration_cell_sha256(entry.cell),
            workload_completed=True,
            trace_disposition=disposition,
            observed_events=(
                entry.cell.expected_events
                if clean
                else ProcessEventCounts(2_000, 2_000, 2_000)
            ),
            event_span_nanoseconds=2_000_000_000,
            peak_event_counts=PeakEventCounts(10, 100, 1_000),
            failures=(
                () if clean else (CalibrationFailure.RING_RESERVATION_LOSS,)
            ),
        )
        validation = run / "derived/calibration-validation.json"
        write_calibration_result(validation, result)
        expected_total = entry.cell.expected_events.total
        written = expected_total if clean else 6_000
        health = ProcessSensorHealth(
            sensor_instance_id=f"sensor:{entry.ordinal}",
            status=(ProcessSensorStatus.STOPPED if clean else ProcessSensorStatus.FAILED),
            boot_ns=10,
            kernel_events_observed=expected_total,
            ring_events_submitted=written,
            ring_reservation_failures=expected_total - written,
            userspace_events_received=written,
            abi_records_rejected=0,
            events_written=written,
            userspace_write_failures=0,
            error_code=None if clean else "ring-reservation-loss",
        )
        (run / "raw/process.jsonl").write_bytes(
            encode_process_sensor_record(health)
        )
        (run / "raw/workload.json").write_text(
            json.dumps(
                {
                    "started_monotonic_ns": 1_000_000_000,
                    "finished_monotonic_ns": 4_000_000_000,
                    "status": "completed",
                    "expected_total_events": expected_total,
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

    outcome = ProcessSensorCalibrationScreeningOutcome(
        campaign_id=plan.campaign_id,
        campaign_plan_sha256=calibration_campaign_plan_sha256(plan),
        completed_at_utc=CREATED,
        termination=CalibrationScreeningTermination.COMPLETED,
        planned_runs=6,
        attempted_runs=6,
        clean_runs=3,
        detected_incomplete_runs=3,
        unqualified_runs=0,
        stopping_run_id=None,
        runs=tuple(indexed),
    )
    write_calibration_screening_outcome(
        campaign / "screening-outcome.json", outcome
    )
    return campaign


def test_analysis_preserves_individual_runs_and_groups_repetitions(
    tmp_path: Path,
) -> None:
    campaign = make_campaign(tmp_path)

    report = analyze_process_screening_campaign(campaign)

    assert report.campaign_id == "screening-analysis-001"
    assert report.campaign_plan_sha256 == sha256_file(
        campaign / "campaign-plan.json"
    )
    assert report.screening_outcome_sha256 == sha256_file(
        campaign / "screening-outcome.json"
    )
    assert len(report.runs) == 6
    weak, strong = report.runs[:2]
    assert weak.experimental_repeat == strong.experimental_repeat == 1
    assert weak.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert weak.ring_reservation_failures == 145
    assert weak.kernel_events_observed == 6_145
    assert weak.ring_events_submitted == 6_000
    assert weak.userspace_events_received == 6_000
    assert weak.abi_records_rejected == 0
    assert weak.events_written == 6_000
    assert weak.userspace_write_failures == 0
    assert strong.trace_disposition is CalibrationTraceDisposition.CLEAN
    assert strong.ring_reservation_failures == 0
    assert weak.workload_duration_nanoseconds == 3_000_000_000
    assert weak.peak_event_counts == PeakEventCounts(10, 100, 1_000)
    assert len(report.groups) == 2
    assert report.groups[0].run_ordinals == (1, 4, 5)
    assert report.groups[0].experimental_repeats == (1, 2, 3)
    assert report.groups[0].ring_reservation_failures == (145, 145, 145)
    assert report.groups[1].run_ordinals == (2, 3, 6)
    assert report.groups[1].experimental_repeats == (1, 2, 3)
    assert report.groups[1].ring_reservation_failures == (0, 0, 0)


def test_analysis_output_is_canonical_no_overwrite_and_source_bound(
    tmp_path: Path,
) -> None:
    report = analyze_process_screening_campaign(make_campaign(tmp_path))
    destination = tmp_path / "derived" / "screening-analysis.json"
    destination.parent.mkdir()

    write_process_screening_analysis(destination, report)

    payload = json.loads(destination.read_text(encoding="utf-8"))
    assert payload["campaign_id"] == report.campaign_id
    assert len(payload["runs"]) == 6
    assert len(payload["groups"]) == 2
    assert destination.read_bytes().endswith(b"\n")
    assert read_process_screening_analysis(destination) == report
    with pytest.raises(FileExistsError):
        write_process_screening_analysis(destination, report)


def test_analysis_reader_rejects_unknown_fields(tmp_path: Path) -> None:
    report = analyze_process_screening_campaign(make_campaign(tmp_path))
    destination = tmp_path / "screening-analysis.json"
    write_process_screening_analysis(destination, report)
    value = json.loads(destination.read_text(encoding="utf-8"))
    value["not_in_v01"] = True
    destination.write_text(json.dumps(value) + "\n", encoding="utf-8")

    with pytest.raises(ProcessSensorScreeningAnalysisError):
        read_process_screening_analysis(destination)


def test_analysis_rejects_tampered_raw_health(tmp_path: Path) -> None:
    campaign = make_campaign(tmp_path)
    process = next((campaign / "runs").glob("*/raw/process.jsonl"))
    process.write_bytes(b"not-json\n")

    with pytest.raises(ProcessSensorScreeningAnalysisError):
        analyze_process_screening_campaign(campaign)


def test_cli_writes_external_report_and_prints_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    campaign = make_campaign(tmp_path)
    destination = tmp_path / "analysis" / "screening-analysis.json"
    destination.parent.mkdir()

    assert main([str(campaign), str(destination)]) == 0

    assert destination.is_file()
    assert capsys.readouterr().out == (
        "campaign=screening-analysis-001 runs=6 groups=2 "
        "clean=3 detected-incomplete=3 unqualified=0\n"
    )
