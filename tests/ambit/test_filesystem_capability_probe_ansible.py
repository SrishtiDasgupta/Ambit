from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/filesystem_capability_probe_v01.yml"


def test_playbook_freezes_one_node_immutable_probe_boundary() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: compute" in source
    assert "become: true" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "Refuse to replace existing evidence" in source
    assert "checksum_algorithm: sha256" in source
    assert "ambit_filesystem_probe_executable_sha256" in source
    assert "ambit_filesystem_probe_bpf_object_sha256" in source
    assert "filesystem_capability_probe_cli" in source
    assert "probe-result.json.partial" in source
    assert "probe-stderr.txt.partial" in source
    assert "SHA256SUMS" in source
    assert "ansible.builtin.command" in source
    assert "ansible.builtin.shell" in source
    assert "state: absent" not in source
    assert "force: true" not in source
