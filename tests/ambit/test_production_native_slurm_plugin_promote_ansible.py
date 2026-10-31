from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_native_slurm_plugin_promote_v02.yml"


def test_v02_promotion_is_rolling_exact_and_rollback_bounded() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "serial: 1" in source
    assert "groups['compute'] | sort" in source
    assert "ambit_native_plugin_expected_nodes | sort" in source
    assert "ambit_native_plugin_previous_plugstack_sha256_by_node" in source
    assert "ambit_native_plugin_previous_plugstack_sha256_by_node.keys()" in source
    assert "ambit_native_plugin_previous_plugstack_sha256_by_node[inventory_hostname]" in source
    assert "State=DRAIN" in source
    assert "State=RESUME" in source
    assert "Restart slurmd" in source
    assert "Restore exact prior plugstack bytes" in source
    assert "'^(absent|[0-9a-f]{64})$'" in source
    assert "ambit_native_plugin_active_was_absent" in source
    assert "Preserve exact prior plugstack bytes" in source
    assert "when: not ambit_native_plugin_active_was_absent" in source
    assert "Restore exact prior plugstack absence" in source
    assert "state: absent" in source
    assert "when: ambit_native_plugin_active_was_absent" in source
    assert "rm " not in source

