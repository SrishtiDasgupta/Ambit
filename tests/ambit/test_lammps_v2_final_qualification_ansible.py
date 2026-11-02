from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
ANSIBLE = ROOT / "deploy/ansible"
TASK = ANSIBLE / "lammps_task_fixture_qualification_v02.yml"
TASK_RUNNER = ANSIBLE / "run_lammps_task_fixture_qualification_v02.sh"
MPI = ANSIBLE / "lammps_mpi_runtime_qualification_v02.yml"
MPI_RUNNER = ANSIBLE / "run_lammps_mpi_runtime_qualification_v02.sh"


def _read(path: Path) -> str:
    assert path.is_file()
    return path.read_text(encoding="utf-8")


def test_v2_task_fixture_is_exact_eight_rank_manifest_last() -> None:
    source = _read(TASK)
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "white-lion-node3"
    assert "task:lammps-lj-recovery:v2" in source
    assert "ambit.lammps-task-fixture-qualification/v0.2" in source
    assert "lammps_lj_task_v02.in" in source
    assert "lammps_lj_restart_validate_v02.in" in source
    assert "lammps_lj_task_oracle_v02.json" in source
    assert "lammps_workflow_tool_contract_v02.json" in source
    assert "--nodes=4" in source
    assert "--ntasks=8" in source
    assert "--ntasks-per-node=2" in source
    assert "processor_grid" in source
    assert "[4, 2, 1]" in source
    assert "task_contract_sha256" in source
    assert "'oracle_sha256': ambit_lammps_v2_oracle_sha256" in source
    assert "oracle_specification_sha256" in source
    assert "qualification_manifest_sha256" in source
    assert "ambit_lammps_v2_sealed_files.matched == 23" in source
    assert source.index("Write qualification source manifest") < source.index(
        "Write v2 task-fixture qualification result"
    )
    assert source.index("Write checksum manifest last") < source.index(
        "Publish v2 task-fixture qualification atomically"
    )
    assert "state: absent" not in source
    assert "ansible.builtin.shell" not in source
    assert "ansible.builtin.raw" not in source


def test_v2_mpi_runtime_is_exact_four_node_image_bound() -> None:
    source = _read(MPI)
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "white-lion-node3"
    assert "task:lammps-lj-recovery:v2" in source
    assert "ambit.lammps-mpi-runtime-qualification/v0.2" in source
    assert "--nodes=4" in source
    assert "--ntasks=8" in source
    assert "--ntasks-per-node=2" in source
    assert "--mpi=pmi2" in source
    assert "image_sha256" in source
    assert "build_provenance_sha256" in source
    assert "qualification_manifest_sha256" in source
    assert "ambit_lammps_mpi_v2_sealed_files.matched == 10" in source
    assert source.index("Write runtime source manifest") < source.index(
        "Write v2 MPI runtime qualification result"
    )
    assert source.index("Write checksum manifest last") < source.index(
        "Publish v2 MPI runtime qualification atomically"
    )
    assert "state: absent" not in source
    assert "ansible.builtin.shell" not in source
    assert "ansible.builtin.raw" not in source


def test_v2_launchers_use_only_canonical_wrapper() -> None:
    for path in (TASK_RUNNER, MPI_RUNNER):
        source = _read(path)
        assert "run_white_lion_ansible.sh" in source
        assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
        assert "ansible-playbook" not in source
