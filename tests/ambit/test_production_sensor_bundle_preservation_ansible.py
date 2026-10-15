from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "production_sensor_bundle_preservation_v01.yml"
)


def test_preservation_replays_bundle_and_every_archived_byte_from_pinned_runtime() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    play = yaml.safe_load(payload)[0]
    tasks = {task["name"]: task for task in play["tasks"]}

    assert "ansible_play_hosts_all | length == 1" in payload
    assert (
        "ambit_bundle_preservation_source_root == "
        "('/var/lib/ambit/production/packages/' ~ "
        "ambit_bundle_preservation_run_id)"
    ) in payload
    assert "checksum_algorithm: sha256" in payload
    assert "force: true" not in payload

    source_verify = tasks["Semantically replay the source bundle before preservation"]
    assert source_verify["ansible.builtin.command"]["argv"] == [
        "{{ ambit_bundle_preservation_python }}",
        "-m",
        "src.ambit.production_sensor_bundle_package_cli",
        "verify",
        "{{ ambit_bundle_preservation_source_root }}",
    ]
    assert source_verify["ansible.builtin.command"]["chdir"] == "/"
    assert source_verify["environment"] == (
        "{{ ambit_bundle_preservation_runtime_environment }}"
    )

    archive_verify = tasks["Independently verify every archived bundle byte"]
    assert archive_verify["ansible.builtin.command"]["argv"] == [
        "{{ ambit_bundle_preservation_python }}",
        "-m",
        "src.ambit.production_evidence_preservation_cli",
        "{{ ambit_bundle_preservation_partial }}",
        "{{ ambit_bundle_preservation_kind }}",
        "{{ ambit_bundle_preservation_run_id }}",
    ]
    assert archive_verify["ansible.builtin.command"]["chdir"] == "/"
    assert archive_verify["environment"] == source_verify["environment"]
    assert play["vars"]["ambit_bundle_preservation_runtime_environment"][
        "PYTHONPATH"
    ] == "{{ ambit_bundle_preservation_runtime_zipapp }}"


def test_ansible_accepts_bundle_preservation_playbook_when_available() -> None:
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
