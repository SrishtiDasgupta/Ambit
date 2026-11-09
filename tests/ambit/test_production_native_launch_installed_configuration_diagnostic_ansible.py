from pathlib import Path


PLAYBOOK = Path(
    "deploy/ansible/production_native_launch_installed_configuration_diagnostic_v01.yml"
)


def test_installed_configuration_diagnostic_is_read_only_and_complete() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: login" in source
    assert "hosts: compute" in source
    assert "changed_when: false" in source
    assert "ambit-native-launch-coordinator.service" in source
    assert "ambit-native-launch-node.service" in source
    assert "coordinator[.]crt" in source
    assert "node[.]crt" in source
    assert "ambit_native_launch_identity_ids | length == 1" in source
    assert "certificate_sha256" in source
    assert "private_key_sha256" in source
    assert "/etc/slurm/plugstack.conf" in source
    assert "active_plugstack_sha256" in source
    assert "sbatch_sha256" in source
    assert "systemctl_sha256" in source
    assert "scontrol_sha256" in source
    assert "verification: diagnostic-read-only" in source
    assert "state: restarted" not in source
    assert "ansible.builtin.copy" not in source
    assert "ansible.builtin.file" not in source
    assert "ansible.builtin.find" not in source
