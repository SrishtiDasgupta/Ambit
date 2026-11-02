from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy/ansible/production_distributed_allocation_release_v01.yml"
)


def source() -> str:
    assert PLAYBOOK.is_file(), f"required release playbook is missing: {PLAYBOOK}"
    return PLAYBOOK.read_text(encoding="utf-8")


def test_release_is_single_node_write_once_and_coordinator_gated() -> None:
    text = source()
    play = yaml.safe_load(text)[0]

    assert play["gather_facts"] is False
    assert "ansible_play_hosts_all == [ambit_distributed_release_coordinator_node]" in text
    assert "systemctl" in text
    assert "is-active" in text
    assert "JobState=RUNNING" in text
    assert "--no-clobber" in text
    assert "allocation release was already published" in text
    assert "state: absent" not in text
    assert "ansible.builtin.shell:" not in text
    assert "ansible.builtin.raw:" not in text
    assert "/usr/bin/rm" not in text
    assert " rm " not in text


def test_ansible_accepts_allocation_release_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [
            executable,
            "--syntax-check",
            "-i",
            "localhost,",
            "-e",
            "ambit_distributed_release_target_group=localhost",
            str(PLAYBOOK),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr

