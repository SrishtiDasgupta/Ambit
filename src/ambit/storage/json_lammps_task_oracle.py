"""Canonical JSON codecs for the LAMMPS scientific task oracle."""

from __future__ import annotations

import json

from ..lammps_task_oracle import (
    LammpsOracleDisposition,
    LammpsTaskOracleError,
    LammpsTaskOracleResult,
    LammpsTaskSpecification,
)


class LammpsTaskOracleDecodeError(ValueError):
    """Raised when a LAMMPS oracle document is invalid or noncanonical."""


_SPECIFICATION_FIELDS = {
    "schema_version",
    "task_id",
    "lammps_version",
    "input_sha256",
    "expected_atoms",
    "expected_final_step",
    "expected_mpi_ranks",
    "expected_processor_grid",
    "maximum_relative_energy_drift",
}
_RESULT_FIELDS = {
    "schema_version",
    "task_id",
    "disposition",
    "reason",
    "completed_step",
    "atom_count",
    "initial_total_energy",
    "final_total_energy",
    "relative_energy_drift",
    "restart_readable",
}


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _object(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("field set")
    return value


def encode_lammps_task_specification(value: LammpsTaskSpecification) -> bytes:
    if not isinstance(value, LammpsTaskSpecification):
        raise TypeError("value must be LammpsTaskSpecification")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "task_id": value.task_id,
            "lammps_version": value.lammps_version,
            "input_sha256": value.input_sha256,
            "expected_atoms": value.expected_atoms,
            "expected_final_step": value.expected_final_step,
            "expected_mpi_ranks": value.expected_mpi_ranks,
            "expected_processor_grid": list(value.expected_processor_grid),
            "maximum_relative_energy_drift": value.maximum_relative_energy_drift,
        }
    )


def decode_lammps_task_specification(payload: bytes) -> LammpsTaskSpecification:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = _object(json.loads(payload), _SPECIFICATION_FIELDS)
        raw_grid = document["expected_processor_grid"]
        if not isinstance(raw_grid, list):
            raise ValueError("expected_processor_grid")
        value = LammpsTaskSpecification(
            task_id=document["task_id"],
            lammps_version=document["lammps_version"],
            input_sha256=document["input_sha256"],
            expected_atoms=document["expected_atoms"],
            expected_final_step=document["expected_final_step"],
            expected_mpi_ranks=document["expected_mpi_ranks"],
            expected_processor_grid=tuple(raw_grid),
            maximum_relative_energy_drift=document[
                "maximum_relative_energy_drift"
            ],
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        LammpsTaskOracleError,
    ) as exc:
        raise LammpsTaskOracleDecodeError(
            "LAMMPS task specification is invalid"
        ) from exc
    if encode_lammps_task_specification(value) != payload:
        raise LammpsTaskOracleDecodeError(
            "LAMMPS task specification is noncanonical"
        )
    return value


def encode_lammps_task_oracle_result(value: LammpsTaskOracleResult) -> bytes:
    if not isinstance(value, LammpsTaskOracleResult):
        raise TypeError("value must be LammpsTaskOracleResult")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "task_id": value.task_id,
            "disposition": value.disposition.value,
            "reason": value.reason,
            "completed_step": value.completed_step,
            "atom_count": value.atom_count,
            "initial_total_energy": value.initial_total_energy,
            "final_total_energy": value.final_total_energy,
            "relative_energy_drift": value.relative_energy_drift,
            "restart_readable": value.restart_readable,
        }
    )


def decode_lammps_task_oracle_result(payload: bytes) -> LammpsTaskOracleResult:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = _object(json.loads(payload), _RESULT_FIELDS)
        value = LammpsTaskOracleResult(
            task_id=document["task_id"],
            disposition=LammpsOracleDisposition(document["disposition"]),
            reason=document["reason"],
            completed_step=document["completed_step"],
            atom_count=document["atom_count"],
            initial_total_energy=document["initial_total_energy"],
            final_total_energy=document["final_total_energy"],
            relative_energy_drift=document["relative_energy_drift"],
            restart_readable=document["restart_readable"],
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        LammpsTaskOracleError,
    ) as exc:
        raise LammpsTaskOracleDecodeError(
            "LAMMPS task oracle result is invalid"
        ) from exc
    if encode_lammps_task_oracle_result(value) != payload:
        raise LammpsTaskOracleDecodeError(
            "LAMMPS task oracle result is noncanonical"
        )
    return value
