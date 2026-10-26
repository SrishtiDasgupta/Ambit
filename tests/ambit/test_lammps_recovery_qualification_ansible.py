from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_recovery_qualification_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_recovery_qualification_v01.sh"


def read(path: Path) -> str:
    assert path.is_file(), f"required recovery source is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_recovery_playbook_orders_fault_repair_and_source_bound_assembly() -> None:
    source = read(PLAYBOOK)
    documents = yaml.safe_load(source)

    assert documents[0]["import_playbook"] == "lammps_topology_fault_qualification_v01.yml"
    assert documents[1]["import_playbook"] == "lammps_task_fixture_qualification_v01.yml"
    assert documents[2]["hosts"] == "white-lion-node3"
    assert documents[2]["gather_facts"] is False
    assert source.index("lammps_topology_fault_qualification_v01.yml") < source.index(
        "lammps_task_fixture_qualification_v01.yml"
    )
    assert "expected-topology-failure" in source
    assert "retry-once-with-two-ranks-and-unchanged-input" in source
    assert "fixture-qualified-not-admitted" in source
    assert "recovery-qualified-not-admitted" in source
    assert "source_sequence" in source
    assert "ambit_lammps_recovery_sealed_files.matched == 8" in source
    assert source.index("Write recovery checksum manifest last") < source.index(
        "Publish complete recovery qualification atomically"
    )
    assert "state: absent" not in source
    assert "/usr/bin/rm" not in source
    assert " rm " not in source


def test_launcher_hashes_all_imported_and_assembly_sources() -> None:
    source = read(LAUNCHER)

    assert 'if [[ "$#" -ne 3 ]]' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert '"$script_dir/lammps_recovery_qualification_v01.yml"' in source
    assert "ansible-playbook" not in source
    for name in (
        "recovery_playbook_sha256",
        "fault_playbook_sha256",
        "fixture_playbook_sha256",
        "task_input_sha256",
        "restart_input_sha256",
        "specification_sha256",
        "fault_verifier_sha256",
        "fault_verifier_cli_sha256",
        "oracle_sha256",
        "oracle_cli_sha256",
        "oracle_codec_sha256",
    ):
        assert name in source
