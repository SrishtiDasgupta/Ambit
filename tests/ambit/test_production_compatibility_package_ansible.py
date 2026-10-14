from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = (
    ROOT / "deploy" / "ansible" / "production_compatibility_package_v01.yml"
)


def test_compatibility_playbook_closes_seven_channel_and_control_boundaries() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "ambit_compatibility_control_sources" in payload
    assert "ambit_compatibility_required_control_paths" in payload
    assert "ambit_compatibility_binding_roots" in payload
    for channel in (
        "process-lifecycle",
        "filesystem",
        "network-service",
        "credential-context",
        "slurm",
        "apptainer",
        "device-accelerator",
    ):
        assert channel in payload
    assert "--node" in payload
    assert "--normalizer" in payload
    assert "--contract-evaluator" in payload
    assert "src.ambit.production_compatibility_package_cli" in payload
    assert "--verify-existing" in payload
    assert "channels == 7" in payload
    assert "verification == 'pass'" in payload
    assert "force: true" not in payload
    assert ".partial" in payload


def test_ansible_accepts_compatibility_playbook_syntax_when_available() -> None:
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
