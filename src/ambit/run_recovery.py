"""Safe, read-only recovery inspection for immutable AMBIT run directories."""

from __future__ import annotations

import stat
from pathlib import Path

from .evidence_package_verifier import verify_evidence_package
from .schemas.evidence_verification import VerificationDisposition
from .schemas.run_artifacts import RunArtifactValidationError, validate_run_artifact_set
from .schemas.run_recovery import (
    RecoveryAction,
    RecoveryPhase,
    RunRecoveryInspection,
)
from .storage.json_compatibility_manifest import read_compatibility_manifest
from .storage.json_evidence_verification import read_evidence_verification_report
from .storage.json_run_artifacts import (
    read_evidence_manifest,
    read_run_outcome,
    read_run_plan,
)


_MILESTONES = (
    "run-plan.json",
    "compatibility-manifest.json",
    "evidence-manifest.json",
    "run-outcome.json",
    "evidence-verification.json",
)


def _regular(path: Path) -> bool:
    try:
        mode = path.lstat().st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode) and not stat.S_ISLNK(mode)


def inspect_run_recovery(run_root: Path) -> RunRecoveryInspection:
    """Classify only durable milestones; never mutate or delete partial evidence."""

    root = Path(run_root)
    if not root.is_absolute():
        raise ValueError("run_root must be absolute")
    try:
        root_mode = root.lstat().st_mode
    except OSError as exc:
        raise ValueError("run_root is unavailable") from exc
    if not stat.S_ISDIR(root_mode) or stat.S_ISLNK(root_mode):
        raise ValueError("run_root must be a real directory")

    present = tuple(name for name in _MILESTONES if (root / name).exists() or (root / name).is_symlink())
    unsafe = tuple(name for name in present if not _regular(root / name))
    if unsafe:
        return RunRecoveryInspection(
            run_id=None,
            phase=RecoveryPhase.INCONSISTENT,
            next_action=RecoveryAction.INVESTIGATE,
            present_milestones=present,
            partial_paths=(),
            issue_codes=("milestone-not-regular",),
        )

    partials = tuple(
        path.relative_to(root).as_posix()
        for path in root.rglob("*.partial")
        if path.is_file() or path.is_symlink()
    )

    names = set(present)
    issues: set[str] = set()
    if "evidence-manifest.json" in names and not {
        "run-plan.json",
        "compatibility-manifest.json",
    }.issubset(names):
        issues.add("evidence-without-preparation")
    if "run-outcome.json" in names and "evidence-manifest.json" not in names:
        issues.add("outcome-without-evidence")
    if (
        "evidence-verification.json" in names
        and "run-outcome.json" not in names
    ):
        issues.add("verification-without-outcome")
    if issues:
        return RunRecoveryInspection(
            run_id=None,
            phase=RecoveryPhase.INCONSISTENT,
            next_action=RecoveryAction.INVESTIGATE,
            present_milestones=present,
            partial_paths=partials,
            issue_codes=tuple(issues),
        )

    run_id: str | None = None
    plan = evidence = outcome = compatibility = None
    try:
        if "run-plan.json" in names:
            plan = read_run_plan(root / "run-plan.json")
            run_id = plan.run_id
        if "compatibility-manifest.json" in names:
            compatibility = read_compatibility_manifest(
                root / "compatibility-manifest.json"
            )
            run_id = run_id or compatibility.run_id
            if compatibility.run_id != run_id:
                issues.add("run-id-mismatch")
        if "evidence-manifest.json" in names:
            evidence = read_evidence_manifest(root / "evidence-manifest.json")
            if plan is not None:
                if evidence.run_id != plan.run_id:
                    issues.add("run-id-mismatch")
                if evidence.sealed_at_utc < plan.created_at_utc:
                    issues.add("milestone-time-order-invalid")
        if "run-outcome.json" in names:
            outcome = read_run_outcome(root / "run-outcome.json")
        if plan is not None and evidence is not None and outcome is not None:
            validate_run_artifact_set(plan, evidence, outcome)
    except (OSError, TypeError, ValueError, RunArtifactValidationError):
        issues.add("milestone-decode-or-consistency-failed")

    if issues:
        return RunRecoveryInspection(
            run_id=run_id,
            phase=RecoveryPhase.INCONSISTENT,
            next_action=RecoveryAction.INVESTIGATE,
            present_milestones=present,
            partial_paths=partials,
            issue_codes=tuple(issues),
        )
    if partials:
        return RunRecoveryInspection(
            run_id=run_id,
            phase=RecoveryPhase.INTERRUPTED,
            next_action=RecoveryAction.PRESERVE_AND_REDISPATCH,
            present_milestones=present,
            partial_paths=partials,
            issue_codes=(),
        )
    if "evidence-verification.json" in names:
        try:
            report = read_evidence_verification_report(
                root / "evidence-verification.json"
            )
            if report.run_id != run_id:
                raise ValueError("run ID")
            reproduced = verify_evidence_package(
                root,
                verification_id=report.verification_id,
                verified_at_utc=report.verified_at_utc,
            )
            if reproduced != report:
                raise ValueError("verification report no longer matches package")
        except (OSError, TypeError, ValueError):
            return RunRecoveryInspection(
                run_id=run_id,
                phase=RecoveryPhase.INCONSISTENT,
                next_action=RecoveryAction.INVESTIGATE,
                present_milestones=present,
                partial_paths=(),
                issue_codes=("verification-invalid",),
            )
        return RunRecoveryInspection(
            run_id=run_id,
            phase=(
                RecoveryPhase.VERIFIED
                if report.disposition is VerificationDisposition.VERIFIED
                else RecoveryPhase.REJECTED
            ),
            next_action=RecoveryAction.NONE,
            present_milestones=present,
            partial_paths=(),
            issue_codes=(),
        )
    if "run-outcome.json" in names:
        phase, action = RecoveryPhase.OUTCOME_SEALED, RecoveryAction.VERIFY
    elif "evidence-manifest.json" in names:
        phase, action = (
            RecoveryPhase.EVIDENCE_SEALED,
            RecoveryAction.FINALIZE_OUTCOME,
        )
    elif {"run-plan.json", "compatibility-manifest.json"}.issubset(names):
        phase, action = RecoveryPhase.PREPARED, RecoveryAction.COLLECT
    elif names:
        phase, action = (
            RecoveryPhase.PREPARING,
            RecoveryAction.COMPLETE_PREPARATION,
        )
    else:
        phase, action = RecoveryPhase.EMPTY, RecoveryAction.PREPARE
    return RunRecoveryInspection(
        run_id=run_id,
        phase=phase,
        next_action=action,
        present_milestones=present,
        partial_paths=(),
        issue_codes=(),
    )
