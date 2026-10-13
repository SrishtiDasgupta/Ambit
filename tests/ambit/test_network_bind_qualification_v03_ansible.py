from __future__ import annotations

from pathlib import Path


PLAYBOOK = (
    Path(__file__).resolve().parents[2]
    / "deploy/ansible/network_bind_qualification_v03.yml"
)


def test_playbook_freezes_three_cells_and_all_artifact_digests() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    for profile in (
        "bind-ipv4-tcp-success",
        "bind-ipv6-tcp-success",
        "bind-unix-pathname-success",
    ):
        assert profile in source
    for variable in (
        "ambit_netbind_v03_collector_sha256",
        "ambit_netbind_v03_bpf_object_sha256",
        "ambit_netbind_v03_workload_sha256",
        "ambit_netbind_v03_cgroup_probe_sha256",
    ):
        assert variable in source
    assert "src.ambit.network_bind_qualification_linux_v03_cli" in source


def test_playbook_refuses_reuse_and_publishes_manifest_last() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "not item.stat.exists" in source
    assert "SHA256SUMS.root.partial" in source
    assert "! -name SHA256SUMS.root.partial" in source
    assert "/usr/bin/mv" in source
    assert "mode: u=rX,g=,o=" in source
