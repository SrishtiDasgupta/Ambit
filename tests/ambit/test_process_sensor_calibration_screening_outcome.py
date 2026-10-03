from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_screening_sentinel_campaign,
)
from src.ambit.process_sensor_calibration_screening_validation import (
    validate_calibration_screening_artifacts,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationStage,
    CalibrationTraceDisposition,
)
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignRunIndexEntry,
)
from src.ambit.schemas.process_sensor_calibration_screening import (
    CalibrationScreeningTermination,
    ProcessSensorCalibrationScreeningOutcome,
    ProcessSensorCalibrationScreeningValidationError,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
)
from src.ambit.storage.json_process_sensor_calibration_screening import (
    read_calibration_screening_outcome,
    write_calibration_screening_outcome,
)


CREATED = datetime(2026, 10, 3, 20, 0, tzinfo=timezone.utc)
COMPLETED = CREATED + timedelta(minutes=5)
SHA_A = "a" * 64
SHA_B = "b" * 64


def plan():
    complete = build_screening_sentinel_campaign(
        campaign_id="white-lion-screening-sentinel-001",
        created_at_utc=CREATED,
    )
    return replace(complete, entries=complete.entries[:4])


def indexed_run(
    ordinal: int,
    run_id: str,
    disposition: CalibrationTraceDisposition,
) -> CalibrationCampaignRunIndexEntry:
    return CalibrationCampaignRunIndexEntry(
        ordinal=ordinal,
        run_id=run_id,
        relative_path=f"runs/{run_id}",
        trace_disposition=disposition,
        run_outcome_sha256=SHA_A,
        calibration_validation_sha256=SHA_B,
    )


def completed_outcome() -> ProcessSensorCalibrationScreeningOutcome:
    selected = plan()
    dispositions = (
        CalibrationTraceDisposition.CLEAN,
        CalibrationTraceDisposition.DETECTED_INCOMPLETE,
        CalibrationTraceDisposition.CLEAN,
        CalibrationTraceDisposition.DETECTED_INCOMPLETE,
    )
    return ProcessSensorCalibrationScreeningOutcome(
        campaign_id=selected.campaign_id,
        campaign_plan_sha256=calibration_campaign_plan_sha256(selected),
        completed_at_utc=COMPLETED,
        termination=CalibrationScreeningTermination.COMPLETED,
        planned_runs=4,
        attempted_runs=4,
        clean_runs=2,
        detected_incomplete_runs=2,
        unqualified_runs=0,
        stopping_run_id=None,
        runs=tuple(
            indexed_run(entry.ordinal, entry.run_id, disposition)
            for entry, disposition in zip(selected.entries, dispositions)
        ),
    )


def stopped_outcome() -> ProcessSensorCalibrationScreeningOutcome:
    selected = plan()
    dispositions = (
        CalibrationTraceDisposition.CLEAN,
        CalibrationTraceDisposition.DETECTED_INCOMPLETE,
        CalibrationTraceDisposition.UNQUALIFIED,
    )
    return ProcessSensorCalibrationScreeningOutcome(
        campaign_id=selected.campaign_id,
        campaign_plan_sha256=calibration_campaign_plan_sha256(selected),
        completed_at_utc=COMPLETED,
        termination=CalibrationScreeningTermination.STOPPED_UNQUALIFIED,
        planned_runs=4,
        attempted_runs=3,
        clean_runs=1,
        detected_incomplete_runs=1,
        unqualified_runs=1,
        stopping_run_id=selected.entries[2].run_id,
        runs=tuple(
            indexed_run(entry.ordinal, entry.run_id, disposition)
            for entry, disposition in zip(selected.entries, dispositions)
        ),
    )


def test_completed_screening_accepts_clean_and_detected_incomplete_runs() -> None:
    expected = completed_outcome()

    assert expected.termination is CalibrationScreeningTermination.COMPLETED
    assert expected.attempted_runs == expected.planned_runs == 4
    assert expected.clean_runs == expected.detected_incomplete_runs == 2
    assert expected.unqualified_runs == 0
    assert expected.stopping_run_id is None
    validate_calibration_screening_artifacts(plan(), expected)


