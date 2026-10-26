from __future__ import annotations

import hashlib

import pytest

from src.ambit.lammps_task_oracle import (
    LammpsOracleDisposition,
    LammpsTaskOracleResult,
    LammpsTaskSpecification,
)
from src.ambit.storage.json_lammps_task_oracle import (
    LammpsTaskOracleDecodeError,
    decode_lammps_task_oracle_result,
    decode_lammps_task_specification,
    encode_lammps_task_oracle_result,
    encode_lammps_task_specification,
)


def specification() -> LammpsTaskSpecification:
    return LammpsTaskSpecification(
        task_id="task:lammps-lj-recovery:v1",
        lammps_version="30 Sep 2026",
        input_sha256=hashlib.sha256(b"input\n").hexdigest(),
        expected_atoms=256,
        expected_final_step=2000,
        expected_mpi_ranks=2,
        expected_processor_grid=(2, 1, 1),
        maximum_relative_energy_drift=0.01,
    )


def result() -> LammpsTaskOracleResult:
    return LammpsTaskOracleResult(
        task_id="task:lammps-lj-recovery:v1",
        disposition=LammpsOracleDisposition.PASSED,
        reason="scientific completion and restart replay agree",
        completed_step=2000,
        atom_count=256,
        initial_total_energy=-6.542,
        final_total_energy=-6.541,
        relative_energy_drift=0.000152858,
        restart_readable=True,
    )


def test_specification_round_trips_canonically() -> None:
    payload = encode_lammps_task_specification(specification())

    assert decode_lammps_task_specification(payload) == specification()
    assert payload.endswith(b"\n")


def test_result_round_trips_canonically() -> None:
    payload = encode_lammps_task_oracle_result(result())

    assert decode_lammps_task_oracle_result(payload) == result()


@pytest.mark.parametrize(
    "payload",
    [
        b"{}\n",
        encode_lammps_task_specification(specification()).replace(b"\n", b""),
        encode_lammps_task_specification(specification()).replace(
            b'"expected_atoms":256', b'"expected_atoms":256,"extra":true'
        ),
    ],
)
def test_specification_rejects_invalid_or_noncanonical_json(payload: bytes) -> None:
    with pytest.raises(LammpsTaskOracleDecodeError):
        decode_lammps_task_specification(payload)


def test_result_rejects_nonfinite_json() -> None:
    payload = encode_lammps_task_oracle_result(result()).replace(
        b'"final_total_energy":-6.541', b'"final_total_energy":NaN'
    )
    with pytest.raises(LammpsTaskOracleDecodeError):
        decode_lammps_task_oracle_result(payload)
