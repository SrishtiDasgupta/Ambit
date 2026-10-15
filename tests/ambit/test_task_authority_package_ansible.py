from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "task_authority_package_v01.yml"


def test_task_authority_playbook_has_closed_inputs_and_semantic_replay() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "ambit_authority_control_sources" in payload
    assert "ambit_authority_contract_sha256" in payload
    assert "ambit_authority_bindings_sha256" in payload
    assert "ambit_authority_observation_assembly_manifest_sha256" in payload
    assert "ambit_authority_observations_sha256" in payload
    assert "--observations-sha256" in payload
    assert "--observation-assembly-manifest-sha256" in payload
    assert "ambit_authority_expected_task_vertex_id" in payload
    assert "ambit_authority_expected_observations" in payload
    assert "ambit_authority_workflow_manifest_sha256" in payload
    assert "ambit_authority_evaluator_sha256" in payload
    assert "ambit_authority_reconstructor_sha256" in payload
    assert "ambit_authority_runtime_zipapp_sha256" in payload
    assert "src.ambit.task_authority_package_cli" in payload
    assert "src.ambit.authority_observation_assembly_package_cli" in payload
    assert "create" in payload
    assert "verify" in payload
    assert "report_sha256" in payload
    assert "unsatisfied_required_rules" in payload
    assert "verification == 'pass'" in payload
    assert "force: true" not in payload
    assert ".partial" in payload
    runtime_tasks = [
        task
        for task in document[0]["tasks"]
        if "ansible.builtin.command" in task
        and "src.ambit.task_authority_package_cli"
        in str(task["ansible.builtin.command"])
    ]
    assert len(runtime_tasks) == 2
    for task in runtime_tasks:
        argv = task["ansible.builtin.command"]["argv"]
        assert task["args"]["chdir"] == "/"
        assert task["environment"]["PYTHONPATH"] == (
            "{{ ambit_authority_runtime_zipapp }}"
        )
        assert "--projector" in argv
        assert "{{ ambit_authority_projector }}" in argv
        assert "--assembler" in argv
        assert "{{ ambit_authority_assembler }}" in argv
    create_argv = runtime_tasks[0]["ansible.builtin.command"]["argv"]
    assert "{{ ambit_authority_observation_assembly }}" in create_argv
    assert "{{ ambit_authority_assembled_observations }}" not in create_argv
    assembly_tasks = [
        task
        for task in document[0]["tasks"]
        if "ansible.builtin.command" in task
        and "src.ambit.authority_observation_assembly_package_cli"
        in str(task["ansible.builtin.command"])
    ]
    assert len(assembly_tasks) == 1
    assert assembly_tasks[0]["args"]["chdir"] == "/"
    assert assembly_tasks[0]["environment"]["PYTHONPATH"] == (
        "{{ ambit_authority_runtime_zipapp }}"
    )


def test_ansible_accepts_task_authority_playbook_syntax_when_available() -> None:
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
