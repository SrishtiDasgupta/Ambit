"""Deterministic scientific oracle for the admitted LAMMPS task candidate."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TASK_ID = re.compile(r"^task:[a-z0-9][a-z0-9._-]*:v[1-9][0-9]*$")
_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")
_THERMO_HEADER = ("Step", "Atoms", "Temp", "PotEng", "KinEng", "TotEng", "Press")
_CHECKPOINT_SCHEMA = "ambit.lammps-task-oracle-specification/v0.2"
_LOOP = re.compile(r"\s*Loop time of \S+ on (\d+) procs for (\d+) steps with (\d+) atoms\s*")
_FATAL_MARKERS = (
    "ERROR:",
    "Lost atoms:",
    "Non-numeric pressure",
)


class LammpsTaskOracleError(ValueError):
    """Raised when the oracle specification or its evidence is invalid."""


class LammpsOracleDisposition(str, Enum):
    """Scientific and infrastructure outcomes kept distinct from evidence errors."""

    PASSED = "passed"
    SCIENTIFIC_FAILURE = "scientific-failure"
    INCOMPLETE = "incomplete"
    INFRASTRUCTURE_FAILURE = "infrastructure-failure"


@dataclass(frozen=True)
class LammpsTaskSpecification:
    """Frozen scientific predicates for one LAMMPS task version."""

    task_id: str
    lammps_version: str
    input_sha256: str
    expected_atoms: int
    expected_final_step: int
    expected_mpi_ranks: int
    expected_processor_grid: tuple[int, int, int]
    maximum_relative_energy_drift: float
    schema_version: str = "ambit.lammps-task-oracle-specification/v0.1"

    def __post_init__(self) -> None:
        if self.schema_version not in ("ambit.lammps-task-oracle-specification/v0.1", _CHECKPOINT_SCHEMA):
            raise LammpsTaskOracleError("unsupported specification schema")
        if self.schema_version == _CHECKPOINT_SCHEMA and self.expected_final_step != 3000:
            raise LammpsTaskOracleError("checkpoint-route specification requires step 3000")
        if not isinstance(self.task_id, str) or _TASK_ID.fullmatch(self.task_id) is None:
            raise LammpsTaskOracleError("task_id is invalid")
        if (
            not isinstance(self.lammps_version, str)
            or _VERSION.fullmatch(self.lammps_version) is None
        ):
            raise LammpsTaskOracleError("lammps_version is invalid")
        if (
            not isinstance(self.input_sha256, str)
            or _SHA256.fullmatch(self.input_sha256) is None
        ):
            raise LammpsTaskOracleError("input_sha256 is invalid")
        for field, value in (
            ("expected_atoms", self.expected_atoms),
            ("expected_final_step", self.expected_final_step),
            ("expected_mpi_ranks", self.expected_mpi_ranks),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise LammpsTaskOracleError(f"{field} must be positive")
        if (
            not isinstance(self.expected_processor_grid, tuple)
            or len(self.expected_processor_grid) != 3
            or any(
                isinstance(value, bool) or not isinstance(value, int) or value <= 0
                for value in self.expected_processor_grid
            )
            or math.prod(self.expected_processor_grid) != self.expected_mpi_ranks
        ):
            raise LammpsTaskOracleError("processor grid must match MPI ranks")
        if (
            isinstance(self.maximum_relative_energy_drift, bool)
            or not isinstance(self.maximum_relative_energy_drift, (int, float))
            or not math.isfinite(self.maximum_relative_energy_drift)
            or self.maximum_relative_energy_drift <= 0.0
            or self.maximum_relative_energy_drift >= 1.0
        ):
            raise LammpsTaskOracleError("maximum relative energy drift is invalid")


@dataclass(frozen=True)
class LammpsTaskOracleResult:
    """One deterministic classification of source-bound LAMMPS outputs."""

    task_id: str
    disposition: LammpsOracleDisposition
    reason: str
    completed_step: int | None
    atom_count: int | None
    initial_total_energy: float | None
    final_total_energy: float | None
    relative_energy_drift: float | None
    restart_readable: bool
    schema_version: str = "ambit.lammps-task-oracle-result/v0.1"

    def __post_init__(self) -> None:
        if self.schema_version != "ambit.lammps-task-oracle-result/v0.1":
            raise LammpsTaskOracleError("unsupported result schema")
        if not isinstance(self.task_id, str) or _TASK_ID.fullmatch(self.task_id) is None:
            raise LammpsTaskOracleError("result task_id is invalid")
        if not isinstance(self.disposition, LammpsOracleDisposition):
            raise LammpsTaskOracleError("result disposition is invalid")
        if (
            not isinstance(self.reason, str)
            or not self.reason
            or not self.reason.isascii()
            or "\x00" in self.reason
        ):
            raise LammpsTaskOracleError("result reason is invalid")
        for field, value in (
            ("completed_step", self.completed_step),
            ("atom_count", self.atom_count),
        ):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise LammpsTaskOracleError(f"result {field} is invalid")
        for field, value in (
            ("initial_total_energy", self.initial_total_energy),
            ("final_total_energy", self.final_total_energy),
            ("relative_energy_drift", self.relative_energy_drift),
        ):
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise LammpsTaskOracleError(f"result {field} is invalid")
        if self.relative_energy_drift is not None and self.relative_energy_drift < 0:
            raise LammpsTaskOracleError("result relative_energy_drift is invalid")
        if not isinstance(self.restart_readable, bool):
            raise LammpsTaskOracleError("result restart_readable is invalid")
        if self.disposition is LammpsOracleDisposition.PASSED and (
            self.completed_step is None
            or self.atom_count is None
            or self.initial_total_energy is None
            or self.final_total_energy is None
            or self.relative_energy_drift is None
            or not self.restart_readable
        ):
            raise LammpsTaskOracleError("passed result is incomplete")


@dataclass(frozen=True)
class _ThermoRow:
    step: int
    atoms: int
    temperature: float
    potential_energy: float
    kinetic_energy: float
    total_energy: float
    pressure: float


def _result(
    specification: LammpsTaskSpecification,
    disposition: LammpsOracleDisposition,
    reason: str,
    *,
    completed_step: int | None = None,
    atom_count: int | None = None,
    initial_total_energy: float | None = None,
    final_total_energy: float | None = None,
    relative_energy_drift: float | None = None,
    restart_readable: bool = False,
) -> LammpsTaskOracleResult:
    return LammpsTaskOracleResult(
        task_id=specification.task_id,
        disposition=disposition,
        reason=reason,
        completed_step=completed_step,
        atom_count=atom_count,
        initial_total_energy=initial_total_energy,
        final_total_energy=final_total_energy,
        relative_energy_drift=relative_energy_drift,
        restart_readable=restart_readable,
    )


def _payload(value: object, field: str, *, optional: bool = False) -> bytes | None:
    if value is None and optional:
        return None
    if not isinstance(value, bytes):
        raise LammpsTaskOracleError(f"{field} must be bytes")
    return value


def _text(payload: bytes, field: str) -> str:
    try:
        return payload.decode("ascii")
    except UnicodeDecodeError as exc:
        raise LammpsTaskOracleError(f"{field} must be ASCII") from exc


def _thermo_blocks(log_text: str) -> Iterator[tuple[list[_ThermoRow], str]]:
    lines = log_text.splitlines()
    for index, line in enumerate(lines):
        if tuple(line.split()) != _THERMO_HEADER:
            continue
        rows: list[_ThermoRow] = []
        summary = ""
        for candidate in lines[index + 1 :]:
            if candidate.strip().startswith("Loop time of "):
                summary = candidate
                break
            fields = candidate.split()
            if len(fields) != len(_THERMO_HEADER):
                break
            try:
                row = _ThermoRow(
                    step=int(fields[0]),
                    atoms=int(fields[1]),
                    temperature=float(fields[2]),
                    potential_energy=float(fields[3]),
                    kinetic_energy=float(fields[4]),
                    total_energy=float(fields[5]),
                    pressure=float(fields[6]),
                )
            except ValueError:
                break
            rows.append(row)
        yield rows, summary


def _thermo_rows(log_text: str) -> tuple[_ThermoRow, ...]:
    return tuple(row for block, _ in _thermo_blocks(log_text) for row in block)


def _state_values(row: _ThermoRow) -> tuple[float, ...]:
    return (row.temperature, row.potential_energy, row.kinetic_energy, row.total_energy, row.pressure)


def _completed_blocks(
    specification: LammpsTaskSpecification, text: str
) -> tuple[tuple[int, int], ...]:
    intervals = []
    for rows, summary in _thermo_blocks(text):
        match = _LOOP.fullmatch(summary)
        if not rows or match is None:
            return ()
        start, stop = rows[0].step, rows[-1].step
        if (tuple(map(int, match.groups())) != (specification.expected_mpi_ranks, stop - start, specification.expected_atoms)
                or any(a.step >= b.step for a, b in zip(rows, rows[1:]))
                or any(row.atoms != specification.expected_atoms or not all(map(math.isfinite, _state_values(row)))
                       for row in rows)):
            return ()
        intervals.append((start, stop))
    return tuple(intervals)


def lammps_checkpoint_progress(
    specification: LammpsTaskSpecification, log_payload: bytes
) -> tuple[tuple[int, int], ...]:
    """Read completed integration intervals for the step-3000 task."""
    if specification.schema_version != _CHECKPOINT_SCHEMA:
        raise LammpsTaskOracleError("checkpoint progress requires the checkpoint specification")
    return _completed_blocks(specification, _text(log_payload, "LAMMPS log"))


def _data_atom_count(payload: bytes) -> int | None:
    text = _text(payload, "final data")
    match = re.search(r"(?m)^\s*([0-9]+) atoms\s*$", text)
    return int(match.group(1)) if match is not None else None


def _checkpoint_final_data_valid(payload: bytes, specification: LammpsTaskSpecification) -> bool:
    lines = _text(payload, "final data").splitlines()
    if not lines or lines[0] != (
        f"LAMMPS data file via write_data, version {specification.lammps_version}, "
        f"timestep = {specification.expected_final_step}, units = lj"
    ):
        return False
    sections = {"Atoms # atomic": (5, 8), "Velocities": (4,)}
    expected_ids = set(range(1, specification.expected_atoms + 1))
    for heading, widths in sections.items():
        if lines.count(heading) != 1:
            return False
        rows = []
        for line in lines[lines.index(heading) + 1:]:
            fields = line.split()
            if not fields:
                continue
            if not fields[0].isdigit():
                break
            rows.append(fields)
        if len(rows) != specification.expected_atoms or {int(fields[0]) for fields in rows} != expected_ids:
            return False
        try:
            for fields in rows:
                if len(fields) not in widths:
                    return False
                if heading == "Atoms # atomic":
                    if int(fields[1]) != 1:
                        return False
                    if len(fields) == 8 and any(re.fullmatch(r"[+-]?\d+", value) is None for value in fields[5:8]):
                        return False
                    fields = fields[1:5]
                if not all(math.isfinite(float(value)) for value in fields[1:]):
                    return False
        except ValueError:
            return False
    return True


def _restart_replay_agrees(
    specification: LammpsTaskSpecification,
    payload: bytes,
) -> bool:
    text = _text(payload, "restart validation log")
    x, y, z = specification.expected_processor_grid
    version = re.escape(specification.lammps_version)
    return all(
        (
            re.search(rf"(?m)^LAMMPS \({version}\)\s*$", text) is not None,
            "Reading restart file" in text,
            re.search(
                rf"(?m)^\s*{x} by {y} by {z} MPI processor grid\s*$", text
            )
            is not None,
            re.search(
                rf"(?m)^\s*{specification.expected_atoms} atoms\s*$", text
            )
            is not None,
            re.search(
                rf"for 0 steps with {specification.expected_atoms} atoms",
                text,
            )
            is not None,
            not any(marker in text for marker in _FATAL_MARKERS),
        )
    )


def evaluate_lammps_task(
    *,
    specification: LammpsTaskSpecification,
    input_payload: bytes,
    log_payload: bytes,
    final_data_payload: bytes | None,
    restart_payload: bytes | None,
    restart_validation_log_payload: bytes | None,
    restart_validation_returncode: int,
    restart_validation_stderr_payload: bytes,
    execution_returncode: int,
    launcher_stderr_payload: bytes,
) -> LammpsTaskOracleResult:
    """Evaluate exact task outputs without executing or rewriting evidence."""

    if not isinstance(specification, LammpsTaskSpecification):
        raise LammpsTaskOracleError("specification is invalid")
    frozen_input = _payload(input_payload, "input")
    assert frozen_input is not None
    if hashlib.sha256(frozen_input).hexdigest() != specification.input_sha256:
        raise LammpsTaskOracleError("input digest disagrees with specification")
    log_bytes = _payload(log_payload, "LAMMPS log")
    stderr_bytes = _payload(launcher_stderr_payload, "launcher stderr")
    restart_stderr_bytes = _payload(
        restart_validation_stderr_payload,
        "restart validation stderr",
    )
    assert (
        log_bytes is not None
        and stderr_bytes is not None
        and restart_stderr_bytes is not None
    )
    for field, value in (
        ("execution_returncode", execution_returncode),
        ("restart_validation_returncode", restart_validation_returncode),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
            or value > 255
        ):
            raise LammpsTaskOracleError(f"{field} is invalid")

    log_text = _text(log_bytes, "LAMMPS log")
    stderr_text = _text(stderr_bytes, "launcher stderr")
    expected_banner = f"LAMMPS ({specification.lammps_version})"
    if execution_returncode != 0 and expected_banner not in log_text:
        return _result(
            specification,
            LammpsOracleDisposition.INFRASTRUCTURE_FAILURE,
            "launcher failed before the pinned LAMMPS task started",
        )
    if expected_banner not in log_text:
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "LAMMPS version disagrees with the task",
        )
    if any(marker in log_text or marker in stderr_text for marker in _FATAL_MARKERS):
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "LAMMPS reported a fatal scientific error",
        )
    if execution_returncode != 0:
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "LAMMPS exited unsuccessfully",
        )

    x, y, z = specification.expected_processor_grid
    if re.search(rf"(?m)^\s*{x} by {y} by {z} MPI processor grid\s*$", log_text) is None:
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "MPI processor grid disagrees with the task",
        )
    rows = _thermo_rows(log_text)
    if not rows:
        return _result(
            specification,
            LammpsOracleDisposition.INCOMPLETE,
            "thermodynamic output is missing",
        )
    initial = min(rows, key=lambda row: row.step)
    final = max(rows, key=lambda row: row.step)
    if final.step != specification.expected_final_step:
        return _result(
            specification,
            LammpsOracleDisposition.INCOMPLETE,
            "final timestep was not reached",
            completed_step=final.step,
            atom_count=final.atoms,
        )
    numeric_values = tuple(
        value
        for row in (initial, final)
        for value in (
            row.temperature,
            row.potential_energy,
            row.kinetic_energy,
            row.total_energy,
            row.pressure,
        )
    )
    if not all(math.isfinite(value) for value in numeric_values):
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "thermodynamic energy or state is non-finite",
            completed_step=final.step,
            atom_count=final.atoms,
        )
    if initial.atoms != specification.expected_atoms or final.atoms != specification.expected_atoms:
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "atom count disagrees with the task",
            completed_step=final.step,
            atom_count=final.atoms,
        )
    drift = abs(final.total_energy - initial.total_energy) / max(
        abs(initial.total_energy), 1.0e-12
    )
    if drift > specification.maximum_relative_energy_drift:
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "relative total-energy drift exceeds the task tolerance",
            completed_step=final.step,
            atom_count=final.atoms,
            initial_total_energy=initial.total_energy,
            final_total_energy=final.total_energy,
            relative_energy_drift=drift,
        )
    checkpoint_case = specification.schema_version == _CHECKPOINT_SCHEMA
    if checkpoint_case:
        intervals = lammps_checkpoint_progress(specification, log_bytes)
        if intervals not in (((2000, 3000),), ((0, 2000), (2000, 3000)), ((0, 3000),)):
            return _result(
                specification,
                LammpsOracleDisposition.INCOMPLETE,
                "completed integration does not cover an admitted route to step 3000",
                completed_step=final.step,
                atom_count=final.atoms,
            )
    elif re.search(
        rf"for {specification.expected_final_step} steps with {specification.expected_atoms} atoms",
        log_text,
    ) is None:
        return _result(
            specification,
            LammpsOracleDisposition.INCOMPLETE,
            "completion summary is missing",
            completed_step=final.step,
            atom_count=final.atoms,
        )

    final_data = _payload(final_data_payload, "final data", optional=True)
    restart = _payload(restart_payload, "restart", optional=True)
    restart_log = _payload(
        restart_validation_log_payload,
        "restart validation log",
        optional=True,
    )
    if final_data is None or restart is None or restart_log is None:
        return _result(
            specification,
            LammpsOracleDisposition.INCOMPLETE,
            "required final artifact is missing",
            completed_step=final.step,
            atom_count=final.atoms,
            initial_total_energy=initial.total_energy,
            final_total_energy=final.total_energy,
            relative_energy_drift=drift,
        )
    if (_data_atom_count(final_data) != specification.expected_atoms
            or (checkpoint_case and not _checkpoint_final_data_valid(final_data, specification))):
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "final data disagrees with the task",
            completed_step=final.step,
            atom_count=final.atoms,
            initial_total_energy=initial.total_energy,
            final_total_energy=final.total_energy,
            relative_energy_drift=drift,
        )
    restart_state_agrees = True
    if checkpoint_case:
        restart_text = _text(restart_log, "restart validation log")
        restart_rows = _thermo_rows(restart_text)
        restart_state_agrees = (
            _completed_blocks(specification, restart_text) == ((3000, 3000),)
            and len(restart_rows) == 1
            and all(math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-8)
                    for a, b in zip(_state_values(final), _state_values(restart_rows[0])))
        )
    if (
        len(restart) < 16
        or restart_validation_returncode != 0
        or not _restart_replay_agrees(specification, restart_log)
        or not restart_state_agrees
    ):
        return _result(
            specification,
            LammpsOracleDisposition.SCIENTIFIC_FAILURE,
            "restart replay disagrees with the task",
            completed_step=final.step,
            atom_count=final.atoms,
            initial_total_energy=initial.total_energy,
            final_total_energy=final.total_energy,
            relative_energy_drift=drift,
        )
    return _result(
        specification,
        LammpsOracleDisposition.PASSED,
        "scientific completion and restart replay agree",
        completed_step=final.step,
        atom_count=final.atoms,
        initial_total_energy=initial.total_energy,
        final_total_energy=final.total_energy,
        relative_energy_drift=drift,
        restart_readable=True,
    )


def verify_campaign_outputs(spec: LammpsTaskSpecification, log: bytes, data: bytes, restart: bytes,
                            *, execution_returncode: int) -> bool:
    """Check the three public products without invoking LAMMPS to reopen the restart."""
    import struct

    text = _text(log, 'LAMMPS log')
    grid = ' by '.join(map(str, spec.expected_processor_grid))
    intervals = _completed_blocks(spec, text)
    if (type(execution_returncode) is not int or execution_returncode != 0
            or f'LAMMPS ({spec.lammps_version})' not in text
            or not re.search(rf'(?m)^\s*{grid} MPI processor grid\s*$', text)
            or any(marker in text for marker in _FATAL_MARKERS)
            or not intervals or intervals[-1][1] != spec.expected_final_step
            or any(start >= end for start,end in intervals)
            or any(a[1] != b[0] for a,b in zip(intervals,intervals[1:]))):
        return False
    rows = _thermo_rows(text)
    drift = abs(rows[-1].total_energy - rows[0].total_energy) / max(abs(rows[0].total_energy), 1e-12)
    if drift > spec.maximum_relative_energy_drift or _data_atom_count(data) != spec.expected_atoms:
        return False
    # Fixed prefix of the pinned little-endian LAMMPS restart format: magic,
    # endian marker, revision, version string, integer sizes, units, timestep.
    magic = b'LammpS RestartT\0'
    version = spec.lammps_version.encode('ascii') + b'\0'
    header = (magic + struct.pack('<4i', 1, 3, 0, len(version)) + version
              + struct.pack('<10i', 1, 4, 48, 4, 2, 4, 3, 8, 4, 3) + b'lj\0'
              + struct.pack('<iq', 5, spec.expected_final_step))
    if not (restart.startswith(header) and restart.endswith(magic)
            and len(restart) > spec.expected_atoms * 24):
        return False
    return _checkpoint_final_data_valid(data, spec)
