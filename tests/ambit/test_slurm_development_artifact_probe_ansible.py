from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = REPOSITORY_ROOT / "deploy/ansible/slurm_development_artifact_probe_v01.yml"


def test_probe_is_read_only_root_scoped_and_build_host_specific() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "become: true" in source
    assert "inventory_hostname == (groups['head'] | first)" in source
    assert "first FlexCluster" in source
    assert "/var/tmp/slurm-build" in source
    assert "scontrol" in source
    assert "25.05.3" in source
    assert "spank.h" in source
    assert "slurm_version.h" in source
    assert '"*dev*.deb"' in source
    assert "ansible.builtin.find:" in source
    assert "ansible.builtin.stat:" in source
    assert "ansible.builtin.command:" in source
    assert "ansible.builtin.copy:" not in source
    assert "ansible.builtin.file:" not in source
    assert "ansible.builtin.package:" not in source
    assert "ansible.builtin.apt:" not in source
    assert "state: absent" not in source
