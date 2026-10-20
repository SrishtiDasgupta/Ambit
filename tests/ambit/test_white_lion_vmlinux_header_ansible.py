from __future__ import annotations

import stat
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/prepare_white_lion_vmlinux_header_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_prepare_white_lion_vmlinux_header_v01.sh"


def test_playbook_generates_and_digest_gates_one_compute_node_header() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(source)

    assert isinstance(document, list) and len(document) == 1
    assert "hosts: white-lion-node3" in source
    assert "become: true" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "/usr/lib/linux-tools-5.15.0-194/bpftool" in source
    assert "/sys/kernel/btf/vmlinux" in source
    assert "btf dump file" in source
    assert "format c" in source
    assert "checksum_algorithm: sha256" in source
    assert "ambit_vmlinux_expected_sha256" in source
    assert "Refuse to replace an existing vmlinux header" in source
    assert "force: false" in source
    assert 'owner: "user_srishti"' in source
    assert 'mode: "0444"' in source
    assert "state: absent" in source


def test_launcher_is_single_node_and_validates_destination_and_digest() -> None:
    source = LAUNCHER.read_text(encoding="utf-8")

    assert "AMBIT_ANSIBLE_LIMIT" in source
    assert "white-lion-node3" in source
    assert "/nfshome/user_srishti/Ambit/Ambit/build/vmlinux.h" in source
    assert "^[0-9a-f]{64}$" in source
    assert "run_white_lion_ansible.sh" in source
    assert "prepare_white_lion_vmlinux_header_v01.yml" in source
    assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
