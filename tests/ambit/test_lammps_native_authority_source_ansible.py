from __future__ import annotations

import subprocess
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_native_authority_source_v01.yml"
WRAPPER = ROOT / "deploy/ansible/run_lammps_native_authority_source_v01.sh"


def test_playbook_binds_nonstream_sources_without_claiming_g9() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")
    parsed = yaml.safe_load(text)
    assert parsed[0]["hosts"] == "login"
    assert parsed[0]["become"] is True
    assert "inventory_hostname == 'white-lion-login'" in text
    assert "lammps_native_authority_source_cli" in text
    assert "ambit_lammps_native_authority_scheduler_operations" in text
    assert "ambit_lammps_native_authority_scheduler_operation_root" in text
    assert "authority-nonstream-sources-qualified" in text
    assert "stream-normalization-pending" in text
    assert "authority-measurement-qualified" not in text


def test_wrapper_uses_canonical_white_lion_entrypoint_and_retains_output() -> None:
    text = WRAPPER.read_text(encoding="utf-8")
    assert "run_white_lion_ansible.sh" in text
    assert "AMBIT_ANSIBLE_LIMIT=white-lion-login" in text
    assert "realpath" in text
    assert "tee" in text
    assert "ansible-playbook" not in text
    assert "sudo" not in text


def test_wrapper_rejects_missing_arguments() -> None:
    result = subprocess.run(
        [str(WRAPPER)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "usage:" in result.stderr
