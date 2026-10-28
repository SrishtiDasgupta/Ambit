from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_distributed_smoke_release_v01.yml"


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_release_targets_one_coordinator_and_exact_live_allocation() -> None:
    text = _text()
    assert "ansible_play_hosts_all == [ambit_distributed_smoke_release_coordinator_node]" in text
    assert "ambit_distributed_smoke_release_scontrol_sha256" in text
    assert "JobState=RUNNING" in text
    assert "NodeList=([^ ]+)" in text
    assert "- >-\n            ambit_distributed_smoke_release_job.stdout is search" in text
    assert "show\n          - hostnames" in text
    assert "ambit_distributed_smoke_release_expected_nodes" in text
    assert "listener-active-allocation-held" not in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_release_requires_active_coordinator_and_write_once_holder_boundary() -> None:
    text = _text()
    assert "is-active" in text
    assert "ambit-distributed-coordinator-" in text
    assert "holder-ready" in text
    assert "allocation-release" in text
    assert "allocation-release.candidate" in text
    assert "become_user: \"{{ ambit_distributed_smoke_release_execution_user }}\"" in text
    assert "/usr/bin/install" in text
    assert "/usr/bin/mv" in text
    assert "--no-clobber" in text
    assert "stdin_add_newline: true" in text
    assert "coordinator-timing.json" in text
    assert "verify-timing" in text
    assert "disposition == 'authorized'" in text
    assert "terminal_stage == 'launch-authorized'" in text
    assert "rm " not in text
    assert "shell:" not in text


def test_release_wait_is_bounded_and_reports_content_identity() -> None:
    text = _text()
    assert "completion_timeout_seconds | int >= 1" in text
    assert "completion_timeout_seconds | int <= 300" in text
    assert "retries: \"{{ ambit_distributed_smoke_release_completion_timeout_seconds | int }}\"" in text
    assert "delay: 1" in text
    assert "timing_sha256=" in text
    assert "state=authorized-smoke-complete" in text
    assert "verification=pass" in text


def test_ansible_accepts_smoke_release_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)], cwd=ROOT,
        check=False, capture_output=True, text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
