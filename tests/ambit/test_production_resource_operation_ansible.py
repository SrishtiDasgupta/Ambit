from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_launcher_is_single_host_digest_pinned_and_replayed() -> None:
    source = (
        ROOT / "deploy/ansible/production_resource_operation_package_v01.yml"
    ).read_text()
    assert "ansible_play_hosts_all | length == 1" in source
    assert "checksum_algorithm: sha256" in source
    assert "production_resource_operation_package_cli" in source
    assert "create" in source and "verify" in source
    assert "expected_operations" in source
    assert "expected_confirmed" in source
    assert "expected_unresolved" in source
    assert "state: absent" not in source
