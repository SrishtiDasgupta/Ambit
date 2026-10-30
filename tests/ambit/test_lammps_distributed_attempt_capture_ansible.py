from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy/ansible/lammps_distributed_attempt_capture_v01.yml"
)
LAUNCHER = (
    ROOT / "deploy/ansible/run_lammps_distributed_attempt_capture_v01.sh"
)


def source() -> str:
    assert PLAYBOOK.is_file(), f"required capture playbook is missing: {PLAYBOOK}"
    return PLAYBOOK.read_text(encoding="utf-8")


def test_capture_discovers_only_a_replay_verified_submit_operation() -> None:
    text = source()
    plays = list(yaml.safe_load_all(text))

    assert plays
    assert "{{ ambit_lammps_capture_workspace }}/scheduler-operations" in text
    assert "discover-submit" in text
    assert "ambit_lammps_capture_batch_script" in text
    assert "ambit_lammps_capture_gateway" in text
    assert "ambit_lammps_capture_gateway_sha256" in text
    assert "src.ambit.controller_scheduler_operation_cli" not in text
    assert "claimed_submitted_job_id" in text
    assert "operation == 'submit'" in text
    assert "outcome == 'succeeded'" in text
    assert "ambit_lammps_capture_expected_node" in text
    assert "ambit_lammps_capture_release_root" in text


def test_capture_reuses_qualified_admission_and_coordinator_boundaries() -> None:
    text = source()

    for name in (
        "production_distributed_admission_prepare_v01.yml",
        "production_distributed_admission_commit_v01.yml",
        "production_distributed_coordinator_start_v01.yml",
        "production_distributed_allocation_release_v01.yml",
    ):
        assert name in text
    assert "state: absent" not in text
    assert "ansible.builtin.shell:" not in text
    assert "ansible.builtin.raw:" not in text
    assert "/usr/bin/rm" not in text
    assert " rm " not in text


def test_launcher_requires_two_profiles_and_one_exact_node() -> None:
    assert LAUNCHER.is_file(), f"required capture launcher is missing: {LAUNCHER}"
    text = LAUNCHER.read_text(encoding="utf-8")

    assert 'if [[ "$#" -ne 3 ]]' in text
    assert 'expected_node="$3"' in text
    assert 'AMBIT_ANSIBLE_LIMIT="$expected_node"' in text
    assert '"@$static_profile"' in text
    assert '"@$attempt_profile"' in text
    assert '"$script_dir/run_white_lion_ansible.sh"' in text
    assert "ansible-playbook" not in text


def test_ansible_accepts_lammps_capture_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr

