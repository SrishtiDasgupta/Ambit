from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (
    ROOT
    / "deploy/ansible/run_production_native_evidence_transfer_diagnostics_v01.sh"
)


def source() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_wrapper_uses_approved_ansible_and_retains_output() -> None:
    text = source()
    assert "run_white_lion_ansible.sh" in text
    assert "production_native_evidence_transfer_diagnostics_v01.yml" in text
    assert "AMBIT_ANSIBLE_LIMIT=white-lion-login" in text
    assert "ambit_native_transfer_diagnostic_expected_nodes" in text
    assert "tee" in text
    assert "temp/ambit-native-transfer-job-" in text
    assert "ansible-playbook" not in text
    assert "sudo" not in text


def test_wrapper_rejects_missing_arguments_before_ansible() -> None:
    result = subprocess.run(
        [str(SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "usage:" in result.stderr
