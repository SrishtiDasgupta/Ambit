from __future__ import annotations

import hashlib
from pathlib import Path

from src.ambit.storage.json_lammps_task_oracle import (
    decode_lammps_task_specification,
)


ROOT = Path(__file__).resolve().parents[2]
TASK_INPUT = ROOT / "deploy" / "ansible" / "lammps_lj_task_v01.in"
RESTART_INPUT = (
    ROOT / "deploy" / "ansible" / "lammps_lj_restart_validate_v01.in"
)
SPECIFICATION = (
    ROOT / "deploy" / "ansible" / "lammps_lj_task_oracle_v01.json"
)
TASK_INPUT_V02 = ROOT / "deploy" / "ansible" / "lammps_lj_task_v02.in"
RESTART_INPUT_V02 = (
    ROOT / "deploy" / "ansible" / "lammps_lj_restart_validate_v02.in"
)
SPECIFICATION_V02 = (
    ROOT / "deploy" / "ansible" / "lammps_lj_task_oracle_v02.json"
)


def test_frozen_candidate_specification_binds_exact_scientific_input() -> None:
    task_input = TASK_INPUT.read_bytes()
    specification = decode_lammps_task_specification(SPECIFICATION.read_bytes())

    assert specification.task_id == "task:lammps-lj-recovery:v1"
    assert specification.input_sha256 == hashlib.sha256(task_input).hexdigest()
    assert specification.expected_atoms == 256
    assert specification.expected_final_step == 2000
    assert specification.expected_mpi_ranks == 2
    assert specification.expected_processor_grid == (2, 1, 1)


def test_scientific_input_fixes_nve_topology_and_required_outputs() -> None:
    source = TASK_INPUT.read_text(encoding="ascii")

    assert "processors 2 1 1\n" in source
    assert "fix integrator all nve\n" in source
    assert "timestep 0.005\n" in source
    assert "run 2000\n" in source
    assert "write_restart final.restart\n" in source
    assert "write_data final.data\n" in source
    assert "shell " not in source
    assert "python " not in source


def test_restart_validation_is_read_only_and_zero_step() -> None:
    source = RESTART_INPUT.read_text(encoding="ascii")

    assert "processors 2 1 1\n" in source
    assert "read_restart final.restart\n" in source
    assert "run 0\n" in source
    assert "write_" not in source


def test_v02_binds_the_multi_node_multi_rank_scientific_topology() -> None:
    task_input = TASK_INPUT_V02.read_bytes()
    specification = decode_lammps_task_specification(
        SPECIFICATION_V02.read_bytes()
    )

    assert specification.task_id == "task:lammps-lj-recovery:v2"
    assert specification.input_sha256 == hashlib.sha256(task_input).hexdigest()
    assert specification.expected_atoms == 256
    assert specification.expected_final_step == 2000
    assert specification.expected_mpi_ranks == 8
    assert specification.expected_processor_grid == (4, 2, 1)


def test_v02_restart_validation_preserves_the_eight_rank_grid() -> None:
    task = TASK_INPUT_V02.read_text(encoding="ascii")
    restart = RESTART_INPUT_V02.read_text(encoding="ascii")

    assert "processors 4 2 1\n" in task
    assert "processors 4 2 1\n" in restart
    assert "fix integrator all nve\n" in task
    assert "run 2000\n" in task
    assert "read_restart final.restart\n" in restart
    assert "run 0\n" in restart
    assert "write_" not in restart
