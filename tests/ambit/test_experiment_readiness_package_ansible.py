from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "experiment_readiness_package_v01.yml"


def test_readiness_playbook_has_closed_source_and_decision_boundaries() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "ambit_readiness_expected_disposition" in payload
    assert "ambit_readiness_runtime_zipapp_sha256" in payload
    assert "ambit_readiness_input_sha256" in payload
    assert "--input-sha256" in payload
    assert "src.ambit.experiment_readiness_package_cli" in payload
    assert "--artifact-source" in payload
    assert "experiment-readiness-decision.json" in payload
    assert "verification == 'pass'" in payload
    assert "force: true" not in payload
    assert ".partial" in payload
    runtime_tasks = [
        task
        for task in document[0]["tasks"]
        if "ansible.builtin.command" in task
        and "src.ambit.experiment_readiness_package_cli"
        in str(task["ansible.builtin.command"])
    ]
    assert len(runtime_tasks) == 2
    for task in runtime_tasks:
        assert task["args"]["chdir"] == "/"
        assert task["environment"]["PYTHONPATH"] == (
            "{{ ambit_readiness_runtime_zipapp }}"
        )


def test_ansible_accepts_readiness_playbook_syntax_when_available() -> None:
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

