from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/network_dns_capability_probe_v01.yml"


def test_dns_probe_playbook_uses_one_empty_private_cgroup() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: compute" in source
    assert "become: true" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit-dns-probe-" in source
    assert "/sys/fs/cgroup" in source
    assert "cgroup.procs" in source
    assert "rmdir" in source
    assert "network_dns_capability_probe_cli" in source


def test_dns_probe_playbook_seals_inputs_and_preserves_claim_limit() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "checksum_algorithm: sha256" in source
    assert "Refuse to replace existing evidence" in source
    assert "probe-result.json.partial" in source
    assert "probe-stderr.txt.partial" in source
    assert "dns_semantic_source=not-yet-calibrated" in source
    assert "SHA256SUMS" in source
    assert "force: true" not in source
    assert "state: absent" not in source
