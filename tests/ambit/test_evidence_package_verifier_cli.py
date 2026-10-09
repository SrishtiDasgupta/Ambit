from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from src.ambit.storage.json_evidence_verification import (
    read_evidence_verification_report,
)
from tests.ambit.test_evidence_package_verifier import materialize_package


def _run(package: Path, output: Path, verification_id: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ambit.evidence_package_verifier_cli",
            str(package),
            str(output),
            "--verification-id",
            verification_id,
        ],
        text=True,
        capture_output=True,
        check=False,
    )


def test_cli_writes_verified_terminal_report(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    materialize_package(package)
    output = package / "evidence-verification.json"

    result = _run(package, output, "verification-cli-001")

    assert result.returncode == 0, result.stderr
    assert "disposition=verified" in result.stdout
    assert read_evidence_verification_report(output).failure_codes == ()


def test_cli_writes_rejected_report_and_returns_two(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    materialize_package(package)
    (package / "raw" / "events.jsonl").write_bytes(b"changed\n")
    output = package / "evidence-verification.json"

    result = _run(package, output, "verification-cli-002")

    assert result.returncode == 2, result.stderr
    assert "disposition=rejected" in result.stdout
    assert read_evidence_verification_report(output).failure_codes


def test_cli_is_idempotent_for_same_verification_identity(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    materialize_package(package)
    output = package / "evidence-verification.json"

    first = _run(package, output, "verification-cli-003")
    before = output.read_bytes()
    second = _run(package, output, "verification-cli-003")

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert "created=false" in second.stdout
    assert output.read_bytes() == before


def test_cli_rejects_nonfixed_output_before_writing_any_report(
    tmp_path: Path,
) -> None:
    package = tmp_path / "package"
    package.mkdir()
    materialize_package(package)

    result = _run(package, tmp_path / "elsewhere.json", "verification-cli-004")

    assert result.returncode == 64
    assert not (package / "evidence-verification.json").exists()
    assert not (tmp_path / "elsewhere.json").exists()
