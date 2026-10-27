from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from src.ambit.production_distributed_launch_daemon_zipapp import (
    ProductionDistributedLaunchDaemonZipappError,
    build_production_distributed_launch_daemon_zipapp_v01,
)


ROOT = Path(__file__).resolve().parents[2]


def test_launch_daemon_zipapp_is_reproducible_and_executable(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"
    first_digest = build_production_distributed_launch_daemon_zipapp_v01(
        ROOT, first
    )
    second_digest = build_production_distributed_launch_daemon_zipapp_v01(
        ROOT, second
    )
    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest
    result = subprocess.run(
        [sys.executable, str(first), "--help"],
        capture_output=True, check=False, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "coordinator" in result.stdout
    assert "node" in result.stdout
    assert "supervisor-serve" in result.stdout
    assert "configure-service" in result.stdout


def test_launch_daemon_zipapp_refuses_replacement(tmp_path: Path) -> None:
    output = tmp_path / "daemon.pyz"
    output.write_bytes(b"occupied")
    with pytest.raises(
        ProductionDistributedLaunchDaemonZipappError,
        match="already exists",
    ):
        build_production_distributed_launch_daemon_zipapp_v01(ROOT, output)
