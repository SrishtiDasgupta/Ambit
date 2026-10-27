from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from src.ambit.production_distributed_slurm_hook_zipapp import (
    ProductionDistributedSlurmHookZipappError,
    build_production_distributed_slurm_hook_zipapp_v01,
)


ROOT = Path(__file__).resolve().parents[2]


def test_hook_helper_zipapp_is_reproducible_and_executable(tmp_path: Path) -> None:
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"
    first_digest = build_production_distributed_slurm_hook_zipapp_v01(ROOT, first)
    second_digest = build_production_distributed_slurm_hook_zipapp_v01(ROOT, second)

    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest
    result = subprocess.run(
        [sys.executable, str(first), "--help"],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "post-fork" in result.stdout
    assert "authorize" in result.stdout


def test_hook_helper_zipapp_refuses_replacement(tmp_path: Path) -> None:
    output = tmp_path / "helper.pyz"
    output.write_bytes(b"occupied")
    with pytest.raises(
        ProductionDistributedSlurmHookZipappError,
        match="already exists",
    ):
        build_production_distributed_slurm_hook_zipapp_v01(ROOT, output)
