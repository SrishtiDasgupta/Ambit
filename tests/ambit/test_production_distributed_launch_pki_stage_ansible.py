from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_distributed_launch_pki_stage_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_pki_staging_is_exact_cluster_wide_and_write_once() -> None:
    text = _text()
    assert 'hosts: "{{ ambit_distributed_pki_target_group | default(' in text
    assert "strategy: linear" in text
    assert "any_errors_fatal: true" in text
    assert "ansible_play_hosts_all | sort ==" in text
    assert "ambit_distributed_pki_nodes.keys()" in text
    assert "force: false" in text
    assert "checksum_algorithm: sha256" in text
    assert "state: absent" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_each_node_receives_only_its_key_and_coordinator_key_is_isolated() -> None:
    text = _text()
    assert "nodes/{{ inventory_hostname }}.crt" in text
    assert "nodes/{{ inventory_hostname }}.key" in text
    assert "mode: \"0400\"" in text
    assert "inventory_hostname == ambit_distributed_pki_coordinator_node" in text
    assert "inventory_hostname != ambit_distributed_pki_coordinator_node" in text
    assert "Coordinator private key escaped its selected node" in text
    assert "/ca/ca.key" not in text
    assert (
        "{{ ambit_distributed_pki_trusted_nodes }}/{{ item }}.crt" in text
    )
    assert "nodes/{{ item }}.key" not in text


def test_installed_certificates_are_verified_for_exact_tls_purposes() -> None:
    text = _text()
    assert "-purpose" in text
    assert "sslserver" in text
    assert "sslclient" in text
    assert "-verify_hostname" in text
    assert "ambit_distributed_pki_coordinator_name" in text
    assert text.count("-CAfile") == 2


def test_ansible_accepts_pki_staging_syntax_when_available() -> None:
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
