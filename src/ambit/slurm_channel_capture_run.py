"""Adapt one immutable Slurm reconciliation to the common channel outcome.

The adapter does not reinterpret task success as trace quality.  A consistent
four-source reconciliation is a collected Slurm channel even when the job itself
failed.  Missing or conflicting scheduler evidence remains explicit.
"""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from .schemas.slurm_reconciliation import (
    SlurmFinalJobEvidenceKind,
    SlurmReconciliationDisposition,
    SlurmReconciliationResult,
)
from .schemas.slurm_reconciliation_run_report import SlurmReconciliationRunReport
from .schemas.slurm_snapshot import SlurmSnapshotKind
from .slurm_reconciliation_run import (
    SLURM_RECONCILER_IDENTIFIER,
    SLURM_RECONCILER_VERSION,
)
from .storage.json_sensor_bundle import encode_sensor_channel_outcome
from .storage.json_slurm_reconciliation import (
    SlurmReconciliationDecodeError,
    decode_slurm_reconciliation_result,
    decode_slurm_reconciliation_run_report,
)


SLURM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01 = tuple(
    sorted(
        (
            "slurm-final-accounting-snapshot",
            "slurm-final-job-snapshot",
            "slurm-live-job-snapshot",
            "slurm-live-step-snapshot",
            "slurm-reconciliation",
            "slurm-reconciliation-report",
        )
    )
)
_SOURCE_FILES = {"reconciliation.json", "reconciliation-report.json"}
_MAX_SOURCE_BYTES = 16 * 1024 * 1024


class SlurmChannelCaptureRunError(RuntimeError):
    """Raised when Slurm evidence cannot produce a common channel outcome."""


@dataclass(frozen=True)
class VerifiedSlurmChannelSource:
    """Independently decoded source pair and its exact byte identities."""

    directory: Path
    result: SlurmReconciliationResult
    report: SlurmReconciliationRunReport
    outcome: SensorChannelOutcome
    result_sha256: str
    report_sha256: str


def _read_regular(path: Path, label: str) -> bytes:
    try:
        metadata = path.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISREG(metadata.st_mode)
            or metadata.st_size < 1
            or metadata.st_size > _MAX_SOURCE_BYTES
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(_MAX_SOURCE_BYTES + 1)
            after = os.fstat(stream.fileno())
    except OSError as exc:
        raise SlurmChannelCaptureRunError(
            f"{label} must be a readable regular non-symlink file"
        ) from exc
    if (
        (metadata.st_dev, metadata.st_ino, metadata.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != metadata.st_size
    ):
        raise SlurmChannelCaptureRunError(f"{label} changed while being read")
    return payload


def _validate_pair(
    result: SlurmReconciliationResult,
    report: SlurmReconciliationRunReport,
) -> None:
    if not isinstance(result, SlurmReconciliationResult):
        raise TypeError("result must be a SlurmReconciliationResult")
    if not isinstance(report, SlurmReconciliationRunReport):
        raise TypeError("report must be a SlurmReconciliationRunReport")
    if (
        report.reconciler_identifier != SLURM_RECONCILER_IDENTIFIER
        or report.reconciler_version != SLURM_RECONCILER_VERSION
    ):
        raise SlurmChannelCaptureRunError("Slurm reconciler identity is not admitted")
    if (
        report.run_id != result.run_id
        or report.result_disposition is not result.disposition
    ):
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation result and report disagree"
        )
    expected_kinds = (
        SlurmSnapshotKind.LIVE_JOB,
        SlurmSnapshotKind.LIVE_STEP,
        SlurmSnapshotKind.FINAL_ACCOUNTING,
        SlurmSnapshotKind.FINAL_JOB,
    )
    if tuple(item.source_kind for item in report.input_references) != expected_kinds:
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation source order is invalid"
        )
    if tuple(
        item.source_snapshot_id for item in report.input_references
    ) != result.source_snapshot_ids:
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation source identities disagree"
        )
    if result.disposition is SlurmReconciliationDisposition.CONSISTENT:
        observed = tuple(
            item.observation_sha256 is not None for item in report.input_references
        )
        expected_observed = (
            True,
            True,
            True,
            result.final_job_evidence is SlurmFinalJobEvidenceKind.OBSERVED,
        )
        if observed != expected_observed:
            raise SlurmChannelCaptureRunError(
                "Slurm reconciliation observation bindings disagree"
            )


