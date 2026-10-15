from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/authority_operation_binding_v01.yml"


def test_binding_launcher_replays_upstream_sources_and_derived_package() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)
    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "ambit_authority_binding_normalization_manifest_sha256" in payload
    assert "ambit_authority_binding_operations_sha256" in payload
    assert "ambit_authority_binding_projection_sha256" in payload
    assert "ambit_authority_binding_runtime_zipapp_sha256" in payload
    assert "ambit_authority_binding_normalizer_sha256" in payload
    assert "ambit_authority_binding_binder_sha256" in payload
    assert payload.count(
        "src.ambit.production_operation_normalization_package_cli"
    ) == 1
    assert payload.count(
        "src.ambit.authority_operation_binding_package_cli"
    ) == 2
    assert payload.count("chdir: /") == 3
    assert "--operations-sha256" in payload
    assert "--task-projection-sha256" in payload
    assert "expected_confirmed" in payload
    assert "expected_unresolved" in payload
    assert "force: true" not in payload


def test_binding_launcher_transfers_ownership_only_after_replay() -> None:
    document = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    names = [task["name"] for task in document[0]["tasks"]]
    assert names.index(
        "Require matching authority operation binding replay"
    ) < names.index("Transfer authority operation binding package ownership")


def test_ansible_accepts_binding_playbook_syntax_when_available() -> None:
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
