from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy/ansible/production_distributed_coordinator_start_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_start_targets_only_the_frozen_coordinator_and_does_not_release() -> None:
    text = _text()
    assert "ansible_play_hosts_all == [ambit_distributed_pki_coordinator_node]" in text
    assert "inventory_hostname == ambit_distributed_pki_coordinator_node" in text
    assert "strategy: linear" in text
    assert "any_errors_fatal: true" in text
    assert "state=listener-active-allocation-held" in text
    assert "allocation-release" not in text
    assert "srun" not in text
    assert "sbatch" not in text
    assert "state: absent" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login|mgmt)", text)


def test_start_binds_exact_release_plan_pki_and_node_set() -> None:
    text = _text()
    for value in (
        "ambit_distributed_coordinator_daemon_sha256",
        "ambit_distributed_coordinator_plan_sha256",
        "ambit_distributed_pki_ca_sha256",
        "ambit_distributed_pki_coordinator_certificate_sha256",
        "ambit_distributed_pki_coordinator_private_key_sha256",
        "ambit_distributed_pki_nodes[item].certificate_sha256",
        "--transport-implementation-sha256",
        "--node-certificate",
    ):
        assert value in text
    assert "ambit_distributed_coordinator_expected_nodes" in text
    assert "ambit_distributed_coordinator_tasks_per_node | int == 1" in text
    assert "ambit_distributed_coordinator_bind_address is match" in text
    assert "ambit_distributed_coordinator_bind_address != '0.0.0.0'" in text
    assert "allocation-authorization.json" in text
    assert "not-found" in text


def test_start_is_hardened_bounded_and_retains_terminal_streams() -> None:
    text = _text()
    assert "/usr/bin/systemd-run" in text
    assert "/usr/bin/systemctl" in text
    assert "/usr/bin/ss" in text
    assert "ambit_distributed_coordinator_ss_sha256" in text
    assert "--property=Type=exec" in text
    assert "--property=ProtectSystem=strict" in text
    assert "--property=NoNewPrivileges=yes" in text
    assert "--property=ReadWritePaths=" in text
    assert "--property=StandardOutput=file:" in text
    assert "--property=StandardError=file:" in text
    assert "ansible.builtin.wait_for" not in text
    assert "Inspect the listener without consuming a TLS connection" in text
    assert "sport = :{{ ambit_distributed_coordinator_port }}" in text
    assert "ambit_distributed_coordinator_readiness_timeout_seconds | int <= 300" in text
    assert "ambit_distributed_coordinator_authorization_timeout_seconds | int <= 300" in text
    assert "--timing-destination" in text
    assert "coordinator-timing.json" in text
    assert "--authorization-timeout-seconds" in text


def test_ansible_accepts_coordinator_start_syntax_when_available() -> None:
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
