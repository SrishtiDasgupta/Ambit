from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy/ansible/production_distributed_admission_commit_v01.yml"
)


def _text() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_commit_is_exact_cluster_wide_and_fail_closed() -> None:
    text = _text()
    assert "strategy: linear" in text
    assert "any_errors_fatal: true" in text
    assert "ansible_play_hosts_all | sort ==" in text
    assert "ambit_distributed_commit_expected_nodes" in text
    assert "ambit_distributed_commit_expected_local_task_count" in text
    assert "ambit_distributed_commit_coordinator_address is match" in text
    assert "[0-9]{1,3}[.]" in text
    assert "checksum_algorithm: sha256" in text
    assert "state: absent" not in text
    assert "rm " not in text
    assert not re.search(r"white-lion-(?:node|login)", text)


def test_service_is_published_before_transport_commit_and_probe() -> None:
    text = _text()
    service = text.index("configure-service")
    transport = text.index("configure-node")
    probe = text.index("probe-admission")
    assert service < transport < probe
    assert "node-service.json" in text
    assert "node-transport.json" in text
    assert "state=admitted-held" in text
    assert "node-supervisor-service-configured" in text
    assert "node-launch-configuration-published" in text


def test_commit_binds_all_runtime_and_transport_inputs() -> None:
    text = _text()
    for value in (
        "--cgroup-probe",
        "--process-collector",
        "--filesystem-collector",
        "--network-lifecycle-collector",
        "--network-connect-collector",
        "--network-dns-collector",
        "--channel-precondition",
        "--certificate-authority",
        "--coordinator-certificate",
        "--transport-implementation-sha256",
    ):
        assert value in text
    assert "ambit_distributed_commit_channel_preconditions" in text
    assert "ambit_distributed_pki_nodes[inventory_hostname]" in text
    assert "ambit_distributed_commit_readiness_timeout_seconds" in text
    assert "ambit_distributed_commit_authorization_timeout_seconds" in text
    assert "--readiness-timeout-seconds" in text
    assert "--authorization-timeout-seconds" in text
    for identity in (
        "cgroup_probe",
        "process_collector",
        "process_bpf",
        "filesystem_collector",
        "filesystem_bpf",
        "network_lifecycle_collector",
        "network_lifecycle_bpf",
        "network_connect_collector",
        "network_connect_bpf",
        "network_dns_collector",
        "network_dns_bpf",
    ):
        assert f"ambit_distributed_commit_{identity}_sha256" in text


def test_commit_requires_write_once_runtime_and_seal_destinations() -> None:
    text = _text()
    assert "Inspect write-once runtime and seal destinations" in text
    assert "Require unused runtime and seal destinations" in text
    assert "not (item.stat.exists | default(false))" in text
    assert text.index("Require unused runtime and seal destinations") < text.index(
        "configure-service"
    )


def test_ansible_accepts_admission_commit_syntax_when_available() -> None:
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
