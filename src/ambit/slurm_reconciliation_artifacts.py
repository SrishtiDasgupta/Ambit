"""Verify persisted Slurm artifacts before pure reconciliation."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

from .schemas.slurm_normalization_report import (
    SlurmNormalizationDisposition,
    SlurmNormalizationReport,
)
from .schemas.slurm_normalized_snapshot import SlurmNormalizedSnapshot
from .schemas.slurm_reconciliation import (
    SlurmFinalJobEmptyEvidence,
    SlurmFinalJobUnusableEvidence,
    SlurmReconciliationResult,
)
from .schemas.slurm_reconciliation_artifacts import (
    SlurmReconciliationArtifactReference,
    SlurmReconciliationArtifacts,
)
from .schemas.slurm_snapshot import (
    SlurmCommandStatus,
    SlurmPayloadDisposition,
    SlurmSnapshotKind,
    SlurmSnapshotResult,
)
from .slurm_snapshot_reconciler import reconcile_slurm_snapshots
from .storage.json_run_artifacts import sha256_file
from .storage.json_slurm_normalization import (
    read_slurm_normalization_report,
    read_slurm_normalized_snapshot,
)
from .storage.json_slurm_snapshot import read_slurm_snapshot_result


class SlurmReconciliationArtifactFailure(str, enum.Enum):
    UNSEALED = "unsealed"
    INTEGRITY = "integrity"
    IDENTITY = "identity"
    MALFORMED = "malformed"


class SlurmReconciliationArtifactError(ValueError):
    """Reject artifact inputs without manufacturing reconciliation facts."""

    def __init__(
        self, failure: SlurmReconciliationArtifactFailure, message: str
    ) -> None:
        super().__init__(message)
        self.failure = failure


def _reject(failure: SlurmReconciliationArtifactFailure, message: str) -> None:
    raise SlurmReconciliationArtifactError(failure, message)


@dataclass(frozen=True)
class _LoadedPair:
    reference: SlurmReconciliationArtifactReference
    observation: SlurmNormalizedSnapshot | None
    sidecar: SlurmSnapshotResult
    report: SlurmNormalizationReport


def _sealed(path: Path, label: str) -> Path:
    value = Path(path)
    if value.name.endswith(".partial") or not value.is_dir():
        _reject(
            SlurmReconciliationArtifactFailure.UNSEALED,
            f"{label} must be a sealed directory",
        )
    return value


def _load_pair(
    directories: tuple[Path, Path],
    *,
    run_id: str,
    expected_kind: SlurmSnapshotKind,
) -> _LoadedPair:
    raw = _sealed(directories[0], f"{expected_kind.value} raw input")
    normalized = _sealed(
        directories[1], f"{expected_kind.value} normalization input"
    )
    try:
        sidecar_path = raw / "snapshot.json"
        report_path = normalized / "normalization-report.json"
        sidecar = read_slurm_snapshot_result(sidecar_path)
        report = read_slurm_normalization_report(report_path)
    except (OSError, ValueError) as exc:
        _reject(
            SlurmReconciliationArtifactFailure.MALFORMED,
            f"cannot decode {expected_kind.value} artifacts: {exc}",
        )

    if (
        sidecar.run_id != run_id
        or report.run_id != run_id
        or sidecar.kind is not expected_kind
        or report.source_kind is not expected_kind
        or report.source_snapshot_id != sidecar.snapshot_id
    ):
        _reject(
            SlurmReconciliationArtifactFailure.IDENTITY,
            f"{expected_kind.value} artifact identity mismatch",
        )

    try:
        sidecar_hash = sha256_file(sidecar_path)
        report_hash = sha256_file(report_path)
        stdout = raw / sidecar.stdout_relative_path
        stderr = raw / sidecar.stderr_relative_path
        stdout_hash = sha256_file(stdout)
        stderr_hash = sha256_file(stderr)
    except OSError as exc:
        _reject(
            SlurmReconciliationArtifactFailure.INTEGRITY,
            f"missing {expected_kind.value} artifact: {exc}",
        )
    if (
        sidecar_hash != report.source_snapshot_sidecar_sha256
        or stdout_hash != sidecar.stdout_sha256
        or stdout.stat().st_size != sidecar.stdout_size_bytes
        or stderr_hash != sidecar.stderr_sha256
        or stderr.stat().st_size != sidecar.stderr_size_bytes
        or report.declared_stdout_sha256 != sidecar.stdout_sha256
        or report.observed_stdout_sha256 != stdout_hash
    ):
        _reject(
            SlurmReconciliationArtifactFailure.INTEGRITY,
            f"{expected_kind.value} raw/report digest mismatch",
        )

    observation = None
    observation_hash = None
    observation_path = normalized / "observation.json"
    if report.disposition is SlurmNormalizationDisposition.NORMALIZED:
        if report.observation_relative_path != "observation.json":
            _reject(
                SlurmReconciliationArtifactFailure.INTEGRITY,
                "normalized report does not name observation.json",
            )
        try:
            observation_hash = sha256_file(observation_path)
            observation = read_slurm_normalized_snapshot(observation_path)
        except (OSError, ValueError) as exc:
            _reject(
                SlurmReconciliationArtifactFailure.INTEGRITY,
                f"cannot verify {expected_kind.value} observation: {exc}",
            )
        if (
            observation_hash != report.observation_sha256
            or observation_path.stat().st_size != report.observation_size_bytes
            or observation.snapshot_id != sidecar.snapshot_id
            or observation.run_id != run_id
            or observation.source_kind is not expected_kind
            or observation.source_stdout_sha256 != stdout_hash
            or report.job_count != (1 if observation.job is not None else 0)
            or report.step_count != len(observation.steps)
            or report.warning_count != len(observation.warnings)
        ):
            _reject(
                SlurmReconciliationArtifactFailure.INTEGRITY,
                f"{expected_kind.value} observation/report mismatch",
            )
    elif observation_path.exists():
        _reject(
            SlurmReconciliationArtifactFailure.INTEGRITY,
            f"rejected {expected_kind.value} input contains an observation",
        )

    return _LoadedPair(
        reference=SlurmReconciliationArtifactReference(
            source_kind=expected_kind,
            source_snapshot_id=sidecar.snapshot_id,
            source_snapshot_sidecar_sha256=sidecar_hash,
            normalization_id=report.normalization_id,
            normalization_report_sha256=report_hash,
            observation_sha256=observation_hash,
        ),
        observation=observation,
        sidecar=sidecar,
        report=report,
    )


def load_slurm_reconciliation_artifacts(
    *,
    run_id: str,
    live_job_directories: tuple[Path, Path],
    live_step_directories: tuple[Path, Path],
    final_accounting_directories: tuple[Path, Path],
    final_job_directories: tuple[Path, Path],
) -> SlurmReconciliationArtifacts:
    """Verify the four raw/normalized source pairs for one run."""

    loaded = tuple(
        _load_pair(paths, run_id=run_id, expected_kind=kind)
        for kind, paths in (
            (SlurmSnapshotKind.LIVE_JOB, live_job_directories),
            (SlurmSnapshotKind.LIVE_STEP, live_step_directories),
            (
                SlurmSnapshotKind.FINAL_ACCOUNTING,
                final_accounting_directories,
            ),
            (SlurmSnapshotKind.FINAL_JOB, final_job_directories),
        )
    )
    live_job, live_step, accounting, final_job = loaded
    final_sidecar = final_job.sidecar
    final_report = final_job.report
    empty = None
    unusable = None
    if final_job.observation is None:
        common = dict(
            run_id=run_id,
            source_snapshot_id=final_job.reference.source_snapshot_id,
            normalization_id=final_job.reference.normalization_id,
            source_snapshot_sidecar_sha256=(
                final_job.reference.source_snapshot_sidecar_sha256
            ),
            normalization_report_sha256=(
                final_job.reference.normalization_report_sha256
            ),
        )
        is_verified_empty = (
            final_sidecar.command_status is SlurmCommandStatus.SUCCEEDED
            and final_sidecar.payload_disposition is SlurmPayloadDisposition.EMPTY
            and final_sidecar.record_count == 0
            and final_sidecar.match_count == 0
            and final_report.disposition is SlurmNormalizationDisposition.REJECTED
            and final_report.failure_code == "snapshot-not-matched"
        )
        if is_verified_empty:
            empty = SlurmFinalJobEmptyEvidence(**common)
        else:
            unusable = SlurmFinalJobUnusableEvidence(
                **common,
                failure_code=(
                    final_report.failure_code or "final-job-artifact-unusable"
                ),
            )

    return SlurmReconciliationArtifacts(
        run_id=run_id,
        live_job_observation=live_job.observation,
        live_step_observation=live_step.observation,
        final_accounting_observation=accounting.observation,
        final_job_observation=final_job.observation,
        final_job_empty_evidence=empty,
        final_job_unusable_evidence=unusable,
        references=tuple(value.reference for value in loaded),
    )


def reconcile_slurm_artifacts(
    artifacts: SlurmReconciliationArtifacts,
    *,
    explicit_step_component: str,
) -> SlurmReconciliationResult:
    """Pass only verified artifact values into the pure reconciler."""

    return reconcile_slurm_snapshots(
        run_id=artifacts.run_id,
        explicit_step_component=explicit_step_component,
        live_job_observation=artifacts.live_job_observation,
        live_step_observation=artifacts.live_step_observation,
        final_accounting_observation=artifacts.final_accounting_observation,
        final_job_observation=artifacts.final_job_observation,
        final_job_empty_evidence=artifacts.final_job_empty_evidence,
        final_job_unusable_evidence=artifacts.final_job_unusable_evidence,
    )
