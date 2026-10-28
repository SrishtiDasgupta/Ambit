from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_distributed_smoke_input_probe_v01.yml"


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_probe_is_read_only_exactly_two_nodes_and_source_bound() -> None:
    text = _text()
    assert "ansible_play_hosts_all | length == 2" in text
    assert "ambit_distributed_smoke_probe_expected_nodes" in text
    assert "checksum_algorithm: sha256" in text
    assert "changed_when: false" in text
    assert "state:" not in text
    assert "copy:" not in text
    assert "file:" not in text
    assert "shell:" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_probe_covers_all_runtime_tools_and_channel_preconditions() -> None:
    text = _text()
    for name in (
        "cgroup-probe", "process-collector", "process-bpf",
        "filesystem-collector", "filesystem-bpf",
        "network-lifecycle-collector", "network-lifecycle-bpf",
        "network-connect-collector", "network-connect-bpf",
        "network-dns-collector", "network-dns-bpf",
        "process-lifecycle-precondition", "filesystem-precondition",
        "network-service-precondition", "credential-context-precondition",
        "scheduler-precondition", "apptainer-precondition",
        "device-accelerator-precondition", "openssl", "ss",
        "systemd-run", "systemctl", "scontrol",
    ):
        assert f"name: {name}" in text
    assert "Cross-node distributed smoke input disagreement" in text
    assert "verification=pass" in text


def test_ansible_accepts_smoke_probe_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)], cwd=ROOT,
        check=False, capture_output=True, text=True, timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