def test_screening_stops_only_at_the_first_unqualified_run() -> None:
    expected = stopped_outcome()

    assert expected.termination is CalibrationScreeningTermination.STOPPED_UNQUALIFIED
    assert expected.attempted_runs == 3
    assert expected.runs[1].trace_disposition is (
        CalibrationTraceDisposition.DETECTED_INCOMPLETE
    )
    assert expected.runs[-1].trace_disposition is (
        CalibrationTraceDisposition.UNQUALIFIED
    )
    validate_calibration_screening_artifacts(plan(), expected)


@pytest.mark.parametrize(
    "changed",
    (
        {"attempted_runs": 3},
        {"clean_runs": 3},
        {"detected_incomplete_runs": 1},
        {"unqualified_runs": 1},
        {"stopping_run_id": "unexpected"},
        {
            "runs": (
                indexed_run(
                    1,
                    plan().entries[0].run_id,
                    CalibrationTraceDisposition.UNQUALIFIED,
                ),
                *completed_outcome().runs[1:],
            )
        },
    ),
)
def test_completed_screening_rejects_inconsistent_accounting(
    changed: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationScreeningValidationError):
        replace(completed_outcome(), **changed)


@pytest.mark.parametrize(
    "changed",
    (
        {"clean_runs": 2},
        {"detected_incomplete_runs": 0},
        {"unqualified_runs": 0},
        {"stopping_run_id": None},
        {"stopping_run_id": plan().entries[0].run_id},
        {
            "runs": (
                stopped_outcome().runs[0],
                replace(
                    stopped_outcome().runs[1],
                    trace_disposition=CalibrationTraceDisposition.UNQUALIFIED,
                ),
                stopped_outcome().runs[2],
            )
        },
    ),
)
def test_stopped_screening_rejects_inconsistent_accounting(
    changed: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationScreeningValidationError):
        replace(stopped_outcome(), **changed)


def test_screening_cross_validation_rejects_plan_or_index_mismatch() -> None:
    expected = completed_outcome()

    changed_values = (
        replace(expected, campaign_plan_sha256="c" * 64),
        replace(
            expected,
            runs=(
                replace(
                    expected.runs[0],
                    run_id="wrong-run",
                    relative_path="runs/wrong-run",
                ),
                *expected.runs[1:],
            ),
        ),
        replace(expected, completed_at_utc=CREATED - timedelta(microseconds=1)),
    )
    for changed in changed_values:
        with pytest.raises(ProcessSensorCalibrationScreeningValidationError):
            validate_calibration_screening_artifacts(plan(), changed)


def test_screening_cross_validation_rejects_non_screening_plan() -> None:
    selected = plan()
    wrong_entry = replace(
        selected.entries[0],
        cell=replace(selected.entries[0].cell, stage=CalibrationStage.CORRECTNESS),
    )
    wrong_plan = replace(
        selected,
        entries=(wrong_entry, *selected.entries[1:]),
    )

    with pytest.raises(
        ProcessSensorCalibrationScreeningValidationError,
        match="screening stage",
    ):
        validate_calibration_screening_artifacts(wrong_plan, completed_outcome())


def test_screening_outcome_json_is_canonical_strict_and_no_overwrite(
    tmp_path: Path,
) -> None:
    expected = stopped_outcome()
    path = tmp_path / "screening-outcome.json"

    write_calibration_screening_outcome(path, expected)

    assert read_calibration_screening_outcome(path) == expected
    assert path.read_bytes().endswith(b"\n")
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_calibration_screening_outcome(path, expected)
    assert path.read_bytes() == original

    value = json.loads(path.read_text(encoding="utf-8"))
    value["unexpected"] = True
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ProcessSensorCalibrationScreeningValidationError):
        read_calibration_screening_outcome(path)
