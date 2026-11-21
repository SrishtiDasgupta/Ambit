from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_native_evidence_import_v01.yml"
WRAPPER = ROOT / "deploy/ansible/run_lammps_native_evidence_import_v01.sh"
RECOVERY_PLAYBOOK = (
    ROOT / "deploy/ansible/lammps_native_evidence_import_ownership_recovery_v01.yml"
)
RECOVERY_WRAPPER = (
    ROOT
    / "deploy/ansible/run_lammps_native_evidence_import_ownership_recovery_v01.sh"
)


def test_playbook_is_login_side_source_bound_and_result_neutral() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")
    parsed = yaml.safe_load(text)
    assert parsed[0]["hosts"] == "login"
    assert parsed[0]["become"] is True
    assert "inventory_hostname == 'white-lion-login'" in text
    assert "/var/lib/ambit/native-launch-evidence" in text
    assert "lammps_native_evidence_import_cli" in text
    assert "ambit_lammps_native_import_node_manifests" in text
    assert "checksum_algorithm: sha256" in text
    assert "native-evidence-imported-rank-bound-not-measured" in text
    assert "task_identity_count" in text
    assert "ranks_per_node" in text
    assert "/var/lib/ambit/native-run-registry" in text
    assert "--task-authority-contract-sha256" in text
    assert "--run-plan" in text
    assert "--run-binding" in text
    assert "authority-measured" not in text.replace(
        "native-evidence-imported-rank-bound-not-measured", ""
    )


def test_wrapper_uses_only_canonical_white_lion_entrypoint() -> None:
    text = WRAPPER.read_text(encoding="utf-8")
    assert "run_white_lion_ansible.sh" in text
    assert "AMBIT_ANSIBLE_LIMIT=white-lion-login" in text
    assert "lammps_native_evidence_import_v01.yml" in text
    assert "realpath" in text
    assert "lammps_task_authority_contract_v01.json" in text
    assert "shasum -a 256" in text
    assert "tee" in text
    assert "ansible-playbook" not in text
    assert "sudo" not in text


def test_ansible_accepts_native_import_syntax_when_available() -> None:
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


def test_ownership_recovery_replays_before_metadata_change() -> None:
    text = RECOVERY_PLAYBOOK.read_text(encoding="utf-8")
    parsed = yaml.safe_load(text)

    assert parsed[0]["hosts"] == "white-lion-node3"
    assert "ansible_play_hosts_all | length == 1" in text
    assert "lammps_native_evidence_import_cli" in text
    assert "native-evidence-imported-rank-bound-not-measured" in text
    assert "native-evidence-imported-live-applicability-not-measured" in text
    assert "authority_coverage == 'not-derived'" in text
    assert text.index("Independently replay sealed native import") < text.index(
        "Recover verified native import ownership"
    )
    assert "native-run-plan.json" in text
    assert "native-run-binding.json" in text
    assert "checksum_algorithm: sha256" in text
    assert "recurse: true" in text


def test_ownership_recovery_wrapper_uses_canonical_node3_entrypoint() -> None:
    text = RECOVERY_WRAPPER.read_text(encoding="utf-8")

    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in text
    assert "run_white_lion_ansible.sh" in text
    assert "ansible-playbook" not in text
    assert "regular non-symlink file" in text
