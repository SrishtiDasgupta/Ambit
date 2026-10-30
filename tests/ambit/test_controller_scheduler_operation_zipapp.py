from __future__ import annotations

import hashlib
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from src.ambit.controller_scheduler_operation_zipapp import (
    CONTROLLER_SCHEDULER_OPERATION_ZIPAPP_MEMBERS_V01,
    ControllerSchedulerOperationZipappBuildError,
    build_controller_scheduler_operation_zipapp_v01,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SHEBANG = b"#!/usr/bin/python3.10\n"


def test_repeated_gateway_builds_are_identical_and_frozen(tmp_path: Path) -> None:
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"

    first_digest = build_controller_scheduler_operation_zipapp_v01(
        REPOSITORY_ROOT, first
    )
    second_digest = build_controller_scheduler_operation_zipapp_v01(
        REPOSITORY_ROOT, second
    )

    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest == hashlib.sha256(
        first.read_bytes()
    ).hexdigest()
    assert first.read_bytes().startswith(SHEBANG)
    assert stat.S_IMODE(first.stat().st_mode) == 0o555
    with zipfile.ZipFile(first) as archive:
        assert tuple(archive.namelist()) == (
            CONTROLLER_SCHEDULER_OPERATION_ZIPAPP_MEMBERS_V01
        )
        assert all(
            item.date_time == (1980, 1, 1, 0, 0, 0)
            for item in archive.infolist()
        )


def test_gateway_zipapp_has_exact_runtime_dependency_closure(
    tmp_path: Path,
) -> None:
    output = tmp_path / "gateway.pyz"
    build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)

    with zipfile.ZipFile(output) as archive:
        members = set(archive.namelist())
    assert {
        "src/ambit/controller_scheduler_operation_cli.py",
        "src/ambit/controller_scheduler_operation_linux.py",
        "src/ambit/controller_scheduler_operation_normalizer.py",
        "src/ambit/controller_scheduler_operation_recovery.py",
        "src/ambit/schemas/controller_scheduler_operation.py",
        "src/ambit/schemas/controller_scheduler_operation_recovery.py",
        "src/ambit/storage/json_controller_scheduler_operation.py",
        "src/ambit/storage/json_controller_scheduler_operation_recovery.py",
        "src/ambit/storage/jsonl_canonical_records.py",
    } <= members
    assert not any("pilot" in member for member in members)


def test_gateway_zipapp_exposes_execute_verify_discovery_and_recovery(
    tmp_path: Path,
) -> None:
    output = tmp_path / "gateway.pyz"
    build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)

    root = subprocess.run(
        [sys.executable, str(output), "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    execute = subprocess.run(
        [sys.executable, str(output), "execute", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    verify = subprocess.run(
        [sys.executable, str(output), "verify", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    discover = subprocess.run(
        [sys.executable, str(output), "discover-submit", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    recover = subprocess.run(
        [sys.executable, str(output), "recover", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    verify_recovery = subprocess.run(
        [sys.executable, str(output), "verify-recovery", "--help"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert root.returncode == 0
    assert "{execute,verify,discover-submit,recover,verify-recovery}" in root.stdout
    assert execute.returncode == 0
    assert "--command-sha256" in execute.stdout
    assert verify.returncode == 0
    assert "--normalizer" in verify.stdout
    assert discover.returncode == 0
    assert "--batch-script" in discover.stdout
    assert recover.returncode == 0
    assert "source_partial" in recover.stdout
    assert verify_recovery.returncode == 0


def test_gateway_builder_refuses_replacement(tmp_path: Path) -> None:
    output = tmp_path / "gateway.pyz"
    output.write_bytes(b"existing")

    with pytest.raises(
        ControllerSchedulerOperationZipappBuildError,
        match="already exists",
    ):
        build_controller_scheduler_operation_zipapp_v01(REPOSITORY_ROOT, output)
    assert output.read_bytes() == b"existing"


def test_gateway_builder_has_direct_cli(tmp_path: Path) -> None:
    output = tmp_path / "gateway.pyz"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.ambit.controller_scheduler_operation_zipapp",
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
