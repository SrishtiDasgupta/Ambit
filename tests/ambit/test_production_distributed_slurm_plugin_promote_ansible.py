from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_slurm_plugin_promote_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_promotion_is_exact_cluster_wide_and_rolling() -> None:
    text = _text()
    assert "default('compute')" in text
    assert "serial: 1" in text
    assert "any_errors_fatal: true" in text
    assert "(ansible_play_hosts_all | unique | sort) ==" in text
    assert "(ambit_distributed_plugin_promotion_expected_nodes | unique | sort)" in text
    assert "(ambit_distributed_plugin_promotion_expected_nodes | length) == 16" in text
    assert "actual={{ ansible_play_hosts_all | sort | to_json }}" in text
    assert "ambit_distributed_plugin_promotion_expected_nodes" in text
    assert "promotion_approved | default(false)" in text
    assert "force: false" in text
    assert "mode: '0444'" in text
    assert "state=active-rolling-promotion" in text


def test_promotion_drains_restarts_verifies_and_restores_each_node() -> None:
    text = _text()
    assert "State=DRAIN" in text
    assert "State=RESUME" in text
    assert "systemd_service" in text
    assert "slurmd.service" in text
    assert "is-active" in text
    assert "preserved_initial_drain" in text
    assert "State=[^ ]*DRAIN" in text
    assert "(^| )State=IDLE( |$)" in text
    assert "retries: 30" in text
    assert "delay: 2" in text
    assert "until:" in text


def test_promotion_retry_accepts_only_the_exact_active_boundary() -> None:
    text = _text()
    assert "Refuse a conflicting active plugstack configuration" in text
    assert "active-plugstack" in text
    assert "ambit_distributed_plugin_promotion_active_is_current" in text
    assert "stat.mode == '0444'" in text
    assert "force: false" in text


def test_promotion_upgrade_requires_and_preserves_exact_previous_boundary() -> None:
    text = _text()
    assert "ambit_distributed_plugin_promotion_previous_plugstack_sha256" in text
    assert "Previous active plugstack digest is incomplete" in text
    assert "ambit_distributed_plugin_promotion_active_is_previous" in text
    assert "Preserve exact previous plugstack bytes" in text
    assert "Restore exact previous plugstack after failed upgrade" in text
    assert "previous_active_plugstack" in text
    assert "checksum_algorithm: sha256" in text


def test_promotion_has_per_node_rollback_without_broad_cleanup() -> None:
    text = _text()
    assert "rescue:" in text
    assert "Roll back only the newly published plugstack" in text
    assert "state: absent" in text
    assert "rm " not in text
    assert "shell:" not in text


def test_ansible_accepts_promotion_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)], cwd=ROOT,
        check=False, capture_output=True, text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
