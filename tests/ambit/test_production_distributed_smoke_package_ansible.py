from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_distributed_smoke_package_v01.yml"


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_package_collects_exact_two_node_write_once_sources() -> None:
    text = _text()
    assert "ambit_distributed_smoke_package_expected_nodes" in text
    assert "ambit_distributed_smoke_package_node_plan_sha256" in text
    assert "ansible_play_hosts_all | sort" in text
    for value in (
        "plan.json",
        "capture-ready.{{ inventory_hostname }}.json",
        "allocation-authorization.json",
        "registrations/{{ inventory_hostname }}.json",
        "forks/{{ inventory_hostname }}.0.json",
        "subjects/{{ inventory_hostname }}.0.json",
        "authorizations/{{ inventory_hostname }}.0.json",
        "node-timing.{{ inventory_hostname }}.json",
    ):
        assert value in text
    assert "ansible.builtin.slurp" in text
    assert "observed_authorization.plan_sha256" in text
    assert re.search(r'name: plan\n\s+path:.*\n\s+mode: "0400"', text)
    for record in (
        "capture-ready",
        "allocation-authorization",
        "registration",
        "fork",
        "subject",
        "task-authorization",
        "node-timing",
    ):
        assert re.search(
            rf'name: {record}\n\s+path:.*\n\s+mode: "0600"', text
        )
    assert "changed_when: false" in text
    assert "state: absent" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_package_replays_observed_authorization_and_preserves_raw_records() -> None:
    text = _text()
    for value in (
        "src.ambit.production_distributed_capture_package_cli",
        "--observed-authorization",
        "--assessed-at-utc",
        "--registration",
        "raw/nodes",
        "semantic",
        "verification == 'pass'",
        "authorized | bool",
        "ambit_distributed_smoke_package_owner",
    ):
        assert value in text
    assert "force: false" in text
    assert "recurse: true" in text
    assert "Create one exact raw directory per allocation node" in text
    assert (
        'path: "{{ ambit_distributed_smoke_package_raw_nodes }}/{{ item }}"'
        in text
    )
    assert not re.search(r"^      chdir:", text, re.MULTILINE)


def test_ansible_accepts_distributed_package_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [
            executable,
            "--syntax-check",
            "-i",
            "localhost,",
            "-e",
            "ambit_distributed_smoke_package_target_group=localhost",
            "-e",
            "ambit_distributed_smoke_package_coordinator_node=localhost",
            str(PLAYBOOK),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
