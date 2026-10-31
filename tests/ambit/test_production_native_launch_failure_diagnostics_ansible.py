from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy/ansible/production_native_launch_failure_diagnostics_v01.yml"
)


def source() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_diagnostic_is_exact_read_only_and_step_scoped() -> None:
    text = source()
    assert "hosts: compute" in text
    assert "ansible_play_hosts_all | sort" in text
    assert "ambit_native_launch_diagnostic_expected_nodes" in text
    assert "ambit_native_launch_diagnostic_job_id" in text
    assert "ambit_native_launch_diagnostic_step_number" in text
    assert "job_{{ ambit_native_launch_diagnostic_job_id }}" in text
    assert "step_{{ ambit_native_launch_diagnostic_step_number }}" in text
    assert "ambit-native-launch-node.service" in text
    assert "ambit-distributed-job-" in text
    assert "supervisor_journal" in text
    assert "changed_when: false" in text
    assert "state:" not in text
    assert "copy:" not in text
    assert "file:" not in text
    assert "shell:" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_diagnostic_reports_bounded_journal_and_retained_records() -> None:
    text = source()
    for value in (
        "/usr/bin/journalctl",
        "--lines=240",
        "--lines=120",
        "coordination_records",
        "runtime_paths",
        "seal_paths",
        "diagnostic-read-only",
    ):
        assert value in text
    assert "ambit_native_launch_diagnostic_journalctl_sha256" in text
    assert "checksum_algorithm: sha256" in text


def test_ansible_accepts_native_launch_diagnostic_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed")
    result = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
