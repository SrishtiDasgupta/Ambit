from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_distributed_smoke_qualification_v01.yml"


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_smoke_qualification_orders_all_four_trusted_phases() -> None:
    text = _text()
    names = (
        "production_distributed_admission_prepare_v01.yml",
        "production_distributed_admission_commit_v01.yml",
        "production_distributed_coordinator_start_v01.yml",
        "production_distributed_smoke_release_v01.yml",
    )
    positions = tuple(text.index(name) for name in names)
    assert positions == tuple(sorted(positions))
    assert "import_playbook" in text
    assert "ambit_distributed_smoke_job_id" in text
    assert "ambit_distributed_smoke_expected_nodes" in text
    assert "ambit_distributed_commit_expected_local_task_count: 1" in text
    assert "ambit_distributed_smoke_prepared_plan_sha256" in text
    assert (
        'ambit_distributed_coordinator_bind_address: '
        '"{{ ambit_distributed_smoke_coordinator_address }}"'
    ) in text
    assert "ambit_distributed_smoke_coordinator_bind_address" not in text
    assert "Cross-node prepared plan disagreement" in text
    assert "ambit_distributed_smoke_channel_preconditions" in text


def test_smoke_qualification_keeps_release_last_and_source_bound() -> None:
    text = _text()
    assert text.rfind("production_distributed_smoke_release_v01.yml") > text.index(
        "production_distributed_coordinator_start_v01.yml"
    )
    assert "ambit_distributed_smoke_provenance_sha256" in text
    assert "ambit_distributed_smoke_daemon_sha256" in text
    assert "ambit_distributed_smoke_helper_sha256" in text
    assert "ambit_distributed_smoke_scontrol_sha256" in text
    assert "ambit_distributed_smoke_systemd_run_sha256" in text
    assert "ambit_distributed_smoke_systemctl_sha256" in text
    assert "ambit_distributed_smoke_ss_sha256" in text
    assert "state: absent" not in text
    assert "rm " not in text


def test_ansible_accepts_smoke_qualification_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)], cwd=ROOT,
        check=False, capture_output=True, text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
