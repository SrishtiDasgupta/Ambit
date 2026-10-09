"""Idempotent terminal coordinator for independent evidence verification."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .evidence_package_verifier import verify_evidence_package
from .run_recovery import inspect_run_recovery
from .schemas.evidence_verification import EvidenceVerificationReport
from .schemas.run_recovery import RecoveryPhase
from .storage.json_evidence_verification import (
    EvidenceVerificationAlreadyExistsError,
    read_evidence_verification_report,
    write_evidence_verification_report,
)


class EvidenceVerificationCoordinationError(RuntimeError):
    """Raised when verification cannot safely start or resume."""


@dataclass(frozen=True)
class EvidenceVerificationCoordinationResult:
    report: EvidenceVerificationReport
    report_path: Path
    created: bool


def _resume_terminal(
    root: Path,
    verification_id: str,
) -> EvidenceVerificationCoordinationResult:
    report_path = root / "evidence-verification.json"
    report = read_evidence_verification_report(report_path)
    if report.verification_id != verification_id:
        raise EvidenceVerificationCoordinationError(
            "existing report has a different verification identity"
        )
    return EvidenceVerificationCoordinationResult(
        report=report,
        report_path=report_path,
        created=False,
    )


def coordinate_evidence_verification(
    run_root: Path,
    *,
    verification_id: str,
    verified_at_utc: datetime,
) -> EvidenceVerificationCoordinationResult:
    """Create one terminal report or safely resume the exact existing report."""

    root = Path(run_root)
    inspection = inspect_run_recovery(root)
    if inspection.phase in (RecoveryPhase.VERIFIED, RecoveryPhase.REJECTED):
        return _resume_terminal(root, verification_id)
    if inspection.phase is not RecoveryPhase.OUTCOME_SEALED:
        raise EvidenceVerificationCoordinationError(
            "verification is not permitted from "
            f"phase={inspection.phase.value}; "
            f"next_action={inspection.next_action.value}"
        )

    report = verify_evidence_package(
        root,
        verification_id=verification_id,
        verified_at_utc=verified_at_utc,
    )
    report_path = root / "evidence-verification.json"
    try:
        write_evidence_verification_report(report_path, report)
    except EvidenceVerificationAlreadyExistsError:
        # A concurrent writer may have won the atomic link.  Accept only the exact
        # requested verification identity and only after recovery revalidates it.
        terminal = inspect_run_recovery(root)
        if terminal.phase not in (RecoveryPhase.VERIFIED, RecoveryPhase.REJECTED):
            raise EvidenceVerificationCoordinationError(
                "concurrent verification did not publish a valid terminal report"
            )
        return _resume_terminal(root, verification_id)
    reloaded = read_evidence_verification_report(report_path)
    if reloaded != report:
        raise EvidenceVerificationCoordinationError(
            "published verification report did not reload exactly"
        )
    return EvidenceVerificationCoordinationResult(
        report=reloaded,
        report_path=report_path,
        created=True,
    )
