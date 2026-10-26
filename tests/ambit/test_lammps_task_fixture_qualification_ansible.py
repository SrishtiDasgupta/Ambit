from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "lammps_task_fixture_qualification_v01.yml"
LAUNCHER = (
    ROOT / "deploy" / "ansible" / "run_lammps_task_fixture_qualification_v01.sh"
)

SIF_SHA256 = "a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4"


def read(path: Path) -> str:
    assert path.is_file(), f"required task-fixture source is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_playbook_is_single_node_source_bound_and_manifest_last() -> None:
    source = read(PLAYBOOK)
    playbook = yaml.safe_load(source)[0]

    assert playbook["hosts"] == "white-lion-node3"
    assert playbook["gather_facts"] is False
    assert "ansible_play_hosts_all | length == 1" in source
    assert SIF_SHA256 in source
    assert "lammps_lj_task_v01.in" in source
    assert "lammps_lj_restart_validate_v01.in" in source
    assert "lammps_lj_task_oracle_v01.json" in source
    assert "lammps_task_oracle.py" in source
    assert "json_lammps_task_oracle.py" in source
    assert "--ntasks=2" in source
    assert "--mpi=pmi2" in source
    assert "--cpu-bind=verbose,cores" in source
    assert "--execution-returncode" in source
    assert "--restart-validation-returncode" in source
    assert "['disposition'] == 'passed'" in source
    assert "PYTHONDONTWRITEBYTECODE: '1'" in source
    assert "ambit_lammps_task_fixture_sealed_files.matched == 21" in source
    assert source.index("Write checksum manifest last") < source.index(
        "Publish complete task-fixture qualification atomically"
    )
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source


def test_launcher_uses_canonical_wrapper_and_hashes_every_mutable_source() -> None:
    source = read(LAUNCHER)

    assert 'if [[ "$#" -ne 1 ]]' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert "export AMBIT_ANSIBLE_LIMIT" in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert '"$script_dir/lammps_task_fixture_qualification_v01.yml"' in source
    assert "ansible-playbook" not in source
    for variable in (
        "task_input_sha256",
        "restart_input_sha256",
        "specification_sha256",
        "playbook_sha256",
        "oracle_sha256",
        "oracle_cli_sha256",
        "oracle_codec_sha256",
    ):
        assert variable in source


def test_playbook_preserves_failure_evidence_without_cleanup() -> None:
    source = read(PLAYBOOK)

    assert "failed_when: false" in source
    assert "task.stdout" in source
    assert "task.stderr" in source
    assert "restart-validation.stdout" in source
    assert "restart-validation.stderr" in source
    assert "oracle-result.json" in source
    assert "qualification.json" in source
    assert "/usr/bin/rm" not in source
    assert " rm " not in source
