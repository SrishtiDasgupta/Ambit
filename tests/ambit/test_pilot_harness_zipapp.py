from __future__ import annotations

import hashlib
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from src.ambit.pilot_harness_zipapp import (
    PILOT_HARNESS_ZIPAPP_MEMBERS_V01,
    PilotHarnessZipappBuildError,
    build_pilot_harness_zipapp_v01,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SHEBANG = b"#!/usr/bin/python3.10\n"


def test_repeated_builds_have_identical_bytes_and_frozen_members(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"

    first_digest = build_pilot_harness_zipapp_v01(REPOSITORY_ROOT, first)
    second_digest = build_pilot_harness_zipapp_v01(REPOSITORY_ROOT, second)

    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest == hashlib.sha256(first.read_bytes()).hexdigest()
    assert first.read_bytes().startswith(SHEBANG)
    assert stat.S_IMODE(first.stat().st_mode) == 0o555
    with zipfile.ZipFile(first) as archive:
        assert tuple(archive.namelist()) == PILOT_HARNESS_ZIPAPP_MEMBERS_V01
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())


def test_zipapp_exposes_only_preflight_and_coordinate_job_commands(
    tmp_path: Path,
) -> None:
    output = tmp_path / "harness.pyz"
    build_pilot_harness_zipapp_v01(REPOSITORY_ROOT, output)

    preflight = subprocess.run(
        [sys.executable, str(output), "preflight", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )

    coordinate = subprocess.run(
        [sys.executable, str(output), "coordinate-job", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    root = subprocess.run(
        [sys.executable, str(output), "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert preflight.returncode == 0
    assert "--deployment-plan" in preflight.stdout
    assert "--deployment-plan-sha256" in preflight.stdout
    assert coordinate.returncode == 0
    assert "--deployment-plan" in coordinate.stdout
    assert "--deployment-plan-sha256" in coordinate.stdout
    assert root.returncode == 0
    assert "{preflight,coordinate-job}" in root.stdout
    assert "activate" not in root.stdout
    assert "submit-job" not in root.stdout


def test_zipapp_build_never_replaces_an_existing_artifact(tmp_path: Path) -> None:
    output = tmp_path / "harness.pyz"
    output.write_bytes(b"existing")

    with pytest.raises(PilotHarnessZipappBuildError, match="already exists"):
        build_pilot_harness_zipapp_v01(REPOSITORY_ROOT, output)

    assert output.read_bytes() == b"existing"


def test_builder_module_provides_a_direct_build_command(tmp_path: Path) -> None:
    output = tmp_path / "ambit-pilot-harness-v01.pyz"

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ambit.pilot_harness_zipapp",
            "--repository-root",
            str(REPOSITORY_ROOT),
            "--output",
            str(output),
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == (
        f"artifact={output}\n"
        f"sha256={hashlib.sha256(output.read_bytes()).hexdigest()}\n"
    )
