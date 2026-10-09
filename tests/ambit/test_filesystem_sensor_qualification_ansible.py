from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/filesystem_sensor_qualification_v01.yml"


def test_playbook_freezes_one_node_all_inputs_and_the_complete_matrix() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit_fs_qualification_cells.matched == 29" in source
    assert "filesystem_sensor_qualification_linux_cli" in source
    assert "filesystem_sensor_qualification_campaign_cli" in source
    assert "PYTHONDONTWRITEBYTECODE" in source
    for field in (
        "collector_sha256",
        "bpf_object_sha256",
        "workload_sha256",
        "cgroup_probe_sha256",
        "bpftool_sha256",
        "python_sha256",
    ):
        assert field in source


def test_playbook_preserves_failures_and_publishes_only_after_all_cells_pass() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    execute = source.index("Execute and independently validate every frozen matrix cell")
    aggregate = source.index("Independently aggregate the complete campaign outcome")
    hash_evidence = source.index("Hash every sealed campaign file")
    publish = source.index("Atomically publish the complete campaign")
    assert execute < aggregate < hash_evidence < publish
    assert "force: false" in source
    assert "! -name '.SHA256SUMS.*.partial'" in source
    assert 'sha256sum -c "$manifest"' in source
    assert source.index('sha256sum -c "$manifest"') < source.index(
        'mv "$manifest" SHA256SUMS'
    )
    assert ".partial" in source
    assert "state: absent" not in source
