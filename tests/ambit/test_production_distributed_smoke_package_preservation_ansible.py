from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_smoke_package_preservation_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_preservation_is_single_node_source_bound_and_atomic() -> None:
    text = _text()
    assert "ansible_play_hosts_all | length == 1" in text
    assert "ambit_distributed_smoke_preservation_source_manifest_sha256" in text
    assert "ambit_distributed_smoke_preservation_semantic_manifest_sha256" in text
    assert "src.ambit.production_distributed_capture_package_cli" in text
    assert "src.ambit.production_evidence_preservation_cli" in text
    assert "--transform" in text
    assert ".partial" in text
    assert "/usr/bin/mv" in text
    assert "force: false" in text
    assert "state: absent" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_preservation_replays_semantics_and_every_archived_byte() -> None:
    text = _text()
    for value in (
        "semantic/SHA256SUMS",
        "--plan-sha256",
        "archive_sha256",
        "source_manifest_sha256",
        "verification=pass",
        "archived_files=",
        "recurse: true",
    ):
        assert value in text


def test_ansible_accepts_preservation_syntax_when_available() -> None:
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
