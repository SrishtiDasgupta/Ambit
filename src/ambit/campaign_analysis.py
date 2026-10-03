"""Reusable digest binding for read-only campaign analysis."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignRunIndexEntry,
)
from .storage.json_run_artifacts import sha256_file


class CampaignAnalysisError(ValueError):
    """Raised when campaign evidence cannot be safely analyzed."""


@dataclass(frozen=True)
class ResolvedCampaignRunArtifacts:
    """Verified paths and identities for one indexed campaign run."""

    ordinal: int
    run_id: str
    run_directory: Path
    run_outcome_path: Path
    calibration_validation_path: Path


@dataclass(frozen=True)
class ResolvedCampaignArtifacts:
    """Digest-bound source files and ordered run artifacts for one campaign."""

    campaign_id: str
    campaign_directory: Path
    campaign_plan_path: Path
    campaign_outcome_path: Path
    campaign_plan_sha256: str
    campaign_outcome_sha256: str
    runs: tuple[ResolvedCampaignRunArtifacts, ...]


def _inside(campaign: Path, path: Path, field: str) -> Path:
    resolved = path.resolve(strict=True)
    try:
        resolved.relative_to(campaign)
    except ValueError as exc:
        raise CampaignAnalysisError(
            f"{field} must resolve inside campaign directory"
        ) from exc
    if path.is_symlink() or not resolved.is_file():
        raise CampaignAnalysisError(f"{field} must be a regular non-symlink file")
    return resolved


def resolve_campaign_run_artifacts(
    *,
    campaign_directory: Path,
    campaign_id: str,
    campaign_plan_path: Path,
    campaign_outcome_path: Path,
    expected_campaign_plan_sha256: str,
    runs: tuple[CalibrationCampaignRunIndexEntry, ...],
) -> ResolvedCampaignArtifacts:
    """Verify immutable campaign sources and indexed run files by digest."""

    campaign = Path(campaign_directory).resolve(strict=True)
    if not campaign.is_dir() or campaign.is_symlink():
        raise CampaignAnalysisError(
            "campaign_directory must be a regular non-symlink directory"
        )
    if not isinstance(campaign_id, str) or not campaign_id:
        raise CampaignAnalysisError("campaign_id must be non-empty text")
    if not isinstance(runs, tuple) or any(
        not isinstance(item, CalibrationCampaignRunIndexEntry) for item in runs
    ):
        raise CampaignAnalysisError(
            "runs must be a tuple of CalibrationCampaignRunIndexEntry"
        )

    plan = _inside(campaign, Path(campaign_plan_path), "campaign_plan_path")
    outcome = _inside(
        campaign, Path(campaign_outcome_path), "campaign_outcome_path"
    )
    actual_plan_sha256 = sha256_file(plan)
    if actual_plan_sha256 != expected_campaign_plan_sha256:
        raise CampaignAnalysisError("campaign plan digest mismatch")

    resolved_runs: list[ResolvedCampaignRunArtifacts] = []
    for item in runs:
        run_directory = (campaign / item.relative_path).resolve(strict=True)
        try:
            run_directory.relative_to(campaign)
        except ValueError as exc:
            raise CampaignAnalysisError(
                "indexed run must resolve inside campaign directory"
            ) from exc
        if not run_directory.is_dir() or run_directory.is_symlink():
            raise CampaignAnalysisError(
                f"indexed run is not a regular directory: {item.run_id}"
            )
        run_outcome = _inside(
            campaign, run_directory / "run-outcome.json", "run_outcome_path"
        )
        validation = _inside(
            campaign,
            run_directory / "derived/calibration-validation.json",
            "calibration_validation_path",
        )
        if sha256_file(run_outcome) != item.run_outcome_sha256:
            raise CampaignAnalysisError(
                f"run outcome digest mismatch: {item.run_id}"
            )
        if sha256_file(validation) != item.calibration_validation_sha256:
            raise CampaignAnalysisError(
                f"calibration validation digest mismatch: {item.run_id}"
            )
        resolved_runs.append(
            ResolvedCampaignRunArtifacts(
                ordinal=item.ordinal,
                run_id=item.run_id,
                run_directory=run_directory,
                run_outcome_path=run_outcome,
                calibration_validation_path=validation,
            )
        )

    return ResolvedCampaignArtifacts(
        campaign_id=campaign_id,
        campaign_directory=campaign,
        campaign_plan_path=plan,
        campaign_outcome_path=outcome,
        campaign_plan_sha256=actual_plan_sha256,
        campaign_outcome_sha256=sha256_file(outcome),
        runs=tuple(resolved_runs),
    )
