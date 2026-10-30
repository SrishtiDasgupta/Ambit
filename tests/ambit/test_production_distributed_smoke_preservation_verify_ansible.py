from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_smoke_preservation_verify_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_verification_is_single_node_read_only_and_source_bound() -> None:
    text = _text()
    assert "ansible_play_hosts_all | length == 1" in text
    assert "src.ambit.production_evidence_preservation_cli" in text
    assert "ambit_distributed_smoke_preservation_verify_python_sha256" in text
    assert "ambit_distributed_smoke_preservation_verify_verifier_sha256" in text
    assert "ambit_distributed_smoke_preservation_verify_verifier_cli_sha256" in text
    assert "changed_when: false" in text
    assert "verification=pass" in text
    assert "state:" not in text
    assert "copy:" not in text
    assert "file:" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_ansible_accepts_verification_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
