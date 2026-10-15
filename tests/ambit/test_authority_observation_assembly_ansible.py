from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]


def test_authority_assembly_playbook_has_closed_replay_boundary() -> None:
    payload = (
        ROOT / "deploy/ansible/authority_observation_assembly_v01.yml"
    ).read_text(encoding="utf-8")
    assert "hosts: \"{{ ambit_authority_assembly_hosts" in payload
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "ambit_authority_assembly_canonical_manifest_sha256" in payload
    assert "ambit_authority_assembly_filesystem_manifest_sha256" in payload
    assert "ambit_authority_assembly_network_manifest_sha256" in payload
    assert "ambit_authority_assembly_runtime_zipapp_sha256" in payload
    assert "ambit_authority_assembly_projector_sha256" in payload
    assert "ambit_authority_assembly_assembler_sha256" in payload
    assert "not item.stat.islnk" in payload
    assert "src.ambit.authority_observation_assembly_package_cli" in payload
    assert payload.count("src.ambit.authority_observation_assembly_package_cli") == 2
    assert "chdir: /" in payload
    assert 'PYTHONDONTWRITEBYTECODE: "1"' in payload
    assert "ambit_authority_assembly_expected_run_id" in payload
    assert "ambit_authority_assembly_expected_contract_task_id" in payload
    assert "ambit_authority_assembly_expected_task_vertex_id" in payload
    assert "ambit_authority_assembly_expected_observations" in payload
    assert "manifest_sha256" in payload
    assert "recurse: true" in payload

    document = yaml.safe_load(payload)
    assert isinstance(document, list) and len(document) == 1


def test_ansible_accepts_authority_assembly_playbook_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [
            executable,
            "--syntax-check",
            str(ROOT / "deploy/ansible/authority_observation_assembly_v01.yml"),
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr

