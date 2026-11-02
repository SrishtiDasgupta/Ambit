from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_evidence_preservation_index_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_evidence_preservation_index_v01.sh"


def test_playbook_is_single_node_source_bound_and_replayed() -> None:
    source = PLAYBOOK.read_text()
    play = yaml.safe_load(source)[0]
    assert play["hosts"] == "white-lion-node3"
    assert "direct_preservations" in source
    assert "controller_bindings" in source
    assert "lammps_evidence_preservation_index_cli" in source
    assert "preservation-complete" in source
    assert "Independently replay preservation index" in source
    assert "state: absent" not in source


def test_launcher_uses_canonical_wrapper_and_absolute_vars_file() -> None:
    source = LAUNCHER.read_text()
    assert 'if [[ "$#" -ne 2 ]]' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert "run_white_lion_ansible.sh" in source
    assert "ansible-playbook" not in source
    assert '[[ "$vars_file" != /*' in source
