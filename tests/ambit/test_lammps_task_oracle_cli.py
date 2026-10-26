from __future__ import annotations

import hashlib
from pathlib import Path

from src.ambit.lammps_task_oracle import (
    LammpsOracleDisposition,
    LammpsTaskSpecification,
)
from src.ambit.lammps_task_oracle_cli import main
from src.ambit.storage.json_lammps_task_oracle import (
    decode_lammps_task_oracle_result,
    encode_lammps_task_specification,
)
from tests.ambit.test_lammps_task_oracle import (
    FINAL_DATA,
    INPUT,
    RESTART,
    log,
    restart_log,
)


def write_inputs(root: Path) -> tuple[Path, ...]:
    specification = LammpsTaskSpecification(
        task_id="task:lammps-lj-recovery:v1",
        lammps_version="30 Sep 2026",
        input_sha256=hashlib.sha256(INPUT).hexdigest(),
        expected_atoms=256,
        expected_final_step=2000,
        expected_mpi_ranks=2,
        expected_processor_grid=(2, 1, 1),
        maximum_relative_energy_drift=0.01,
    )
    payloads = (
        encode_lammps_task_specification(specification),
        INPUT,
        log(),
        FINAL_DATA,
        RESTART,
        restart_log(),
        b"",
        b"",
    )
    names = (
        "specification.json",
        "input.lammps",
        "log.lammps",
        "final.data",
        "final.restart",
        "restart-validation.log",
        "launcher.stderr",
        "restart-validation.stderr",
    )
    paths = tuple(root / name for name in names)
    assert len(paths) == len(payloads)
    for path, payload in zip(paths, payloads):
        path.write_bytes(payload)
    return paths


def arguments(paths: tuple[Path, ...], output: Path) -> list[str]:
    (
        specification,
        task_input,
        log_path,
        data,
        restart,
        restart_log_path,
        stderr,
        restart_stderr,
    ) = paths
    return [
        str(specification),
        str(task_input),
        str(log_path),
        str(data),
        str(restart),
        str(restart_log_path),
        str(stderr),
        str(restart_stderr),
        str(output),
        "--execution-returncode",
        "0",
        "--restart-validation-returncode",
        "0",
    ]


def test_cli_evaluates_and_writes_canonical_result(tmp_path: Path, capsys) -> None:
    paths = write_inputs(tmp_path)
    output = tmp_path / "oracle-result.json"

    assert main(arguments(paths, output)) == 0
    result = decode_lammps_task_oracle_result(output.read_bytes())
    assert result.disposition is LammpsOracleDisposition.PASSED
    assert '"disposition":"passed"' in capsys.readouterr().out


def test_cli_rejects_changed_input_without_publishing(tmp_path: Path, capsys) -> None:
    paths = write_inputs(tmp_path)
    paths[1].write_bytes(INPUT + b"# changed\n")
    output = tmp_path / "oracle-result.json"

    assert main(arguments(paths, output)) == 65
    assert not output.exists()
    assert "input digest disagrees" in capsys.readouterr().err


def test_cli_refuses_existing_result(tmp_path: Path, capsys) -> None:
    paths = write_inputs(tmp_path)
    output = tmp_path / "oracle-result.json"
    output.write_text("existing\n")

    assert main(arguments(paths, output)) == 65
    assert output.read_text() == "existing\n"
    assert "already exists" in capsys.readouterr().err
