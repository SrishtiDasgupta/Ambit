from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_admission_prepare_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_preparation_requires_exact_allocation_and_pinned_release() -> None:
    text = _text()
    assert "strategy: linear" in text
    assert "any_errors_fatal: true" in text
    assert "(ansible_play_hosts_all | unique | sort) ==" in text
    assert "ambit_distributed_admission_release_sha256 == ambit_distributed_admission_provenance_sha256" in text
    assert "/opt/ambit/distributed-launch/" in text
    assert "item.stat.checksum == ambit_distributed_admission_daemon_sha256" not in text
    assert "stat.checksum == ambit_distributed_admission_daemon_sha256" in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_preparation_independently_binds_the_live_slurm_allocation() -> None:
    text = _text()
    assert "ambit_distributed_admission_scontrol_sha256" in text
    assert "show\n          - job" in text
    assert "JobState=RUNNING" in text
    assert "NodeList=([^ ]+)" in text
    assert "- >-\n            ambit_distributed_admission_job.stdout is search" in text
    assert "show\n          - hostnames" in text
    assert "ambit_distributed_admission_allocated_nodes.stdout_lines" in text
    assert "Live scheduler allocation disagrees" in text


def test_preparation_freezes_plan_then_publishes_write_once_spool() -> None:
    text = _text()
    assert "configure-plan" in text
    assert "prepare-admission" in text
    assert text.index("configure-plan") < text.index("prepare-admission")
    for scope in (
        "process-lifecycle=target-and-descendants",
        "filesystem=target-and-descendants",
        "network-service=exact-cgroup",
        "credential-context=node-snapshot",
        "slurm=allocation",
        "apptainer=invocation",
        "device-accelerator=resource-conditional",
    ):
        assert scope in text
    assert "--expected-node" in text
    assert "node-transport.json" in text
    assert "state=prepared-not-admitted" in text
    assert "state: absent" not in text
    assert "rm " not in text


def test_ansible_accepts_admission_preparation_syntax_when_available() -> None:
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