def build_slurm_channel_outcome(
    result: SlurmReconciliationResult,
    report: SlurmReconciliationRunReport,
) -> SensorChannelOutcome:
    """Map verified reconciliation quality without changing task-result meaning."""

    _validate_pair(result, report)
    if result.disposition is SlurmReconciliationDisposition.CONSISTENT:
        disposition = SensorTerminalDisposition.COLLECTED
        observed_records = 4
        lost_records = 0
        reason_code = None
    elif result.disposition is SlurmReconciliationDisposition.INCOMPLETE:
        disposition = SensorTerminalDisposition.UNAVAILABLE
        observed_records = None
        lost_records = None
        reason_code = "slurm-reconciliation-incomplete"
    else:
        disposition = SensorTerminalDisposition.FAILED
        observed_records = None
        lost_records = None
        reason_code = "slurm-reconciliation-conflict"
    return SensorChannelOutcome(
        channel=SensorChannel.SLURM,
        disposition=disposition,
        evidence_artifact_ids=SLURM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=observed_records,
        lost_records=lost_records,
        reason_code=reason_code,
    )


def _publish(path: Path, payload: bytes) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise SlurmChannelCaptureRunError(
            "Slurm channel outcome parent must be a real directory"
        )
    try:
        descriptor = os.open(
            destination,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def verify_slurm_reconciliation(
    reconciliation_root: Path,
) -> VerifiedSlurmChannelSource:
    """Verify one immutable reconciliation pair without publishing output."""

    root = Path(reconciliation_root)
    if root.is_symlink() or not root.is_dir():
        raise SlurmChannelCaptureRunError(
            "reconciliation_root must be a real directory"
        )
    result_payload = _read_regular(
        root / "reconciliation.json", "Slurm reconciliation result"
    )
    report_payload = _read_regular(
        root / "reconciliation-report.json", "Slurm reconciliation report"
    )
    try:
        names = {path.name for path in root.iterdir()}
    except OSError as exc:
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation directory cannot be enumerated"
        ) from exc
    if names != _SOURCE_FILES:
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation directory contains unindexed artifacts"
        )
    try:
        report = decode_slurm_reconciliation_run_report(report_payload)
    except SlurmReconciliationDecodeError as exc:
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation report is invalid"
        ) from exc
    if (
        report.reconciliation_result_size_bytes != len(result_payload)
        or report.reconciliation_result_sha256
        != hashlib.sha256(result_payload).hexdigest()
    ):
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation result digest or size disagrees"
        )
    try:
        result = decode_slurm_reconciliation_result(result_payload)
    except SlurmReconciliationDecodeError as exc:
        raise SlurmChannelCaptureRunError(
            "Slurm reconciliation result is invalid"
        ) from exc
    return VerifiedSlurmChannelSource(
        directory=root,
        result=result,
        report=report,
        outcome=build_slurm_channel_outcome(result, report),
        result_sha256=hashlib.sha256(result_payload).hexdigest(),
        report_sha256=hashlib.sha256(report_payload).hexdigest(),
    )


def adapt_slurm_reconciliation(
    reconciliation_root: Path,
    destination: Path,
) -> SensorChannelOutcome:
    """Verify a sealed reconciliation and publish a separate common outcome."""

    verified = verify_slurm_reconciliation(reconciliation_root)
    outcome = verified.outcome
    _publish(Path(destination), encode_sensor_channel_outcome(outcome))
    return outcome
