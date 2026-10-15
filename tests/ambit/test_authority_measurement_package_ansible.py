from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "authority_measurement_package_v01.yml"


def test_measurement_playbook_pins_sources_and_independently_replays() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "ambit_measurement_task_authority_manifest_sha256" in payload
    assert "ambit_measurement_reachability_sha256" in payload
    assert "ambit_measurement_utility_sha256" in payload
    assert "ambit_measurement_runtime_zipapp_sha256" in payload
    assert "ambit_measurement_measurer_sha256" in payload
    assert "--task-authority-manifest-sha256" in payload
    assert "--reachability-sha256" in payload
    assert "--utility-sha256" in payload
    assert "src.ambit.authority_measurement_package_cli" in payload
    assert "measurement_sha256" in payload
    assert "reachability_coverage" in payload
    assert "force: true" not in payload
    assert ".partial" in payload
    runtime_tasks = [
        task
        for task in document[0]["tasks"]
        if "ansible.builtin.command" in task
        and "src.ambit.authority_measurement_package_cli"
        in str(task["ansible.builtin.command"])
    ]
    assert len(runtime_tasks) == 2
    for task in runtime_tasks:
        argv = task["ansible.builtin.command"]["argv"]
        assert task["args"]["chdir"] == "/"
        assert task["environment"]["PYTHONPATH"] == (
            "{{ ambit_measurement_runtime_zipapp }}"
        )
        for flag in (
            "--projector",
            "--assembler",
            "--evaluator",
            "--reconstructor",
            "--measurer",
        ):
            assert flag in argv


def test_ansible_accepts_measurement_playbook_syntax_when_available() -> None:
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
