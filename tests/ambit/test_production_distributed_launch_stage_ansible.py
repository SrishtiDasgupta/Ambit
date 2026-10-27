from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_distributed_launch_stage_v01.yml"


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_staging_is_cluster_wide_root_owned_and_fail_closed() -> None:
    text = _text()
    assert 'hosts: "{{ ambit_distributed_launch_target_group | default(' in text
    assert "become: true" in text
    assert "become_user: root" in text
    assert "strategy: linear" in text
    assert "any_errors_fatal: true" in text
    assert "ambit_distributed_launch_activate | default(false)" in text
    assert "checksum_algorithm: sha256" in text
    assert "remote_src: true" in text
    assert "force: false" in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_candidate_is_outside_slurm_configuration_and_never_activated() -> None:
    text = _text()
    assert "/var/lib/ambit/deployment/distributed-launch/" in text
    assert "plugstack.conf.candidate" in text
    assert "required {{ ambit_distributed_launch_plugin }}" in text
    assert "helper={{ ambit_distributed_launch_helper }}" in text
    assert "daemon={{ ambit_distributed_launch_daemon }}" in text
    assert "coordination-root={{ ambit_distributed_launch_coordination_root }}" in text
    for forbidden in (
        "ansible.builtin.systemd",
        "ansible.builtin.service",
        "daemon_reload",
        "slurmctld",
        "slurmd",
        "state: restarted",
        "state: reloaded",
        "dest: /etc/slurm",
    ):
        assert forbidden not in text


def test_release_path_is_content_addressed_and_artifacts_are_immutable() -> None:
    text = _text()
    assert (
        "/opt/ambit/distributed-launch/"
        "{{ ambit_distributed_launch_provenance_sha256 }}"
    ) in text
    assert "ambit-distributed-launch-spank-v01.so" in text
    assert "ambit-slurm-launch-hook-v01.pyz" in text
    assert "ambit-distributed-launch-daemon-v01.pyz" in text
    assert text.count('mode: "0555"') >= 6
    assert "item.stat.pw_name == 'root'" in text
    assert "item.stat.checksum == item.item.digest" in text


def test_ansible_accepts_staging_playbook_syntax_when_available() -> None:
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
