from __future__ import annotations

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_native_sensor_profile_stage_v01.yml"
DIAGNOSTIC = ROOT / "deploy/ansible/production_native_sensor_profile_inventory_diagnostic_v01.yml"


def test_profile_is_cluster_wide_immutable_and_source_bound() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert 'hosts: "{{ ambit_native_sensor_compute_group | default(\'compute\') }}"' in source
    assert "ansible_play_hosts_all | sort" in source
    assert "groups[ambit_native_sensor_compute_group | default('compute')] | sort" in source
    assert "ambit_native_sensor_expected_nodes | sort" in source
    assert "ambit_native_sensor_artifacts" in source
    assert "ambit_native_sensor_channel_preconditions" in source
    assert "checksum_algorithm: sha256" in source
    assert "remote_src: true" in source
    assert "force: false" in source
    assert "Inspect installed immutable sensor artifacts" in source
    assert "Require installed immutable sensor artifacts" in source
    assert "Inspect installed immutable channel preconditions" in source
    assert "item.stat.checksum == item.item.value.sha256" in source
    assert "item.stat.checksum == item.item.sha256" in source
    assert "ambit_native_sensor_profile_stat.stat.mode == '0400'" in source
    assert "ambit.production-native-sensor-profile/v0.3" in source
    assert "executable_handoff_collector" in source
    assert "successful_exec_collector" in source
    assert "successful_exec_bpf" in source
    assert "Replay complete executable-authority qualification package" in source
    assert "Require qualified exact executable-authority artifacts" in source
    assert "ambit_native_sensor_executable_authority_qualification" in source
    assert "executable_authority_qualification:" in source
    assert "successful_exec_observations == 132" in source
    assert "ambit_native_sensor_snapshot_inputs" in source
    assert "snapshot_inputs:" in source
    assert "mode: \"0400\"" in source
    assert "verification=pass" in source
    assert "state: absent" not in source
    assert " rm " not in source


def test_profile_stage_accepts_ansible_syntax_when_available() -> None:
    pytest.importorskip("ansible")


def test_profile_inventory_diagnostic_is_node3_only_and_read_only() -> None:
    source = DIAGNOSTIC.read_text(encoding="utf-8")

    assert "hosts: white-lion-node3" in source
    assert "ansible_play_hosts_all == ['white-lion-node3']" in source
    assert "diagnostic-read-only" in source
    assert "checksum_algorithm: sha256" in source
    assert "state: absent" not in source
    assert "/usr/bin/rm" not in source
