from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "lammps_mpi_runtime_qualification_v01.yml"
LAUNCHER = ROOT / "deploy" / "ansible" / "run_lammps_mpi_runtime_qualification_v01.sh"
INPUT = ROOT / "deploy" / "ansible" / "lammps_mpi_smoke_v01.in"

SIF_SHA256 = "a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4"


def _read(path: Path) -> str:
    assert path.is_file(), f"required LAMMPS MPI runtime file is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_smoke_input_is_small_deterministic_and_zero_step() -> None:
    source = _read(INPUT)

    assert "units lj" in source
    assert "lattice fcc 0.8442" in source
    assert "region box block 0 2 0 2 0 2" in source
    assert "velocity all create 1.44 87287 loop geom" in source
    assert "pair_coeff 1 1 1.0 1.0 2.5" in source
    assert "pair_coeff 1 1.0 1.0 2.5" not in source
    assert "thermo_style custom step atoms temp pe ke etotal press" in source
    assert "run 0" in source
    assert "write_data final.data" in source
    assert "shell" not in source


def test_playbook_is_two_rank_source_bound_and_manifest_last() -> None:
    playbook = yaml.safe_load(_read(PLAYBOOK))[0]
    source = _read(PLAYBOOK)

    assert playbook["hosts"] == "white-lion-node3"
    assert playbook["gather_facts"] is False
    assert "ansible_play_hosts_all | length == 1" in source
    assert SIF_SHA256 in source
    assert "/usr/bin/srun" in source
    assert "--nodes=1" in source
    assert "--ntasks=2" in source
    assert "--ntasks-per-node=2" in source
    assert "--cpus-per-task=1" in source
    assert "--cpu-bind=verbose,cores" in source
    assert "--mpi=pmi2" in source
    assert "--nodelist=white-lion-node3" in source
    assert "--mem=1G" in source
    assert "/usr/bin/apptainer" in source
    assert "/opt/ambit/lammps/bin/lmp" in source
    assert "OMP_NUM_THREADS" in source
    assert "SLURM_NTASKS" in source
    assert "MPI processor grid" in source
    assert "Loop time of" in source
    assert "SHA256SUMS" in source
    assert source.index("Write checksum manifest last") < source.index(
        "Publish complete runtime qualification atomically"
    )
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source


def test_launcher_uses_white_lion_wrapper_and_explicit_qualification_id() -> None:
    source = _read(LAUNCHER)

    assert 'if [[ "$#" -ne 1 ]]' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert "export AMBIT_ANSIBLE_LIMIT" in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert '"$script_dir/lammps_mpi_runtime_qualification_v01.yml"' in source
    assert "ansible-playbook" not in source
    assert "ambit_lammps_mpi_runtime_qualification_id" in source
    assert "ambit_lammps_mpi_runtime_playbook_sha256" in source
