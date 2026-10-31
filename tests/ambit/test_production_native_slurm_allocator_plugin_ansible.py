from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "deploy/ansible/production_native_slurm_allocator_plugin_stage_v01.yml"
PROMOTE = ROOT / "deploy/ansible/production_native_slurm_allocator_plugin_promote_v01.yml"


def test_allocator_plugin_is_staged_on_only_the_submission_host() -> None:
    source = STAGE.read_text(encoding="utf-8")
    assert "hosts: login" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit-distributed-launch-spank-v03.so" in source
    assert "ambit-slurm-launch-hook-v03.pyz" in source
    assert "event-socket=/run/ambit-native-launch/service.sock" in source
    assert "activation=disabled" in source
    assert "/etc/slurm/plugstack.conf" not in source
    assert "slurmd" not in source


def test_allocator_promotion_validates_options_without_restarting_slurm() -> None:
    source = PROMOTE.read_text(encoding="utf-8")
    assert "hosts: login" in source
    assert "ambit_native_allocator_previous_plugstack_sha256" in source
    assert "^(absent|[0-9a-f]{64})$" in source
    assert "/etc/slurm/plugstack.conf" in source
    assert "Restore exact prior allocator plugstack bytes" in source
    assert "Restore exact prior allocator plugstack absence" in source
    assert "ambit_native_allocator_active_was_absent" in source
    assert "--ambit-run-id" in source
    assert "--ambit-attempt" in source
    assert "/usr/bin/sbatch" in source
    assert "slurmd" not in source
    assert "State=DRAIN" not in source
    assert "State=RESUME" not in source
    assert "state: absent" in source
    assert "rm " not in source
