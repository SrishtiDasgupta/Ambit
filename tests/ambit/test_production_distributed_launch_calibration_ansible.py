from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


PLAYBOOK = (
    Path(__file__).parents[2]
    / "deploy/ansible/production_distributed_launch_calibration_v01.yml"
)


def test_calibration_is_single_node_replayable_and_preregistered() -> None:
    text = PLAYBOOK.read_text()
    assert "ansible_play_hosts_all == ['white-lion-node3']" in text
    assert "[1, 2, 4, 8, 16]" in text
    assert "minimum_repetitions | int >= 10" in text
    assert "production_distributed_launch_calibration_cli" in text
    assert "--expected-topology" in text
    assert "--sample" in text
    assert "--implementation-sha256" in text
    assert "PYTHONPATH" in text
    assert "calibration.svg" not in text
    assert "state: absent" not in text
    assert "rm " not in text


def test_calibration_requires_exact_sources_and_write_once_boundaries() -> None:
    text = PLAYBOOK.read_text()
    assert "item.stat.pw_name == 'root'" in text
    assert "item.stat.mode == '0600'" in text
    assert "item.stat.checksum == item.item.sha256" in text
    assert "destination }}.partial" in text
    assert "not (item.stat.exists | default(false))" in text
    assert "verify" in text


def test_ansible_accepts_calibration_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=PLAYBOOK.parents[2], check=False, capture_output=True,
        text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
