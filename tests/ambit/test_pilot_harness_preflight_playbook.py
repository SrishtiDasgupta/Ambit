from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = REPOSITORY_ROOT / "deploy" / "ansible" / "pilot_harness_preflight_v01.yml"


def playbook_text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_playbook_is_inventory_neutral_synchronous_and_root_owned() -> None:
    text = playbook_text()

    assert (
        'hosts: "{{ ambit_pilot_target_group | default('
        "'ambit_pilot_nodes') }}\""
    ) in text
    assert "gather_facts: false" in text
    assert "become: true" in text
    assert "become_user: root" in text
    assert "strategy: linear" in text
    assert "serial:" not in text
    assert "async:" not in text
    assert "poll:" not in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_playbook_stages_and_hashes_each_run_specific_input() -> None:
    text = playbook_text()
    roles = ("harness", "deployment_plan", "batch_plan", "collector", "bpf_object")

    for role in roles:
        assert f"ambit_pilot_source_{role}" in text
        assert f"ambit_pilot_{role}_sha256" in text
    assert "ambit_pilot_python_interpreter_path" in text
    assert "ambit_pilot_python_interpreter_sha256" in text
    filesystem_roles = ("filesystem_plan", "filesystem_collector", "filesystem_bpf_object")
    for role in filesystem_roles:
        assert f"ambit_pilot_source_{role}" in text
        assert f"ambit_pilot_{role}_sha256" in text
    assert text.count("ansible.builtin.copy:") == len(roles) + len(filesystem_roles)
    assert text.count("remote_src: true") == len(roles) + len(filesystem_roles)
    assert text.count("checksum_algorithm: sha256") == len(roles) + 2
    assert text.count("owner: root") >= len(roles)
    assert text.count("group: root") >= len(roles)
    assert 'mode: "0400"' in text
    assert 'mode: "0444"' in text
    assert 'mode: "0555"' in text
    assert "Verify every staged filesystem channel input" in text
    assert text.count("when: ambit_pilot_coordinate_command == 'coordinate-job-v02'") >= 5


def test_playbook_runs_only_the_preflight_command_and_retains_evidence() -> None:
    text = playbook_text()

    assert "ansible.builtin.command:" in text
    assert "argv:" in text
    assert '"preflight"' in text
    assert '"--deployment-plan"' in text
    assert '"--deployment-plan-sha256"' in text
    assert "ambit_pilot_preflight_result" in text
    for forbidden in (
        "ansible.builtin.shell",
        "ignore_errors",
        "sbatch",
        "srun",
        "systemd",
        "state: absent",
    ):
        assert forbidden not in text


def test_playbook_validates_external_inputs_before_creating_directories() -> None:
    text = playbook_text()

    assert "Validate the complete external input boundary" in text
    assert "Create protected pilot parent directories" in text
    assert text.index("Validate the complete external input boundary") < text.index(
        "Create protected pilot parent directories"
    )
    assert "ambit_pilot_run_id is match" in text
    assert "ambit_pilot_deployment_plan_sha256 is match" in text
    assert "ambit_pilot_batch_plan_sha256 is match" in text
    assert "ambit_pilot_python_interpreter_sha256 is match" in text


def test_ansible_accepts_the_playbook_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")

    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert completed.returncode == 0, completed.stderr
