from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from src.ambit.evidence_package_verifier import verify_evidence_package
from src.ambit.run_recovery import inspect_run_recovery
from src.ambit.schemas.run_recovery import RecoveryAction, RecoveryPhase
from src.ambit.storage.json_evidence_verification import (
    write_evidence_verification_report,
)
from tests.ambit.test_evidence_package_verifier import NOW, materialize_package


def test_empty_directory_requires_preparation(tmp_path: Path) -> None:
    result = inspect_run_recovery(tmp_path)

    assert result.phase is RecoveryPhase.EMPTY
    assert result.next_action is RecoveryAction.PREPARE


def test_complete_control_package_is_ready_for_verification(tmp_path: Path) -> None:
    materialize_package(tmp_path)

    result = inspect_run_recovery(tmp_path)

    assert result.phase is RecoveryPhase.OUTCOME_SEALED
    assert result.next_action is RecoveryAction.VERIFY
    assert result.run_id == "run-001"


def test_verified_report_is_terminal(tmp_path: Path) -> None:
    materialize_package(tmp_path)
    report = verify_evidence_package(
        tmp_path,
        verification_id="recovery-verification-001",
        verified_at_utc=NOW + timedelta(seconds=3),
    )
    write_evidence_verification_report(
        tmp_path / "evidence-verification.json", report
    )

    result = inspect_run_recovery(tmp_path)

    assert result.phase is RecoveryPhase.VERIFIED
    assert result.next_action is RecoveryAction.NONE


def test_post_verification_tampering_makes_recovery_state_inconsistent(
    tmp_path: Path,
) -> None:
    materialize_package(tmp_path)
    report = verify_evidence_package(
        tmp_path,
        verification_id="recovery-verification-002",
        verified_at_utc=NOW + timedelta(seconds=3),
    )
    write_evidence_verification_report(
        tmp_path / "evidence-verification.json", report
    )
    (tmp_path / "raw" / "events.jsonl").write_bytes(b"changed after verification\n")

    result = inspect_run_recovery(tmp_path)

    assert result.phase is RecoveryPhase.INCONSISTENT
    assert result.issue_codes == ("verification-invalid",)


def test_partial_file_never_gets_silently_deleted_or_ignored(tmp_path: Path) -> None:
    materialize_package(tmp_path)
    (tmp_path / ".collector.partial").write_text("retain me")

    result = inspect_run_recovery(tmp_path)

    assert result.phase is RecoveryPhase.INTERRUPTED
    assert result.next_action is RecoveryAction.PRESERVE_AND_REDISPATCH
    assert result.partial_paths == (".collector.partial",)


def test_impossible_artifact_order_requires_investigation(tmp_path: Path) -> None:
    package = tmp_path / "source"
    package.mkdir()
    materialize_package(package)
    (tmp_path / "run-outcome.json").write_bytes(
        (package / "run-outcome.json").read_bytes()
    )

    result = inspect_run_recovery(tmp_path)

    assert result.phase is RecoveryPhase.INCONSISTENT
    assert result.next_action is RecoveryAction.INVESTIGATE
    assert "outcome-without-evidence" in result.issue_codes


def test_symlinked_milestone_requires_investigation(tmp_path: Path) -> None:
    package = tmp_path / "source"
    package.mkdir()
    materialize_package(package)
    (tmp_path / "run-plan.json").symlink_to(package / "run-plan.json")

    result = inspect_run_recovery(tmp_path)

    assert result.phase is RecoveryPhase.INCONSISTENT
    assert result.issue_codes == ("milestone-not-regular",)
