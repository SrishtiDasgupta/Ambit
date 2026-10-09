from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from src.ambit.evidence_package_verifier import verify_evidence_package
from src.ambit.storage.json_evidence_verification import (
    EvidenceVerificationAlreadyExistsError,
    EvidenceVerificationDecodeError,
    read_evidence_verification_report,
    write_evidence_verification_report,
)
from tests.ambit.test_evidence_package_verifier import NOW, materialize_package


def test_verification_report_is_canonical_private_and_write_once(
    tmp_path: Path,
) -> None:
    package = tmp_path / "package"
    package.mkdir()
    materialize_package(package)
    report = verify_evidence_package(
        package,
        verification_id="verification-001",
        verified_at_utc=NOW + timedelta(seconds=3),
    )
    path = tmp_path / "verification.json"

    write_evidence_verification_report(path, report)

    assert read_evidence_verification_report(path) == report
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_bytes().endswith(b"\n")
    with pytest.raises(EvidenceVerificationAlreadyExistsError):
        write_evidence_verification_report(path, report)


def test_verification_reader_rejects_noncanonical_and_symlinked_files(
    tmp_path: Path,
) -> None:
    package = tmp_path / "package"
    package.mkdir()
    materialize_package(package)
    report = verify_evidence_package(
        package,
        verification_id="verification-001",
        verified_at_utc=NOW + timedelta(seconds=3),
    )
    path = tmp_path / "verification.json"
    write_evidence_verification_report(path, report)
    path.write_bytes(path.read_bytes() + b"\n")

    with pytest.raises(EvidenceVerificationDecodeError, match="canonical"):
        read_evidence_verification_report(path)

    real = tmp_path / "real.json"
    write_evidence_verification_report(real, report)
    link = tmp_path / "link.json"
    link.symlink_to(real)
    with pytest.raises(EvidenceVerificationDecodeError, match="regular file"):
        read_evidence_verification_report(link)
