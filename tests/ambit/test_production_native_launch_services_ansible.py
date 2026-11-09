from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_native_launch_services_v01.yml"


def test_services_are_installed_once_on_login_and_compute_nodes() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "Install the persistent native launch coordinator" in source
    assert "Install the persistent native launch node service" in source
    assert "hosts: login" in source
    assert "default('compute')" in source
    assert "groups[ambit_native_launch_compute_group | default('compute')] | sort" in source
    assert "ambit_native_launch_nodes.keys() | list | sort" in source
    assert "ambit-native-launch-coordinator.service" in source
    assert "ambit-native-launch-node.service" in source
    assert "enabled: true" in source
    assert "else 'started'" in source
    assert "ambit_native_launch_coordinator_unit_install.changed" in source
    assert "ambit_native_launch_node_unit_install.changed" in source
    assert "'restarted'" in source
    assert "Inspect settled persistent coordinator" in source
    assert "Inspect settled persistent node service" in source
    assert "run_id" not in source
    assert "job_id" not in source


def test_services_use_pre_staged_identity_and_rank_event_socket() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "/var/lib/ambit/identity/{{ ambit_native_launch_identity_id }}" in source
    assert "/run/ambit-native-launch/service.sock" in source
    assert "/var/lib/ambit/native-launch-evidence" in source
    assert "--evidence-root" in source
    assert "certificate_der_sha256" in source
    assert "--trusted-node-certificate" in source
    assert "{% endfor %}\n\n          Restart=on-failure" in source
    assert "--authorization-timeout-seconds" in source
    assert 'host: "{{ ambit_native_launch_coordinator_address }}"' in source
    assert "ambit-native-launch-service-v01.pyz" in source
    assert "--sensor-lifecycle-helper" in source
    assert "ambit_native_launch_sensor_lifecycle_helper_sha256" in source
    assert "ambit_native_launch_sensor_lifecycle_helper: >-" in source
    assert "{{ ambit_native_launch_executable }}" in source
    assert "ambit_native_launch_sensor_lifecycle_helper_sha256: >-" in source
    assert "{{ ambit_native_launch_executable_sha256 }}" in source
    assert "Require exact installed node service executable" in source
    assert "--sensor-lifecycle-profile" in source
    assert "ambit_native_launch_sensor_lifecycle_profile_sha256" in source
    assert "ansible.builtin.pause" not in source


def test_coordinator_uses_frozen_run_registry_not_held_job_admission() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "/var/lib/ambit/native-run-registry" in source
    assert "--run-registry-root" in source
    assert "ambit_native_launch_run_registry_root" in source
    assert "--admission-root" not in source
    assert "ambit_native_launch_admission_root" not in source
    assert "ReadWritePaths={{ ambit_native_launch_run_registry_root }}" in source
    assert "--address-resolver /usr/bin/getent" in source
    assert "--address-resolver-sha256" in source
    assert "ambit_native_launch_address_resolver_sha256" in source
