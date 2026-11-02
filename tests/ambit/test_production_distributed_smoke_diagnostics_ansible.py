from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_distributed_smoke_diagnostics_v01.yml"


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_diagnostic_is_single_node_read_only_and_exact_attempt_bound() -> None:
    text = _text()
    assert (
        "ansible_play_hosts_all == "
        "[ambit_distributed_smoke_diagnostic_coordinator_node]"
    ) in text
    assert "ambit_distributed_smoke_diagnostic_run_id" in text
    assert "ambit_distributed_smoke_diagnostic_job_id" in text
    assert "ambit_distributed_smoke_diagnostic_evidence_owner" in text
    assert "changed_when: false" in text
    assert "state:" not in text
    assert "copy:" not in text
    assert "file:" not in text
    assert "shell:" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_diagnostic_reports_coordinator_timing_and_both_terminal_streams() -> None:
    text = _text()
    for value in (
        "coordinator-timing.json",
        "coordinator.stdout",
        "coordinator.stderr",
        "holder-stdout",
        "holder-stderr",
        "ansible.builtin.slurp",
        "verification: pass",
    ):
        assert value in text


def test_ansible_accepts_distributed_smoke_diagnostic_syntax_when_available() -> None:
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
            "ambit_distributed_smoke_diagnostic_coordinator_node=localhost",
            str(PLAYBOOK),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
