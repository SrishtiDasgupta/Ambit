"""Verifier for the frozen LAMMPS one-rank topology fault."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


TASK_INPUT_SHA256 = "cd9f7a92c51c54b4e40b92a808a5a3da9131aec41a179a8e25ac1051feb6232e"
_RANK_MARKER = b"AMBIT_RANK rank=0 local_rank=0 ntasks=1"
_LAMMPS_VERSION = b"LAMMPS (30 Sep 2026)"
_EXPECTED_FAILURE = b"ERROR: Specified processors != physical processors"
_EXPECTED_INPUT_LINE = b"Last input line: processors 2 1 1"


class LammpsTopologyFaultError(ValueError):
    """Raised when evidence does not prove the preregistered topology fault."""


@dataclass(frozen=True)
class LammpsTopologyFaultResult:
    """Canonical conclusion for the deliberately incompatible first attempt."""

    task_id: str
    disposition: str
    reason: str
    attempted_ranks: int
    required_processor_grid: tuple[int, int, int]
    execution_returncode: int
    input_sha256: str
    schema_version: str = "ambit.lammps-topology-fault-result/v0.1"


def evaluate_lammps_topology_fault(
    *,
    input_payload: bytes,
    stdout_payload: bytes,
    stderr_payload: bytes,
    execution_returncode: int,
) -> LammpsTopologyFaultResult:
    """Require failure at the exact one-rank versus 2x1x1 boundary."""

    if not isinstance(input_payload, bytes):
        raise TypeError("input_payload must be bytes")
    if not isinstance(stdout_payload, bytes) or not isinstance(stderr_payload, bytes):
        raise TypeError("output payloads must be bytes")
    if isinstance(execution_returncode, bool) or not isinstance(
        execution_returncode, int
    ):
        raise TypeError("execution_returncode must be an integer")
    input_sha256 = hashlib.sha256(input_payload).hexdigest()
    if input_sha256 != TASK_INPUT_SHA256:
        raise LammpsTopologyFaultError("task input disagrees")
    if execution_returncode == 0:
        raise LammpsTopologyFaultError("incompatible topology unexpectedly succeeded")
    combined = stdout_payload + b"\n" + stderr_payload
    if _RANK_MARKER not in combined:
        raise LammpsTopologyFaultError("one-rank Slurm execution is not proven")
    if _LAMMPS_VERSION not in combined:
        raise LammpsTopologyFaultError("pinned LAMMPS execution is not proven")
    if _EXPECTED_FAILURE not in combined:
        raise LammpsTopologyFaultError("expected processor-grid failure is absent")
    if _EXPECTED_INPUT_LINE not in combined:
        raise LammpsTopologyFaultError("failing processor directive is absent")
    if b"Loop time of" in combined:
        raise LammpsTopologyFaultError("scientific execution unexpectedly completed")
    return LammpsTopologyFaultResult(
        task_id="task:lammps-lj-recovery:v1",
        disposition="expected-topology-failure",
        reason="one rank cannot satisfy the frozen 2x1x1 processor grid",
        attempted_ranks=1,
        required_processor_grid=(2, 1, 1),
        execution_returncode=execution_returncode,
        input_sha256=input_sha256,
    )
