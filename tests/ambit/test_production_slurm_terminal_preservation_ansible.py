from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_slurm_terminal_preservation_v01.yml"
)


def test_preservation_replays_source_and_every_archived_byte() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "src.ambit.production_slurm_terminal_observer_cli" in payload
    assert "src.ambit.production_evidence_preservation_cli" in payload
    assert "source_manifest_sha256" in payload
    assert "sha256sum -c SHA256SUMS" in payload
    assert "force: true" not in payload
    assert ".partial" in payload


def test_ansible_accepts_terminal_preservation_syntax_when_available() -> None:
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
