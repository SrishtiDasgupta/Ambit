from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    REPOSITORY_ROOT
    / "deploy"
    / "ansible"
    / "pilot_harness_recovery_wait_v01.yml"
)


def playbook_text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_recovery_wait_is_inventory_neutral_and_read_only() -> None:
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
    ):
        assert forbidden not in text


def test_recovery_wait_accepts_only_the_frozen_witness_rejection_cell() -> None:
    text = playbook_text()

    validation = text.index("Validate the complete recovery-cell input boundary")
    polling = text.index("Wait for one immutable terminal journal transition")
    assert validation < polling
    assert "ambit.pilot-harness-transition/v0.2" in text
    assert "ambit_pilot_expected_failure_code == 'invocation-rejected'" in text
    assert '"*-failed.json"' in text
    assert '"*-not-allocated.json"' in text
    assert "*-completed.json" not in text
    assert "*-timed-out.json" not in text


def test_recovery_wait_requires_one_rejection_and_no_false_allocations() -> None:
    text = playbook_text()

    for assertion in (
        "ambit_pilot_recovery_terminal_record.run_id == ambit_pilot_run_id",
        "ambit_pilot_recovery_terminal_record.plan_sha256 == ambit_pilot_deployment_plan_sha256",
        "ambit_pilot_recovery_terminal_record.job_id | int == ambit_pilot_job_id | int",
        "ambit_pilot_recovery_terminal_record.sequence_number == 7",
        "select('equalto', 'failed') | list | length == 1",
        "select('equalto', 'not-allocated') | list | length == (ansible_play_hosts_all | length) - 1",
        "select('equalto', ambit_pilot_expected_failure_code) | list | length == 1",
    ):
        assert assertion in text


def test_recovery_wait_proves_both_collectors_stopped_and_evidence_remained() -> None:
    text = playbook_text()

    assert "collector-active/collector-active.json" in text
    assert "filesystem-collector/active-context.jsonl" in text
    assert text.count("ansible.builtin.wait_for:") == 3
    for path in (
        "collector-runtime/process.jsonl",
        "collector-runtime/collector.stderr",
        "filesystem-collector/filesystem.raw",
        "filesystem-collector/collector-terminal.json",
        "filesystem-collector/collector.stderr",
    ):
        assert path in text
    assert "collector-runtime/process.jsonl.partial" in text
    assert "Stopped process collector left a mutable partial stream" in text
    assert "item.stat.exists | default(false)" in text
    assert "item.stat.isreg | default(false)" in text
    assert "collector-terminal-set.json" in text
    assert "run-outcome.json" in text
    assert "Rejected recovery cell published success-only evidence" in text


def test_ansible_accepts_recovery_wait_syntax_when_available() -> None:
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
