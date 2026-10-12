from __future__ import annotations

from pathlib import Path


PLAYBOOK = Path(__file__).resolve().parents[2] / "deploy/ansible/network_connect_qualification_v01.yml"


def test_playbook_uses_one_root_node_verifies_digests_and_seals_evidence() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "become_user: root" in source
    assert "network_connect_qualification_linux_cli" in source
    assert "checksum_algorithm: sha256" in source
    assert "path={{ item.item.path }} expected={{ item.item.digest }}" in source
    assert "observed={{ item.stat.checksum | default('missing') }}" in source
    assert "SHA256SUMS.partial" in source
    assert "! -name SHA256SUMS.partial" in source
    assert "Freeze every sealed evidence file" in source
    assert "Atomically publish sealed qualification evidence" in source
