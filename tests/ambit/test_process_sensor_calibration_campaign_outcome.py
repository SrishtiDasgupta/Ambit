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
    CalibrationTraceDisposition,
)
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignRunIndexEntry,
    CalibrationCampaignTermination,
    ProcessSensorCalibrationCampaignOutcome,
    ProcessSensorCalibrationCampaignValidationError,
)
from src.ambit.process_sensor_calibration_campaign_validation import (
    validate_calibration_campaign_artifacts,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    read_calibration_campaign_outcome,
    write_calibration_campaign_outcome,
)


CREATED = datetime(2026, 10, 3, 14, 0, tzinfo=timezone.utc)
COMPLETED = datetime(2026, 10, 3, 14, 5, tzinfo=timezone.utc)
SHA_A = "a" * 64
SHA_B = "b" * 64


def plan():
    complete = build_functional_candidate_campaign(
        campaign_id="white-lion-functional-001",
        created_at_utc=CREATED,
    )
    return replace(complete, entries=complete.entries[:3])


def indexed_run(
    ordinal: int,
    run_id: str,
    disposition: CalibrationTraceDisposition = CalibrationTraceDisposition.CLEAN,
) -> CalibrationCampaignRunIndexEntry:
    return CalibrationCampaignRunIndexEntry(
        ordinal=ordinal,
        run_id=run_id,
        relative_path=f"runs/{run_id}",
        trace_disposition=disposition,
        run_outcome_sha256=SHA_A,
        calibration_validation_sha256=SHA_B,
    )


def completed_outcome() -> ProcessSensorCalibrationCampaignOutcome:
    selected = plan()
    return ProcessSensorCalibrationCampaignOutcome(
        campaign_id=selected.campaign_id,
        campaign_plan_sha256=calibration_campaign_plan_sha256(selected),
        completed_at_utc=COMPLETED,
        termination=CalibrationCampaignTermination.COMPLETED,
        planned_runs=3,
        attempted_runs=3,
        clean_runs=3,
        stopping_run_id=None,
        runs=tuple(
            indexed_run(entry.ordinal, entry.run_id)
            for entry in selected.entries
        ),
    )


def stopped_outcome() -> ProcessSensorCalibrationCampaignOutcome:
    selected = plan()
    first, second = selected.entries[:2]
    return ProcessSensorCalibrationCampaignOutcome(
        campaign_id=selected.campaign_id,
        campaign_plan_sha256=calibration_campaign_plan_sha256(selected),
        completed_at_utc=COMPLETED,
        termination=CalibrationCampaignTermination.STOPPED_NON_CLEAN,
        planned_runs=3,
        attempted_runs=2,
        clean_runs=1,
        stopping_run_id=second.run_id,
        runs=(
            indexed_run(first.ordinal, first.run_id),
            indexed_run(
                second.ordinal,
                second.run_id,
                CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            ),
        ),
    )


def test_completed_outcome_accounts_for_every_clean_planned_run() -> None:
    expected = completed_outcome()

    assert expected.termination is CalibrationCampaignTermination.COMPLETED
    assert expected.planned_runs == expected.attempted_runs == expected.clean_runs == 3
    assert expected.stopping_run_id is None
    assert all(
        item.trace_disposition is CalibrationTraceDisposition.CLEAN
        for item in expected.runs
    )
    validate_calibration_campaign_artifacts(plan(), expected)


def test_stopped_outcome_indexes_the_first_non_clean_run() -> None:
    expected = stopped_outcome()

    assert expected.termination is CalibrationCampaignTermination.STOPPED_NON_CLEAN
    assert expected.planned_runs == 3
    assert expected.attempted_runs == 2
    assert expected.clean_runs == 1
    assert expected.stopping_run_id == expected.runs[-1].run_id
    assert expected.runs[-1].trace_disposition is not CalibrationTraceDisposition.CLEAN
    validate_calibration_campaign_artifacts(plan(), expected)


@pytest.mark.parametrize(
    "changed",
    (
        {"attempted_runs": 2},
        {"clean_runs": 2},
        {"stopping_run_id": "unexpected"},
        {
            "runs": (
                indexed_run(1, plan().entries[0].run_id),
                indexed_run(3, plan().entries[2].run_id),
                indexed_run(2, plan().entries[1].run_id),
            )
        },
    ),
)
def test_completed_outcome_rejects_inconsistent_accounting(
    changed: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
        replace(completed_outcome(), **changed)


@pytest.mark.parametrize(
    "changed",
    (
        {"clean_runs": 2},
        {"stopping_run_id": None},
        {"stopping_run_id": plan().entries[0].run_id},
        {
            "runs": tuple(
                indexed_run(entry.ordinal, entry.run_id)
                for entry in plan().entries[:2]
            )
        },
    ),
)
def test_stopped_outcome_rejects_inconsistent_accounting(
    changed: dict[str, object],
) -> None:
    with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
        replace(stopped_outcome(), **changed)


def test_run_index_requires_exact_safe_relative_path_and_digests() -> None:
    entry = plan().entries[0]
    expected = indexed_run(entry.ordinal, entry.run_id)

    for changed in (
        {"relative_path": f"other/{entry.run_id}"},
        {"relative_path": "runs/../escape"},
        {"run_outcome_sha256": "A" * 64},
        {"calibration_validation_sha256": "short"},
    ):
        with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
            replace(expected, **changed)


def test_cross_artifact_validation_rejects_plan_or_index_mismatch() -> None:
    expected = completed_outcome()

    for changed in (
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
    ):
        with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
            validate_calibration_campaign_artifacts(plan(), changed)


def test_campaign_outcome_json_round_trip_is_canonical_and_no_overwrite(
    tmp_path: Path,
) -> None:
    expected = stopped_outcome()
    path = tmp_path / "campaign-outcome.json"

    write_calibration_campaign_outcome(path, expected)

    assert read_calibration_campaign_outcome(path) == expected
    assert path.read_bytes().endswith(b"\n")
    assert json.loads(path.read_text(encoding="utf-8"))["stopping_run_id"] == (
        expected.stopping_run_id
    )
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_calibration_campaign_outcome(path, expected)
    assert path.read_bytes() == original


def test_campaign_outcome_reader_rejects_unknown_fields(tmp_path: Path) -> None:
    path = tmp_path / "campaign-outcome.json"
    write_calibration_campaign_outcome(path, completed_outcome())
    value = json.loads(path.read_text(encoding="utf-8"))
    value["unexpected"] = True
    path.write_text(json.dumps(value), encoding="utf-8")

    with pytest.raises(ProcessSensorCalibrationCampaignValidationError):
        read_calibration_campaign_outcome(path)
