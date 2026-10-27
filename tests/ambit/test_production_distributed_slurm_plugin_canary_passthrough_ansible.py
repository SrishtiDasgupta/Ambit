from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_slurm_plugin_canary_passthrough_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_passthrough_is_one_node_explicit_and_content_bound() -> None:
    text = _text()
    assert "ansible_play_hosts_all | length == 1" in text
    assert "ambit_distributed_plugin_passthrough_expected_node" in text
    assert "ambit_distributed_plugin_passthrough_confirm" in text
    assert "ambit_distributed_plugin_passthrough_plugin_sha256" in text
    assert "ambit_distributed_plugin_passthrough_helper_sha256" in text
    assert "ambit_distributed_plugin_passthrough_daemon_sha256" in text
    assert "ambit_distributed_plugin_passthrough_scontrol_sha256" in text
    assert "ambit_distributed_plugin_passthrough_srun_sha256" in text
    assert "checksum_algorithm: sha256" in text
    assert 'mode: "0444"' in text
    assert "item.stat.checksum == item.item.digest" in text


def test_passthrough_temporarily_resumes_and_always_redrains_canary() -> None:
    text = _text()
    resume = text.index("State=RESUME")
    execute = text.index("Execute one pinned non-admitted Slurm step")
    always = text.index("always:")
    drain = text.index("State=DRAIN", always)
    assert resume < execute < always < drain
    assert "Wait for the resumed canary to become idle" in text
    assert "retries: 30" in text
    assert "delay: 2" in text
    assert "State=[^ ]*DRAIN" in text
    assert "state=active-drained-canary" in text


def test_passthrough_executes_exact_unadmitted_workload_as_execution_user() -> None:
    text = _text()
    assert 'become_user: "{{ ambit_distributed_plugin_passthrough_execution_user }}"' in text
    assert "--nodes=1" in text
    assert "--ntasks=1" in text
    assert "--nodelist={{ inventory_hostname }}" in text
    assert "--immediate=30" in text
    assert "ambit_distributed_plugin_passthrough_helper" in text
    assert "--help" in text
    assert "disposition=non-admitted-pass-through" in text
    assert "execution_stderr=" in text
    assert "final_node=" in text


def test_ansible_accepts_passthrough_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
