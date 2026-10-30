from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_native_slurm_json_probe_v01.yml"


def test_probe_is_read_only_login_only_and_pinned() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "hosts: login" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit_native_slurm_probe_scontrol_sha256" in source
    assert "changed_when: false" in source
    assert "show\n          - job" in source
    assert "--json" in source
    assert "scontrol update" not in source
    assert "scontrol release" not in source


def test_probe_reports_unmodified_scheduler_json() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "scheduler_json=" in source
    assert "verification=observation-only" in source
