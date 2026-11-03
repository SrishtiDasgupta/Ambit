from __future__ import annotations

import json
from pathlib import Path

from src.ambit.lammps_native_authority_source_cli import main
from tests.ambit.test_lammps_native_authority_source import _inputs


def test_cli_creates_and_replays_package(tmp_path: Path, capsys) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "authority-source"
    common = [
        "--normalizer",
        str(Path("src/ambit/controller_scheduler_operation_normalizer.py").resolve()),
    ]
    create = [
        "create",
        str(destination),
        "--native-import",
        str(inputs["native_import"]),
        "--controller-package",
        str(inputs["controller"]),
        "--scheduler-operation-root",
        str(inputs["scheduler_operation_root"]),
        "--oracle-result",
        str(inputs["oracle"]),
        "--execution-returncode",
        str(inputs["execution"]),
        "--restart-validation-returncode",
        str(inputs["restart"]),
    ]
    for operation in inputs["scheduler_operations"]:
        create.extend(("--scheduler-operation", str(operation)))
    assert main([*create, *common]) == 0
    created = json.loads(capsys.readouterr().out)
    assert main(["verify", str(destination), *common]) == 0
    assert json.loads(capsys.readouterr().out) == created
