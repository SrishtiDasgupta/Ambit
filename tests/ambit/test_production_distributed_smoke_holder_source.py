from __future__ import annotations

import stat
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = (
    ROOT / "deploy/ansible/run_production_distributed_smoke_holder_v01.sh"
)
HOLDER = ROOT / "deploy/ansible/production_distributed_smoke_holder_v01.sh"


def test_launcher_requests_one_exact_multi_node_allocation() -> None:
    text = LAUNCHER.read_text(encoding="utf-8")
    assert '[[ "$#" -ne 3 ]]' in text
    assert "NODE_CSV" in text
    assert "white-lion-node" in text
    assert "duplicate node" in text
    assert "declare -A" not in text
    assert "/usr/bin/sbatch" in text
    assert "--parsable" in text
    assert "--export=NIL" in text
    assert '--nodes="$node_count"' in text
    assert '--ntasks="$node_count"' in text
    assert "--ntasks-per-node=1" in text
    assert '--nodelist="$node_csv"' in text
    assert "production_distributed_smoke_holder_v01.sh" in text
    assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755


def test_holder_waits_before_creating_exact_step_zero() -> None:
    text = HOLDER.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n")
    assert "set -eu" in text
    assert "SLURM_JOB_ID" in text
    assert "SLURM_JOB_NODELIST" in text
    assert "allocation-release" in text
    assert "holder-ready" in text
    assert "/usr/bin/srun" in text
    assert "--exact" in text
    assert "--nodes=\"$node_count\"" in text
    assert "--ntasks=\"$node_count\"" in text
    assert "--ntasks-per-node=1" in text
    assert "/usr/bin/sleep" in text
    assert "eval " not in text
    assert "rm " not in text
    assert stat.S_IMODE(HOLDER.stat().st_mode) == 0o755


def test_launcher_rejects_missing_arguments_before_submission() -> None:
    completed = subprocess.run(
        [str(LAUNCHER)], check=False, capture_output=True, text=True
    )
    assert completed.returncode == 2
    assert "usage:" in completed.stderr
