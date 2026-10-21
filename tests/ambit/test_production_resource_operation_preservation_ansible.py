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
    / "production_resource_operation_preservation_v01.yml"
)


def test_preservation_replays_resource_operations_and_every_archived_byte() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "force: true" not in payload
    assert "ambit_resource_preservation_source_manifest_sha256" in payload
    assert "ambit_resource_preservation_channel in ['filesystem', 'network-service']" in payload

    source_verify = tasks[
        "Semantically replay resource operation package before preservation"
    ]
    assert source_verify["ansible.builtin.command"]["argv"] == [
        "{{ ambit_resource_preservation_python }}",
        "-m",
        "src.ambit.production_resource_operation_package_cli",
        "verify",
        "{{ ambit_resource_preservation_source_root }}",
        "--normalizer",
        "{{ ambit_resource_preservation_normalizer }}",
        "--binder",
        "{{ ambit_resource_preservation_binder }}",
    ]
    assert source_verify["ansible.builtin.command"]["chdir"] == "/"
    assert source_verify["environment"] == (
        "{{ ambit_resource_preservation_environment }}"
    )
    assert play["vars"]["ambit_resource_preservation_environment"][
        "PYTHONPATH"
    ] == "{{ ambit_resource_preservation_runtime_zipapp }}"

    archive = tasks["Archive verified resource package without rewriting it"]
    assert "--transform" in archive["ansible.builtin.command"]["argv"]

    archive_verify = tasks["Independently verify every archived resource byte"]
    assert archive_verify["ansible.builtin.command"]["argv"] == [
        "{{ ambit_resource_preservation_python }}",
        "-m",
        "src.ambit.production_evidence_preservation_cli",
        "{{ ambit_resource_preservation_partial }}",
        "{{ ambit_resource_preservation_kind }}",
        "{{ ambit_resource_preservation_run_id }}",
    ]
    assert archive_verify["ansible.builtin.command"]["chdir"] == "/"
    assert archive_verify["environment"] == source_verify["environment"]


def test_ansible_accepts_resource_preservation_when_available() -> None:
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
