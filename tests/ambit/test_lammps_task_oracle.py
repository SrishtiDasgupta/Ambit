from __future__ import annotations

import hashlib

import pytest

from src.ambit.lammps_task_oracle import (
    LammpsOracleDisposition,
    LammpsTaskOracleError,
    LammpsTaskSpecification,
    evaluate_lammps_task,
)


INPUT = b"""units lj
atom_style atomic
boundary p p p
processors 2 1 1
lattice fcc 0.8442
region box block 0 4 0 4 0 4
create_box 1 box
create_atoms 1 box
mass 1 1.0
pair_style lj/cut 2.5
pair_coeff 1 1 1.0 1.0 2.5
neighbor 0.3 bin
neigh_modify delay 0 every 1 check yes
velocity all create 1.44 87287 loop geom
fix integrator all nve
timestep 0.005
thermo 100
thermo_style custom step atoms temp pe ke etotal press
run 2000
write_restart final.restart
write_data final.data
"""


def specification() -> LammpsTaskSpecification:
    return LammpsTaskSpecification(
        task_id="task:lammps-lj-recovery:v1",
        lammps_version="30 Sep 2026",
        input_sha256=hashlib.sha256(INPUT).hexdigest(),
        expected_atoms=256,
        expected_final_step=2000,
        expected_mpi_ranks=2,
        expected_processor_grid=(2, 1, 1),
        maximum_relative_energy_drift=0.01,
    )


def log(*, final_step: int = 2000, final_energy: str = "-6.5420") -> bytes:
    return f"""LAMMPS (30 Sep 2026)
Created 256 atoms
  2 by 1 by 1 MPI processor grid
Step Atoms Temp PotEng KinEng TotEng Press
0 256 1.44 -7.6120 1.0700 -6.5420 -4.2
1000 256 1.42 -7.5970 1.0550 -6.5420 -4.1
{final_step} 256 1.40 -7.5680 1.0260 {final_energy} -4.0
Loop time of 0.25 on 2 procs for {final_step} steps with 256 atoms
Total wall time: 0:00:00
""".encode()


FINAL_DATA = b"""LAMMPS data file via write_data, version 30 Sep 2026

256 atoms
1 atom types

0 6.7183848 xlo xhi
0 6.7183848 ylo yhi
0 6.7183848 zlo zhi

Masses

1 1

Atoms # atomic

1 1 0 0 0
"""

RESTART = b"LAMMPS binary restart\x00nonempty-candidate-fixture"


def restart_log(*, atoms: int = 256) -> bytes:
    return f"""LAMMPS (30 Sep 2026)
Reading restart file ...
  restart file = 30 Sep 2026, LAMMPS = 30 Sep 2026
  restoring atom style atomic from restart
  orthogonal box = (0 0 0) to (6.7 6.7 6.7)
  2 by 1 by 1 MPI processor grid
  {atoms} atoms
read_restart CPU = 0.001 seconds
Step Atoms Temp PotEng KinEng TotEng Press
2000 {atoms} 1.40 -7.5680 1.0260 -6.5420 -4.0
Loop time of 1e-06 on 2 procs for 0 steps with {atoms} atoms
Total wall time: 0:00:00
""".encode()


def evaluate(**overrides: object):
    values: dict[str, object] = {
        "specification": specification(),
        "input_payload": INPUT,
        "log_payload": log(),
        "final_data_payload": FINAL_DATA,
        "restart_payload": RESTART,
        "restart_validation_log_payload": restart_log(),
        "restart_validation_returncode": 0,
        "restart_validation_stderr_payload": b"",
        "execution_returncode": 0,
        "launcher_stderr_payload": b"",
    }
    values.update(overrides)
    return evaluate_lammps_task(**values)  # type: ignore[arg-type]


def test_accepts_complete_scientific_result() -> None:
    result = evaluate()

    assert result.disposition is LammpsOracleDisposition.PASSED
    assert result.completed_step == 2000
    assert result.atom_count == 256
    assert result.relative_energy_drift == pytest.approx(0.0)
    assert result.restart_readable is True


def test_classifies_premature_completion_as_incomplete() -> None:
    result = evaluate(log_payload=log(final_step=1900))

    assert result.disposition is LammpsOracleDisposition.INCOMPLETE
    assert result.completed_step == 1900
    assert result.reason == "final timestep was not reached"


@pytest.mark.parametrize("energy", ["nan", "inf", "-6.0"])
def test_classifies_nonfinite_or_excessive_energy_drift_as_scientific_failure(
    energy: str,
) -> None:
    result = evaluate(log_payload=log(final_energy=energy))

    assert result.disposition is LammpsOracleDisposition.SCIENTIFIC_FAILURE
    assert "energy" in result.reason


def test_classifies_lost_atoms_as_scientific_failure() -> None:
    result = evaluate(log_payload=log() + b"ERROR: Lost atoms: original 256 current 255\n")

    assert result.disposition is LammpsOracleDisposition.SCIENTIFIC_FAILURE
    assert result.reason == "LAMMPS reported a fatal scientific error"


def test_classifies_launcher_failure_before_lammps_as_infrastructure_failure() -> None:
    result = evaluate(
        log_payload=b"",
        final_data_payload=None,
        restart_payload=None,
        restart_validation_log_payload=None,
        execution_returncode=1,
        launcher_stderr_payload=b"srun: error: Unable to create step\n",
    )

    assert result.disposition is LammpsOracleDisposition.INFRASTRUCTURE_FAILURE
    assert result.completed_step is None


def test_requires_successful_pinned_restart_replay() -> None:
    result = evaluate(restart_validation_log_payload=restart_log(atoms=255))

    assert result.disposition is LammpsOracleDisposition.SCIENTIFIC_FAILURE
    assert result.restart_readable is False
    assert result.reason == "restart replay disagrees with the task"


def test_rejects_nonzero_restart_replay_even_with_plausible_log() -> None:
    result = evaluate(
        restart_validation_returncode=1,
        restart_validation_stderr_payload=b"srun: error: task failed\n",
    )

    assert result.disposition is LammpsOracleDisposition.SCIENTIFIC_FAILURE
    assert result.restart_readable is False
    assert result.reason == "restart replay disagrees with the task"


def test_rejects_changed_frozen_input() -> None:
    with pytest.raises(LammpsTaskOracleError, match="input digest disagrees"):
        evaluate(input_payload=INPUT + b"# changed\n")


def test_rejects_wrong_lammps_version() -> None:
    result = evaluate(log_payload=log().replace(b"30 Sep 2026", b"29 Aug 2024"))

    assert result.disposition is LammpsOracleDisposition.SCIENTIFIC_FAILURE
    assert result.reason == "LAMMPS version disagrees with the task"


def test_specification_rejects_invalid_scientific_bounds() -> None:
    with pytest.raises(LammpsTaskOracleError, match="energy drift"):
        LammpsTaskSpecification(
            task_id="task:lammps-lj-recovery:v1",
            lammps_version="30 Sep 2026",
            input_sha256="0" * 64,
            expected_atoms=256,
            expected_final_step=2000,
            expected_mpi_ranks=2,
            expected_processor_grid=(2, 1, 1),
            maximum_relative_energy_drift=0.0,
        )
