from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_node_failure_diagnostics_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_diagnostic_is_exact_two_node_read_only_and_source_bound() -> None:
    text = _text()
    assert "ambit_distributed_node_diagnostic_expected_nodes" in text
    assert "ansible_play_hosts_all | sort" in text
    assert "ambit_distributed_node_diagnostic_run_id" in text
    assert "ambit_distributed_node_diagnostic_job_id" in text
    assert "ambit_distributed_node_diagnostic_systemctl_sha256" in text
    assert "ambit_distributed_node_diagnostic_journalctl_sha256" in text
    assert "changed_when: false" in text
    assert "state:" not in text
    assert "copy:" not in text
    assert "file:" not in text
    assert "shell:" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_diagnostic_reports_unit_journal_and_exact_spool_boundaries() -> None:
    text = _text()
    for value in (
        "ambit-distributed-job-",
        "node-service.json",
        "supervisor.sock",
        "capture-ready.",
        "capture-failure.",
        "capture-failure-evidence.",
        "supervisor-failure-evidence.",
        "node-timing.",
        "/usr/bin/systemctl",
        "/usr/bin/journalctl",
        "--no-pager",
        "--output=cat",
        "verification: pass",
    ):
        assert value in text


def test_ansible_accepts_node_failure_diagnostic_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)], cwd=ROOT,
        check=False, capture_output=True, text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
