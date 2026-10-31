from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_slurm_plugin_layout_probe_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_probe_is_single_node_read_only_and_requires_explicit_canary() -> None:
    text = _text()
    assert "hosts: compute" in text
    assert "ansible_play_hosts_all | length == 1" in text
    assert "ambit_distributed_plugin_probe_expected_node" in text
    assert "become: true" in text
    assert "changed_when: false" in text
    assert "any_errors_fatal: true" in text
    for forbidden in (
        "ansible.builtin.copy",
        "ansible.builtin.file",
        "ansible.builtin.systemd",
        "ansible.builtin.service",
        "state: restarted",
        "state: reloaded",
        "daemon_reload",
        "ansible.builtin.shell",
    ):
        assert forbidden not in text


def test_probe_observes_plugstack_effective_config_and_slurmd() -> None:
    text = _text()
    assert "ambit_distributed_plugin_probe_slurm_root: /etc/slurm" in text
    assert 'ambit_distributed_plugin_probe_slurm_root }}/plugstack.conf"' in text
    assert 'ambit_distributed_plugin_probe_slurm_root }}/plugstack.conf.d"' in text
    assert "follow: false" in text
    assert "checksum_algorithm: sha256" in text
    assert "scontrol" in text
    assert "show" in text
    assert "config" in text
    assert "systemctl" in text
    assert "slurmd.service" in text
    assert "PlugStackConfig" in text
    assert "PluginDir" in text
    assert "plugstack_sha256=" in text


def test_ansible_accepts_plugin_layout_probe_syntax_when_available() -> None:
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
