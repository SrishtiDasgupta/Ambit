from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = REPOSITORY_ROOT / "deploy" / "ansible" / "pilot_harness_wait_v01.yml"


def playbook_text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_wait_is_inventory_neutral_read_only_and_root_owned() -> None:
    text = playbook_text()

    assert (
        'hosts: "{{ ambit_pilot_target_group | default('
        "'ambit_pilot_nodes') }}\""
    ) in text
    assert "gather_facts: false" in text
    assert "become: true" in text
    assert "become_user: root" in text
    assert "any_errors_fatal: true" in text
    assert not re.search(r"white-lion-(?:node|login)", text)
    for forbidden in (
        "ansible.builtin.command",
        "ansible.builtin.shell",
        "ansible.builtin.copy",
        "ansible.builtin.file",
        "ansible.builtin.fetch",
        "state: absent",
    ):
        assert forbidden not in text


def test_wait_validates_inputs_before_polling() -> None:
    text = playbook_text()

    validation = text.index("Validate the complete wait input boundary")
    polling = text.index("Wait for one terminal journal transition")
    assert validation < polling
    for binding in (
        "ambit_pilot_run_id is match",
        "ambit_pilot_job_id | int > 0",
        "ambit_pilot_deployment_plan_sha256 is match",
        "ambit_pilot_completion_timeout_seconds | int >= 1",
        "ambit_pilot_completion_poll_seconds | int >= 1",
    ):
        assert binding in text


def test_wait_accepts_only_a_bound_terminal_record_per_node() -> None:
    text = playbook_text()

    for pattern in (
        "*-completed.json",
        "*-not-allocated.json",
        "*-failed.json",
        "*-timed-out.json",
    ):
        assert pattern in text
    assert "until: ambit_pilot_terminal_search.matched == 1" in text
    for assertion in (
        "ambit_pilot_terminal_record.schema_version == ambit_pilot_transition_schema",
        "ambit_pilot_terminal_record.run_id == ambit_pilot_run_id",
        "ambit_pilot_terminal_record.plan_sha256 == ambit_pilot_deployment_plan_sha256",
        "ambit_pilot_terminal_record.node_name == inventory_hostname",
        "ambit_pilot_terminal_record.job_id | int == ambit_pilot_job_id | int",
        "ambit_pilot_terminal_record.phase in ['completed', 'not-allocated', 'failed', 'timed-out']",
    ):
        assert assertion in text


def test_wait_uses_the_selected_lifecycle_terminal_sequence() -> None:
    text = playbook_text()

    assert "ambit_pilot_transition_schema: 'ambit.pilot-harness-transition/v0.1'" in text
    assert "ambit_pilot_completed_sequence_number: 9" in text
    assert "ambit_pilot_completed_sequence_number | int in [9, 10]" in text
    assert "ambit_pilot_terminal_record.sequence_number == ambit_pilot_completed_sequence_number | int" in text


def test_wait_requires_one_completed_node_and_all_others_not_allocated() -> None:
    text = playbook_text()

    assert "ambit_pilot_cluster_terminal_phases" in text
    assert "select('equalto', 'completed') | list | length == 1" in text
    assert "select('equalto', 'not-allocated') | list | length == (ansible_play_hosts_all | length) - 1" in text
    assert "Every selected coordinator reached the expected successful terminal state" in text


def test_ansible_accepts_wait_playbook_syntax_when_available() -> None:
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
