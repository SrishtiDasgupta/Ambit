from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_native_launch_qualification_v01.yml"


def test_qualification_is_login_side_read_only_and_source_bound() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "hosts: login" in source
    assert "verify-allocation" in source
    assert "ambit_native_qualification_executable_sha256" in source
    assert "changed_when: false" in source
    assert "ansible.builtin.copy" not in source
    assert "ansible.builtin.file" not in source
    assert "state: absent" not in source
    assert "rm " not in source


def test_qualification_requires_multinode_multirank_complete_capture() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "node_count'] | int >= 4" in source
    assert "ranks_per_node'] | int >= 2" in source
    assert "launch_authorized']" in source
    assert "capture_qualified']" in source
    assert "evidence_total_bytes'] | int > 0" in source
    assert "max_launch_gate_duration_ns" in source
    assert "max_transfer_duration_ns" in source
    assert "verification=pass" in source
