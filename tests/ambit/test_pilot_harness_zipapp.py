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


def test_zipapp_contains_the_complete_collector_activation_boundary(
    tmp_path: Path,
) -> None:
    output = tmp_path / "harness.pyz"
    build_pilot_harness_zipapp_v01(REPOSITORY_ROOT, output)

    required = {
        "src/ambit/pilot_apptainer_invocation.py",
        "src/ambit/pilot_apptainer_invocation_linux.py",
        "src/ambit/pilot_apptainer_invocation_plan.py",
        "src/ambit/pilot_batch_artifact.py",
        "src/ambit/pilot_batch_artifact_v02.py",
        "src/ambit/pilot_filesystem_channel_plan.py",
        "src/ambit/pilot_harness_collector_activation.py",
        "src/ambit/pilot_harness_collector_linux.py",
        "src/ambit/pilot_harness_dual_collector_activation.py",
        "src/ambit/pilot_harness_dual_collector_terminal.py",
        "src/ambit/pilot_harness_filesystem_collector_linux.py",
        "src/ambit/pilot_harness_filesystem_collector_terminal.py",
        "src/ambit/pilot_harness_collector_terminal.py",
        "src/ambit/pilot_harness_collector_terminal_linux.py",
        "src/ambit/pilot_harness_collector_terminal_coordinator.py",
        "src/ambit/pilot_harness_finalization.py",
        "src/ambit/pilot_harness_lifecycle.py",
        "src/ambit/pilot_harness_invocation_coordinator.py",
        "src/ambit/pilot_harness_invocation_coordinator_linux.py",
        "src/ambit/pilot_harness_invocation_transition.py",
        "src/ambit/pilot_harness_outcome.py",
        "src/ambit/pilot_harness_job_release.py",
        "src/ambit/pilot_parent_identity_linux.py",
        "src/ambit/pilot_harness_step_verification.py",
        "src/ambit/pilot_harness_step_verification_linux.py",
        "src/ambit/pilot_harness_step_coordinator.py",
        "src/ambit/pilot_harness_step_coordinator_linux.py",
        "src/ambit/pilot_harness_workload_release.py",
        "src/ambit/pilot_harness_workload_plan.py",
        "src/ambit/pilot_harness_workload_completion.py",
        "src/ambit/pilot_harness_workload_completion_linux.py",
        "src/ambit/pilot_harness_workload_completion_coordinator.py",
        "src/ambit/schemas/pilot_csv_summary.py",
        "src/ambit/schemas/filesystem_sensor_records.py",
        "src/ambit/schemas/slurm_normalized_snapshot.py",
        "src/ambit/schemas/slurm_snapshot.py",
        "src/ambit/schemas/process_sensor_records.py",
        "src/ambit/storage/jsonl_process_sensor_records.py",
        "src/ambit/storage/jsonl_filesystem_sensor_records.py",
        "src/ambit/storage/pilot_harness_collector_active_store.py",
        "src/ambit/storage/pilot_harness_collector_terminal_evidence_store.py",
        "src/ambit/storage/pilot_harness_outcome_store.py",
        "src/ambit/storage/pilot_harness_step_verification_evidence_store.py",
        "src/ambit/storage/pilot_harness_step_failure_evidence_store.py",
        "src/ambit/storage/pilot_harness_step_rejection_evidence_store.py",
        "src/ambit/storage/pilot_harness_workload_completion_evidence_store.py",
    }
    with zipfile.ZipFile(output) as archive:
        assert required <= set(archive.namelist())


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
    coordinate_v02 = subprocess.run(
        [sys.executable, str(output), "coordinate-job-v02", "--help"],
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
    assert coordinate_v02.returncode == 0
    assert "--filesystem-channel-plan" in coordinate_v02.stdout
    assert "--filesystem-channel-plan-sha256" in coordinate_v02.stdout
    assert root.returncode == 0
    assert "{preflight,coordinate-job,coordinate-job-v02}" in root.stdout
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
