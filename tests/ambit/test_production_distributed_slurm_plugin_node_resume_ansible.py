from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy/ansible/production_distributed_slurm_plugin_node_resume_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_resume_is_one_node_explicit_and_content_bound() -> None:
    text = _text()
    assert "ansible_play_hosts_all | length == 1" in text
    assert "ambit_distributed_plugin_resume_expected_node" in text
    assert "ambit_distributed_plugin_resume_approved" in text
    assert "ambit_distributed_plugin_resume_plugin_sha256" in text
    assert "ambit_distributed_plugin_resume_helper_sha256" in text
    assert "ambit_distributed_plugin_resume_daemon_sha256" in text
    assert "checksum_algorithm: sha256" in text
    assert "AMBIT-distributed-plugin-cluster-pass-through" in text


def test_resume_changes_only_scheduler_state_and_waits_for_idle() -> None:
    text = _text()
    assert "State=RESUME" in text
    assert "State=DRAIN" not in text
    assert "state: absent" not in text
    assert "systemd_service" not in text
    assert "retries: 30" in text
    assert "delay: 2" in text
    assert "state=active-idle" in text
    assert "verification=pass" in text


def test_ansible_accepts_node_resume_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)], cwd=ROOT,
        check=False, capture_output=True, text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
