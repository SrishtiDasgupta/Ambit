from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.campaign_analysis import (
    CampaignAnalysisError,
    resolve_campaign_run_artifacts,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationTraceDisposition,
)
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignRunIndexEntry,
)
from src.ambit.storage.json_run_artifacts import sha256_file


def indexed(run: Path, ordinal: int) -> CalibrationCampaignRunIndexEntry:
    run_id = run.name
    return CalibrationCampaignRunIndexEntry(
        ordinal=ordinal,
        run_id=run_id,
        relative_path=f"runs/{run_id}",
        trace_disposition=CalibrationTraceDisposition.CLEAN,
        run_outcome_sha256=sha256_file(run / "run-outcome.json"),
        calibration_validation_sha256=sha256_file(
            run / "derived/calibration-validation.json"
        ),
    )


def campaign_files(root: Path):
    campaign = root / "campaign-001"
    (campaign / "runs").mkdir(parents=True)
    plan = campaign / "campaign-plan.json"
    outcome = campaign / "screening-outcome.json"
    plan.write_bytes(b'{"plan":1}\n')
    outcome.write_bytes(b'{"outcome":1}\n')
    entries = []
    for ordinal in (1, 2):
        run = campaign / "runs" / f"run-{ordinal:03d}"
        (run / "derived").mkdir(parents=True)
        (run / "run-outcome.json").write_bytes(f"outcome-{ordinal}\n".encode())
        (run / "derived/calibration-validation.json").write_bytes(
            f"validation-{ordinal}\n".encode()
        )
        entries.append(indexed(run, ordinal))
    return campaign, plan, outcome, tuple(entries)


def test_resolver_binds_source_and_run_files_by_digest(tmp_path: Path) -> None:
    campaign, plan, outcome, entries = campaign_files(tmp_path)

    resolved = resolve_campaign_run_artifacts(
        campaign_directory=campaign,
        campaign_id="campaign-001",
        campaign_plan_path=plan,
        campaign_outcome_path=outcome,
        expected_campaign_plan_sha256=sha256_file(plan),
        runs=entries,
    )

    assert resolved.campaign_id == "campaign-001"
    assert resolved.campaign_directory == campaign
    assert resolved.campaign_plan_sha256 == sha256_file(plan)
    assert resolved.campaign_outcome_sha256 == sha256_file(outcome)
    assert [item.ordinal for item in resolved.runs] == [1, 2]
    assert [item.run_id for item in resolved.runs] == ["run-001", "run-002"]
    assert all(item.run_directory.is_dir() for item in resolved.runs)


@pytest.mark.parametrize(
    "tamper",
    ("plan", "run-outcome", "validation"),
)
def test_resolver_rejects_digest_mismatch(tmp_path: Path, tamper: str) -> None:
    campaign, plan, outcome, entries = campaign_files(tmp_path)
    expected_plan = sha256_file(plan)
    if tamper == "plan":
        plan.write_bytes(b"changed\n")
    elif tamper == "run-outcome":
        (campaign / entries[0].relative_path / "run-outcome.json").write_bytes(
            b"changed\n"
        )
    else:
        (
            campaign
            / entries[0].relative_path
            / "derived/calibration-validation.json"
        ).write_bytes(b"changed\n")

    with pytest.raises(CampaignAnalysisError, match="digest"):
        resolve_campaign_run_artifacts(
            campaign_directory=campaign,
            campaign_id="campaign-001",
            campaign_plan_path=plan,
            campaign_outcome_path=outcome,
            expected_campaign_plan_sha256=expected_plan,
            runs=entries,
        )


def test_resolver_rejects_paths_outside_the_campaign(tmp_path: Path) -> None:
    campaign, plan, outcome, entries = campaign_files(tmp_path)
    outside = tmp_path / "outside.json"
    outside.write_bytes(b"outside\n")

    with pytest.raises(CampaignAnalysisError, match="inside campaign"):
        resolve_campaign_run_artifacts(
            campaign_directory=campaign,
            campaign_id="campaign-001",
            campaign_plan_path=outside,
            campaign_outcome_path=outcome,
            expected_campaign_plan_sha256=sha256_file(outside),
            runs=entries,
        )
