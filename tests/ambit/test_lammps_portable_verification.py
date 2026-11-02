from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ambit.lammps_portable_verification import (
    LammpsPortableVerificationError,
    create_lammps_portable_verification,
    verify_lammps_portable_verification,
)


def _junit(path: Path, *, tests: int, failures: int, errors: int, skipped: int) -> None:
    path.write_text(
        '<testsuites name="pytest tests">'
        f'<testsuite name="pytest" tests="{tests}" failures="{failures}" '
        f'errors="{errors}" skipped="{skipped}"/>'
        '</testsuites>\n',
        encoding="utf-8",
    )


def test_creates_and_replays_source_bound_portable_receipt(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    tests = root / "tests" / "ambit"
    tests.mkdir(parents=True)
    (tests / "test_one.py").write_text("def test_one(): pass\n", encoding="utf-8")
    junit = tmp_path / "junit.xml"
    _junit(junit, tests=5, failures=0, errors=0, skipped=2)
    destination = tmp_path / "receipt"

    result = create_lammps_portable_verification(
        qualification_id="lammps-portable-verification-20261102-001",
        repository_root=root,
        junit_path=junit,
        pytest_exit_code=0,
        destination=destination,
    )

    assert result["status"] == "portable-verified"
    assert result["passed"] == 3
    assert result["failed"] == 0
    assert result["skipped"] == 2
    assert verify_lammps_portable_verification(destination) == result
    manifest = json.loads((destination / "test-manifest.json").read_bytes())
    assert manifest["files"][0]["path"] == "tests/ambit/test_one.py"


def test_failed_pytest_result_is_not_portable_verified(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    tests = root / "tests" / "ambit"
    tests.mkdir(parents=True)
    (tests / "test_one.py").write_text("def test_one(): pass\n", encoding="utf-8")
    junit = tmp_path / "junit.xml"
    _junit(junit, tests=2, failures=1, errors=0, skipped=0)

    with pytest.raises(LammpsPortableVerificationError, match="did not pass"):
        create_lammps_portable_verification(
            qualification_id="lammps-portable-verification-20261102-002",
            repository_root=root,
            junit_path=junit,
            pytest_exit_code=1,
            destination=tmp_path / "receipt",
        )


def test_replay_rejects_changed_test_bytes(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    tests = root / "tests" / "ambit"
    tests.mkdir(parents=True)
    test = tests / "test_one.py"
    test.write_text("def test_one(): pass\n", encoding="utf-8")
    junit = tmp_path / "junit.xml"
    _junit(junit, tests=1, failures=0, errors=0, skipped=0)
    destination = tmp_path / "receipt"
    create_lammps_portable_verification(
        qualification_id="lammps-portable-verification-20261102-003",
        repository_root=root,
        junit_path=junit,
        pytest_exit_code=0,
        destination=destination,
    )
    test.write_text("def test_one(): assert False\n", encoding="utf-8")

    with pytest.raises(LammpsPortableVerificationError, match="test source"):
        verify_lammps_portable_verification(destination, repository_root=root)


def test_replay_rejects_malformed_test_manifest(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    tests = root / "tests" / "ambit"
    tests.mkdir(parents=True)
    (tests / "test_one.py").write_text("def test_one(): pass\n", encoding="utf-8")
    junit = tmp_path / "junit.xml"
    _junit(junit, tests=1, failures=0, errors=0, skipped=0)
    destination = tmp_path / "receipt"
    create_lammps_portable_verification(
        qualification_id="lammps-portable-verification-20261102-004",
        repository_root=root,
        junit_path=junit,
        pytest_exit_code=0,
        destination=destination,
    )
    manifest_path = destination / "test-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["files"][0]["path"] = "../outside.py"
    manifest_path.chmod(0o600)
    manifest_path.write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(LammpsPortableVerificationError, match="manifest"):
        verify_lammps_portable_verification(destination)

