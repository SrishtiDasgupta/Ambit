from __future__ import annotations

import json
from pathlib import Path

from src.ambit.task_authority_package_cli import main
from tests.ambit.test_task_authority_package import _inputs


def test_cli_creates_then_independently_verifies_package(
    tmp_path: Path, capsys: object
) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "task-authority-package"
    common = [
        "--evaluator",
        str(inputs["evaluator"]),
        "--reconstructor",
        str(inputs["reconstructor"]),
    ]
    assert main(
        [
            "create",
            str(inputs["contract"]),
            str(inputs["bindings"]),
            str(inputs["observations"]),
            str(inputs["state_package"]),
            str(destination),
            *common,
        ]
    ) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert output["verification"] == "pass"
    assert output["classifications"] == 1

    assert main(["verify", str(destination), *common]) == 0


def test_cli_reports_rejection_without_traceback(
    tmp_path: Path, capsys: object
) -> None:
    evaluator = tmp_path / "evaluator.py"
    evaluator.write_text("evaluator\n")
    reconstructor = tmp_path / "reconstructor.py"
    reconstructor.write_text("reconstructor\n")
    assert main(
        [
            "verify",
            str(tmp_path / "missing"),
            "--evaluator",
            str(evaluator),
            "--reconstructor",
            str(reconstructor),
        ]
    ) == 65
    assert "ambit-package-task-authority-v01:" in capsys.readouterr().err  # type: ignore[attr-defined]
