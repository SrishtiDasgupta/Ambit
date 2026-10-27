from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_node_service_preflight_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_preflight_is_cluster_wide_root_owned_and_cannot_activate() -> None:
    text = _text()
    assert "default('compute')" in text
    assert "become: true" in text
    assert "become_user: root" in text
    assert "any_errors_fatal: true" in text
    assert "preflight_activate | default(false)" in text
    assert "configure-service" in text
    assert "--help" in text
    assert "activation=disabled" in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_preflight_checks_exact_systemd_and_content_addressed_release() -> None:
    text = _text()
    assert "/usr/bin/systemd-run" in text
    assert "/usr/bin/systemctl" in text
    assert "checksum_algorithm: sha256" in text
    assert "item.stat.pw_name == 'root'" in text
    assert "ambit-distributed-launch-daemon-v01.pyz" in text
    assert "plugstack.conf.candidate" in text
    assert "daemon={{ ambit_distributed_service_preflight_daemon }}" in text
    for forbidden in (
        "ansible.builtin.systemd",
        "ansible.builtin.service",
        "daemon_reload",
        "state: restarted",
        "state: reloaded",
        "dest: /etc/slurm",
    ):
        assert forbidden not in text


def test_ansible_accepts_preflight_syntax_when_available() -> None:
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
