from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_native_evidence_transfer_diagnostics_v01.yml"
)


def source() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_diagnostic_is_login_side_exact_and_read_only() -> None:
    text = source()
    assert "hosts: login" in text
    assert "become: true" in text
    assert "inventory_hostname == 'white-lion-login'" in text
    assert "/var/lib/ambit/native-launch-evidence" in text
    assert "ambit_native_transfer_diagnostic_run_id" in text
    assert "ambit_native_transfer_diagnostic_job_id" in text
    assert "ambit_native_transfer_diagnostic_step_number" in text
    assert "ambit_native_transfer_diagnostic_expected_nodes" in text
    assert "changed_when: false" in text
    assert "diagnostic-read-only" in text
    assert "state:" not in text
    assert "copy:" not in text
    assert "file:" not in text
    assert "shell:" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-node(?:-small|[0-9]+)", text)


def test_diagnostic_replays_bounded_transfer_metadata() -> None:
    text = source()
    for value in (
        "transfer-manifest.json",
        "transfer-receipt.json",
        "seal/node-evidence-manifest.json",
        "seal/node-sensor-outcome.json",
        "manifest_sha256",
        "file_count",
        "total_bytes",
        "channels",
        "qualified",
    ):
        assert value in text
    assert "checksum_algorithm: sha256" in text
    assert "slurp:" in text


def test_ansible_accepts_transfer_diagnostic_syntax_when_available() -> None:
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
