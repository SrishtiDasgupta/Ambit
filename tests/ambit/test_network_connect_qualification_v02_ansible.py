from __future__ import annotations

from pathlib import Path


PLAYBOOK = Path(__file__).resolve().parents[2] / "deploy/ansible/network_connect_qualification_v02.yml"


def test_v02_playbook_runs_eight_deterministic_cells_and_seals_evidence() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "become_user: root" in source
    assert "network_connect_qualification_linux_v02_cli" in source
    assert "connect-ipv4-tcp-refused" in source
    assert "connect-ipv4-tcp-unreachable" in source
    assert "permission-denied" in source
    assert "connect-ipv6-tcp-success" in source
    assert "connect-ipv6-tcp-refused" in source
    assert "connect-unix-pathname-stream-success" in source
    assert "connect-unix-abstract-stream-success" in source
    assert "checksum_algorithm: sha256" in source
    assert "ambit_netqual_v02_denial_policy_loader_sha256" in source
    assert "ambit_netqual_v02_denial_policy_bpf_object_sha256" in source
    assert "! -name SHA256SUMS.partial" in source
    assert "Atomically publish sealed v0.2 evidence" in source
