from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (
    ROOT
    / "deploy/ansible/run_production_native_launch_failure_diagnostics_v01.sh"
)


def source() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_wrapper_uses_only_the_approved_ansible_and_read_only_diagnostic() -> None:
    text = source()
    assert "run_white_lion_ansible.sh" in text
    assert "production_native_launch_failure_diagnostics_v01.yml" in text
    assert "ambit_native_launch_diagnostic_expected_nodes" in text
    assert "ambit_native_launch_diagnostic_job_id" in text
    assert "ambit_native_launch_diagnostic_step_number" in text
    assert "AMBIT_ANSIBLE_LIMIT" in text
    assert "tee" in text
    assert "rg" in text
    assert "temp/ambit-native-launch-job-" in text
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

