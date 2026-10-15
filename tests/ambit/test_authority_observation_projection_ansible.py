from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/authority_observation_projection_v01.yml"


def test_projection_playbook_has_closed_source_and_replay_boundary() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)
    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "['canonical', 'filesystem', 'network']" in payload
    assert "ambit_authority_projection_operations_sha256" in payload
    assert "ambit_authority_projection_bindings_sha256" in payload
    assert "ambit_authority_projection_runtime_zipapp_sha256" in payload
    assert "ambit_authority_projection_projector_sha256" in payload
    assert "--operation-stream-sha256" in payload
    assert "--operation-bindings-sha256" in payload
    assert payload.count(
        "src.ambit.authority_observation_projection_package_cli"
    ) == 2
    assert payload.count("chdir: /") == 2
    assert "not item.stat.islnk" in payload
    assert "manifest_sha256" in payload
    assert "force: true" not in payload


def test_ansible_accepts_projection_playbook_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
