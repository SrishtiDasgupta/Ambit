from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_slurm_plugin_cluster_passthrough_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_cluster_passthrough_is_exact_rolling_and_content_bound() -> None:
    text = _text()
    assert "default('compute')" in text
    assert "serial: 1" in text
    assert "any_errors_fatal: true" in text
    assert "(ansible_play_hosts_all | unique | sort) ==" in text
    assert "(ambit_distributed_plugin_cluster_passthrough_expected_nodes | length) == 16" in text
    assert "ambit_distributed_plugin_cluster_passthrough_approved" in text
    assert "ambit_distributed_plugin_cluster_passthrough_plugin_sha256" in text
    assert "ambit_distributed_plugin_cluster_passthrough_helper_sha256" in text
    assert "ambit_distributed_plugin_cluster_passthrough_daemon_sha256" in text
    assert "checksum_algorithm: sha256" in text


def test_cluster_passthrough_runs_one_pinned_non_admitted_step_per_node() -> None:
    text = _text()
    assert "--nodes=1" in text
    assert "--ntasks=1" in text
    assert "--nodelist={{ inventory_hostname }}" in text
    assert "--immediate=30" in text
    assert "--time=00:02:00" in text
    assert "--help" in text
    assert "disposition=non-admitted-pass-through" in text


def test_cluster_passthrough_restores_initial_scheduler_class() -> None:
    text = _text()
    assert "State=RESUME" in text
    assert "State=DRAIN" in text
    assert "when: ambit_distributed_plugin_cluster_passthrough_was_drained" in text
    assert "retries: 30" in text
    assert "delay: 2" in text
    assert "always:" in text
    assert "preserved_initial_drain" in text
    assert "shell:" not in text


def test_ansible_accepts_cluster_passthrough_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)], cwd=ROOT,
        check=False, capture_output=True, text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
