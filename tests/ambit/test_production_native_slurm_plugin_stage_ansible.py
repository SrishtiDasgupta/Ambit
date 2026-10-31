from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_native_slurm_plugin_stage_v02.yml"


def test_v03_stage_is_cluster_wide_immutable_and_disabled() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "hosts: compute" in source
    assert "groups['compute'] | sort" in source
    assert "ambit_native_plugin_expected_nodes | sort" in source
    assert "ambit-distributed-launch-spank-v03.so" in source
    assert "ambit-slurm-launch-hook-v03.pyz" in source
    assert "event-socket=/run/ambit-native-launch/service.sock" in source
    assert "daemon=" not in source
    assert "coordination-root=" not in source
    assert "force: false" in source
    assert "activation=disabled" in source
    assert "/etc/slurm/plugstack.conf" not in source

