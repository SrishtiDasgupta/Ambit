from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = REPOSITORY_ROOT / "deploy/ansible/slurm_development_headers_install_v01.yml"


def test_install_uses_exact_flexcluster_package_and_limits_mutation_to_login() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: head" in source
    assert "hosts: login" in source
    assert "become: true" in source
    assert "25.05.3" in source
    assert "slurm-smd-dev_{{ ambit_slurm_dev_version }}-1_amd64.deb" in source
    assert "/var/tmp/slurm-build/{{ ambit_slurm_dev_package_name }}" in source
    assert "ansible.builtin.fetch:" in source
    assert "validate_checksum: true" in source
    assert "checksum_algorithm: sha256" in source
    assert "hostvars[groups['head'] | first].ambit_slurm_dev_expected_sha256" in source
    assert "ansible.builtin.apt:" in source
    assert "deb: \"{{ ambit_slurm_dev_login_package }}\"" in source
    assert "/usr/include/slurm/spank.h" in source
    assert "hosts: compute" not in source
    assert "state: absent" not in source
