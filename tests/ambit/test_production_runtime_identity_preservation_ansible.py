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
    / "production_runtime_identity_preservation_v01.yml"
)


def test_preservation_replays_runtime_identity_and_every_archived_byte() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "force: true" not in payload
    assert "ambit_runtime_identity_preservation_source_manifest_sha256" in payload

    source_verify = tasks["Semantically replay runtime identity before preservation"]
    assert source_verify["ansible.builtin.command"]["argv"] == [
        "{{ ambit_runtime_identity_preservation_python }}",
        "-m",
        "src.ambit.production_runtime_identity_package_cli",
        "verify",
        "{{ ambit_runtime_identity_preservation_source_root }}",
        "--derivation",
        "{{ ambit_runtime_identity_preservation_derivation }}",
    ]
    assert source_verify["ansible.builtin.command"]["chdir"] == "/"
    assert source_verify["environment"] == (
        "{{ ambit_runtime_identity_preservation_environment }}"
    )
    assert play["vars"]["ambit_runtime_identity_preservation_environment"][
        "PYTHONPATH"
    ] == (
        "{{ ambit_runtime_identity_preservation_runtime_zipapp }}"
    )

    archive = tasks["Archive verified runtime identity without rewriting it"]
    assert "--transform" in archive["ansible.builtin.command"]["argv"]

    archive_verify = tasks["Independently verify every archived identity byte"]
    assert archive_verify["ansible.builtin.command"]["argv"] == [
        "{{ ambit_runtime_identity_preservation_python }}",
        "-m",
        "src.ambit.production_evidence_preservation_cli",
        "{{ ambit_runtime_identity_preservation_partial }}",
        "{{ ambit_runtime_identity_preservation_kind }}",
        "{{ ambit_runtime_identity_preservation_run_id }}",
    ]
    assert archive_verify["ansible.builtin.command"]["chdir"] == "/"
    assert archive_verify["environment"] == source_verify["environment"]


def test_ansible_accepts_runtime_identity_preservation_when_available() -> None:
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
