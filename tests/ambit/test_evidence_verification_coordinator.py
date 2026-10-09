from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from src.ambit.evidence_verification_coordinator import (
    EvidenceVerificationCoordinationError,
    coordinate_evidence_verification,
)
from src.ambit.schemas.evidence_verification import VerificationDisposition
from tests.ambit.test_evidence_package_verifier import NOW, materialize_package


def test_coordinator_verifies_outcome_sealed_package_once(tmp_path: Path) -> None:
    materialize_package(tmp_path)

    result = coordinate_evidence_verification(
        tmp_path,
        verification_id="coordinated-verification-001",
        verified_at_utc=NOW + timedelta(seconds=3),
    )

    assert result.created is True
    assert result.report.disposition is VerificationDisposition.VERIFIED
    assert result.report_path == tmp_path / "evidence-verification.json"


def test_same_command_resumes_terminal_report_without_rewriting(
    tmp_path: Path,
) -> None:
    materialize_package(tmp_path)
    first = coordinate_evidence_verification(
        tmp_path,
        verification_id="coordinated-verification-002",
        verified_at_utc=NOW + timedelta(seconds=3),
    )
    before = first.report_path.read_bytes()

    resumed = coordinate_evidence_verification(
        tmp_path,
        verification_id="coordinated-verification-002",
        verified_at_utc=NOW + timedelta(hours=1),
    )

    assert resumed.created is False
    assert resumed.report == first.report
    assert resumed.report_path.read_bytes() == before


def test_existing_terminal_report_requires_same_verification_identity(
    tmp_path: Path,
) -> None:
    materialize_package(tmp_path)
    coordinate_evidence_verification(
        tmp_path,
        verification_id="coordinated-verification-003",
        verified_at_utc=NOW + timedelta(seconds=3),
    )

    with pytest.raises(
        EvidenceVerificationCoordinationError,
        match="verification identity",
    ):
        coordinate_evidence_verification(
            tmp_path,
            verification_id="different-verification",
            verified_at_utc=NOW + timedelta(hours=1),
        )


def test_coordinator_refuses_to_skip_collection_milestones(tmp_path: Path) -> None:
    with pytest.raises(
        EvidenceVerificationCoordinationError,
        match="next_action=prepare",
    ):
        coordinate_evidence_verification(
            tmp_path,
            verification_id="coordinated-verification-004",
            verified_at_utc=NOW,
        )


def test_coordinator_seals_rejection_and_resumes_it(tmp_path: Path) -> None:
    materialize_package(tmp_path)
    (tmp_path / "raw" / "events.jsonl").write_bytes(b"tampered\n")

    first = coordinate_evidence_verification(
        tmp_path,
        verification_id="coordinated-verification-005",
        verified_at_utc=NOW + timedelta(seconds=3),
    )
    resumed = coordinate_evidence_verification(
        tmp_path,
        verification_id="coordinated-verification-005",
        verified_at_utc=NOW + timedelta(hours=1),
    )

    assert first.report.disposition is VerificationDisposition.REJECTED
    assert resumed.report == first.report
    assert resumed.created is False
