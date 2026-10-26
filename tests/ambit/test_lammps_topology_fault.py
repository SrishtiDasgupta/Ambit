from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.lammps_topology_fault import (
    LammpsTopologyFaultError,
    evaluate_lammps_topology_fault,
)


ROOT = Path(__file__).resolve().parents[2]
INPUT = (ROOT / "deploy/ansible/lammps_lj_task_v01.in").read_bytes()
STDOUT = b"""AMBIT_RANK rank=0 local_rank=0 ntasks=1 job_id=1 step_id=0 node=n cpus=0
LAMMPS (30 Sep 2026)
ERROR: Specified processors != physical processors (src/comm.cpp:391)
Last input line: processors 2 1 1
"""


def test_accepts_only_the_preregistered_topology_failure() -> None:
    result = evaluate_lammps_topology_fault(
        input_payload=INPUT,
        stdout_payload=STDOUT,
        stderr_payload=b"srun: task 0 exited with exit code 1\n",
        execution_returncode=1,
    )

    assert result.disposition == "expected-topology-failure"
    assert result.attempted_ranks == 1
    assert result.required_processor_grid == (2, 1, 1)


@pytest.mark.parametrize(
    ("stdout", "returncode"),
    [
        (STDOUT, 0),
        (STDOUT.replace(b"ntasks=1", b"ntasks=2"), 1),
        (STDOUT.replace(b"LAMMPS (30 Sep 2026)", b"LAMMPS (other)"), 1),
        (STDOUT.replace(b"Specified processors", b"Another failure"), 1),
        (STDOUT.replace(b"processors 2 1 1", b"processors 1 1 1"), 1),
        (STDOUT + b"Loop time of 1 on 1 procs\n", 1),
    ],
)
def test_rejects_wrong_failure_boundaries(stdout: bytes, returncode: int) -> None:
    with pytest.raises(LammpsTopologyFaultError):
        evaluate_lammps_topology_fault(
            input_payload=INPUT,
            stdout_payload=stdout,
            stderr_payload=b"",
            execution_returncode=returncode,
        )


def test_rejects_changed_scientific_input() -> None:
    with pytest.raises(LammpsTopologyFaultError, match="input disagrees"):
        evaluate_lammps_topology_fault(
            input_payload=INPUT + b"# changed\n",
            stdout_payload=STDOUT,
            stderr_payload=b"",
            execution_returncode=1,
        )
