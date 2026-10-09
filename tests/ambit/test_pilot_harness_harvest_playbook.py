from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = REPOSITORY_ROOT / "deploy" / "ansible" / "pilot_harness_harvest_v01.yml"


def playbook_text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_harvest_is_inventory_neutral_root_read_and_controller_write() -> None:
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
    assert "ansible.builtin.fetch:" in text
    assert "delegate_to: localhost" in text


def test_harvest_freezes_the_complete_external_boundary_before_writes() -> None:
    text = playbook_text()

    validation = text.index("Validate the complete harvest input boundary")
    first_directory = text.index("Create the private controller harvest directory")
    assert validation < first_directory
    for binding in (
        "ambit_pilot_run_id is match",
        "ambit_pilot_job_id | int > 0",
        "ambit_pilot_deployment_plan_sha256 is match",
        "ambit_pilot_controller_destination is match",
    ):
        assert binding in text


def test_harvest_selects_the_last_journal_record_and_accepts_only_terminal_states() -> None:
    text = playbook_text()

    assert 'patterns: "[0-9][0-9][0-9][0-9][0-9][0-9]-*.json"' in text
    assert "ambit_pilot_journal_files.files | sort(attribute='path') | last" in text
    assert "ambit_pilot_journal_files.matched >= 2" in text
    assert "ambit_pilot_journal_files.matched <= ambit_pilot_completed_sequence_number | int" in text
    for assertion in (
        "ambit_pilot_terminal_record.schema_version == ambit_pilot_transition_schema",
        "ambit_pilot_terminal_record.run_id == ambit_pilot_run_id",
        "ambit_pilot_terminal_record.plan_sha256 == ambit_pilot_deployment_plan_sha256",
        "ambit_pilot_terminal_record.node_name == inventory_hostname",
        "ambit_pilot_terminal_record.job_id | int == ambit_pilot_job_id | int",
        "ambit_pilot_terminal_record.phase in ['completed', 'not-allocated', 'failed', 'timed-out']",
        "ambit_pilot_terminal_record.job_verification_sha256 is match('^[0-9a-f]{64}$')",
    ):
        assert assertion in text
    assert "job-verification-manifest.json" in text
    assert "ambit_pilot_observed_verification_manifest.stat.checksum == ambit_pilot_terminal_record.job_verification_sha256" in text


def test_completed_harvest_checks_the_final_outcome_and_every_bound_digest() -> None:
    text = playbook_text()

    assert "ambit_pilot_completed_sequence_number: 9" in text
    assert "ambit_pilot_completed_sequence_number | int in [9, 10]" in text
    assert "ambit_pilot_terminal_record.sequence_number == ambit_pilot_completed_sequence_number | int" in text
    assert "run-outcome.json" in text
    assert "ambit_pilot_run_outcome.run_id == ambit_pilot_run_id" in text
    assert "ambit_pilot_run_outcome.job_id | int == ambit_pilot_job_id | int" in text
    for field in (
        "job_verification_sha256",
        "collector_context_sha256",
        "step_verification_sha256",
        "workload_completion_sha256",
        "collector_terminal_sha256",
        "run_outcome_sha256",
        "invocation_evidence_sha256",
    ):
        assert field in text
    for path in (
        "collector-active/collector-active.json",
        "step-verification/step-verification-manifest.json",
        "workload-completion/manifest.json",
        "collector-terminal/manifest.json",
        "collector-terminal-set.json",
    ):
        assert path in text

    assert "ambit_pilot_outcome_schema" in text
    assert "ambit_pilot_run_outcome.schema_version == ambit_pilot_outcome_schema" in text
    assert "ambit_pilot_run_outcome.invocation_evidence_sha256 == ambit_pilot_terminal_record.invocation_evidence_sha256" in text


def test_harvest_never_mutates_source_and_refuses_archive_reuse() -> None:
    text = playbook_text()

    assert "/var/lib/ambit/pilot/evidence/{{ ambit_pilot_run_id }}" in text
    assert "Refuse an existing controller archive" in text
    assert "Refuse existing remote harvest outputs" in text
    assert "not ambit_pilot_existing_controller_archive.stat.exists" in text
    assert "not ambit_pilot_existing_remote_directory.stat.exists" in text
    assert 'mode: "0700"' in text
    assert 'mode: "0400"' in text
    assert "checksum_algorithm: sha256" in text
    assert "ambit-pilot-harvest/v0.2" in text
    for forbidden in (
        "ansible.builtin.shell",
        "state: absent",
        "ignore_errors",
        "force: true",
        "rsync",
    ):
        assert forbidden not in text


def test_ansible_accepts_harvest_playbook_syntax_when_available() -> None:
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
