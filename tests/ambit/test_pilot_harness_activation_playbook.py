from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = REPOSITORY_ROOT / "deploy" / "ansible" / "pilot_harness_activate_v01.yml"


def playbook_text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_activation_is_inventory_neutral_root_owned_and_cluster_wide() -> None:
    text = playbook_text()

    assert (
        'hosts: "{{ ambit_pilot_target_group | default('
        "'ambit_pilot_nodes') }}\""
    ) in text
    assert "gather_facts: false" in text
    assert "become: true" in text
    assert "become_user: root" in text
    assert "strategy: linear" in text
    assert "any_errors_fatal: true" in text
    assert "serial:" not in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_activation_validates_existing_staged_inputs_without_mutating_them() -> None:
    text = playbook_text()

    assert "Validate the complete activation input boundary" in text
    assert "ambit_pilot_run_id is match" in text
    assert "ambit_pilot_deployment_plan_sha256 is match" in text
    assert "ambit_pilot_harness_sha256 is match" in text
    assert "ambit_pilot_python_interpreter_sha256 is match" in text
    assert text.count("checksum_algorithm: sha256") == 4
    assert "ambit_pilot_observed_harness.stat.checksum == ambit_pilot_harness_sha256" in text
    assert "ambit_pilot_observed_deployment_plan.stat.checksum == ambit_pilot_deployment_plan_sha256" in text
    assert "ambit_pilot_observed_python.stat.checksum == ambit_pilot_python_interpreter_sha256" in text
    assert "ambit_pilot_filesystem_plan_sha256" in text
    assert "ambit_pilot_filesystem_collector_sha256" in text
    assert "ambit_pilot_filesystem_bpf_object_sha256" in text
    assert "Refuse changed filesystem activation inputs" in text
    assert "Read the frozen deployment plan" in text
    assert "ambit_pilot_activation_async_seconds | int >=" in text
    assert "ambit_pilot_deployment_plan.job_ready_timeout_seconds" in text
    assert "ambit_pilot_deployment_plan.workflow_timeout_seconds" in text
    for forbidden in (
        "ansible.builtin.copy",
        "ansible.builtin.file",
        "state: absent",
        "force:",
    ):
        assert forbidden not in text


def test_activation_starts_one_async_coordinator_and_waits_for_started_record() -> None:
    text = playbook_text()

    assert "ansible.builtin.command:" in text
    assert 'ambit_pilot_coordinate_command: "coordinate-job"' in text
    assert "ambit_pilot_coordinate_command," in text
    assert "'--deployment-plan'" in text
    assert "'--deployment-plan-sha256'" in text
    assert "'--filesystem-channel-plan'" in text
    assert "'--filesystem-channel-plan-sha256'" in text
    assert "async: \"{{ ambit_pilot_activation_async_seconds }}\"" in text
    assert "poll: 0" in text
    assert "register: ambit_pilot_coordinator_launch" in text
    assert "ansible.builtin.wait_for:" in text
    assert "journal/000001-started.json" in text
    assert "00000001-started.json" not in text
    assert "ansible.builtin.slurp:" in text
    assert "ansible.builtin.async_status:" in text
    assert "not ambit_pilot_coordinator_status.finished" in text
    assert "All node coordinators are ready; batch submission may now begin" in text
    assert "run_once: true" in text
    for forbidden in (
        "ansible.builtin.shell",
        "ignore_errors",
        "sbatch",
        "srun",
        "systemd",
    ):
        assert forbidden not in text


def test_started_record_is_bound_to_this_run_plan_and_node() -> None:
    text = playbook_text()

    for assertion in (
        "ambit_pilot_started_record.schema_version == ambit_pilot_transition_schema",
        "ambit_pilot_started_record.run_id == ambit_pilot_run_id",
        "ambit_pilot_started_record.plan_sha256 == ambit_pilot_deployment_plan_sha256",
        "ambit_pilot_started_record.sequence_number == 1",
        "ambit_pilot_started_record.phase == 'started'",
        "ambit_pilot_started_record.node_name == inventory_hostname",
    ):
        assert assertion in text


def test_activation_accepts_only_the_two_frozen_command_schema_pairs() -> None:
    text = playbook_text()

    assert "ambit_pilot_transition_schema: 'ambit.pilot-harness-transition/v0.1'" in text
    assert "ambit_pilot_coordinate_command in ['coordinate-job', 'coordinate-job-v02']" in text
    assert "ambit_pilot_coordinate_command == 'coordinate-job' and ambit_pilot_transition_schema == 'ambit.pilot-harness-transition/v0.1'" in text
    assert "ambit_pilot_coordinate_command == 'coordinate-job-v02' and ambit_pilot_transition_schema == 'ambit.pilot-harness-transition/v0.2'" in text


def test_ansible_accepts_activation_playbook_syntax_when_available() -> None:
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
