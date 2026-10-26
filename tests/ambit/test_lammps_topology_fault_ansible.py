from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_topology_fault_qualification_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_topology_fault_qualification_v01.sh"


def read(path: Path) -> str:
    assert path.is_file(), f"required topology-fault source is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_playbook_is_one_rank_source_bound_and_fail_closed() -> None:
    source = read(PLAYBOOK)
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "white-lion-node3"
    assert play["gather_facts"] is False
    assert "ansible_play_hosts_all | length == 1" in source
    assert "--ntasks=1" in source
    assert "--mpi=pmi2" in source
    assert "--cpu-bind=verbose,cores" in source
    assert "lammps_topology_fault_cli" in source
    assert "expected-topology-failure" in source
    assert "PYTHONDONTWRITEBYTECODE: '1'" in source
    assert "ambit_lammps_fault_sealed_files.matched == 11" in source
    assert "failed_when: false" in source
    assert source.index("Write checksum manifest last") < source.index(
        "Publish complete topology-fault qualification atomically"
    )
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source
    assert "/usr/bin/rm" not in source
    assert " rm " not in source


def test_launcher_uses_white_lion_wrapper_and_hashes_all_sources() -> None:
    source = read(LAUNCHER)

    assert 'if [[ "$#" -ne 1 ]]' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert "ansible-playbook" not in source
    for name in (
        "task_input_sha256",
        "playbook_sha256",
        "verifier_sha256",
        "verifier_cli_sha256",
    ):
        assert name in source
