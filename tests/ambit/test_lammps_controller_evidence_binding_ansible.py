from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_controller_evidence_binding_v01.yml"


def test_binding_playbook_is_source_bound_and_single_node() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: white-lion-node3" in text
    assert "inventory_hostname == 'white-lion-node3'" in text
    assert "lammps_controller_evidence_binding_cli" in text
    assert "qualification_preservation_root" in text
    assert "controller_records" in text
    assert "implementation_sha256s" in text
    assert "Independently replay" in text
    assert "verification == 'pass'" in text
    assert "state: absent" not in text
