from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "workflow_state_package_v01.yml"


def test_workflow_state_playbook_has_closed_source_and_replay_boundaries() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "ambit_workflow_state_control_sources" in payload
    assert "ambit_workflow_state_source_sha256" in payload
    assert "ambit_workflow_state_source_manifest_sha256" in payload
    assert "ambit_workflow_state_expected_records" in payload
    assert "ambit_workflow_state_reconstructor_sha256" in payload
    assert "ambit_workflow_state_runtime_zipapp_sha256" in payload
    assert "src.ambit.workflow_state_package_cli" in payload
    assert "src.ambit.production_workflow_state_source_cli" in payload
    assert "--coordinator-sha256" in payload
    assert "--source-sha256" in payload
    assert "create" in payload
    assert "verify" in payload
    assert "timeline_sha256" in payload
    assert "verification == 'pass'" in payload
    assert "force: true" not in payload
    assert ".partial" in payload
    runtime_tasks = [
        task
        for task in document[0]["tasks"]
        if "ansible.builtin.command" in task
        and "src.ambit.workflow_state_package_cli"
        in str(task["ansible.builtin.command"])
    ]
    assert len(runtime_tasks) == 2
    for task in runtime_tasks:
        assert task["args"]["chdir"] == "/"
        assert task["environment"]["PYTHONPATH"] == (
            "{{ ambit_workflow_state_runtime_zipapp }}"
        )

    source_replay = next(
        task
        for task in document[0]["tasks"]
        if task["name"]
        == "Independently replay the complete workflow-state source"
    )
    assert source_replay["args"]["chdir"] == "/"
    assert source_replay["environment"]["PYTHONPATH"] == (
        "{{ ambit_workflow_state_runtime_zipapp }}"
    )


def test_ansible_accepts_workflow_state_playbook_syntax_when_available() -> None:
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
