from __future__ import annotations

import hashlib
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
        "--projector",
        str(inputs["projector"]),
        "--assembler",
        str(inputs["assembler"]),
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
            str(inputs["assembly"]),
            str(inputs["state_package"]),
            str(destination),
            "--observations-sha256",
            hashlib.sha256(inputs["observations"].read_bytes()).hexdigest(),
            "--observation-assembly-manifest-sha256",
            hashlib.sha256(
                (inputs["assembly"] / "SHA256SUMS").read_bytes()
            ).hexdigest(),
            *common,
        ]
    ) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert output["verification"] == "pass"
    assert output["classifications"] == 3

    assert main(["verify", str(destination), *common]) == 0


def test_cli_reports_rejection_without_traceback(
    tmp_path: Path, capsys: object
) -> None:
    evaluator = tmp_path / "evaluator.py"
    evaluator.write_text("evaluator\n")
    reconstructor = tmp_path / "reconstructor.py"
    reconstructor.write_text("reconstructor\n")
    projector = tmp_path / "projector.py"
    projector.write_text("projector\n")
    assembler = tmp_path / "assembler.py"
    assembler.write_text("assembler\n")
    assert main(
        [
            "verify",
            str(tmp_path / "missing"),
            "--projector",
            str(projector),
            "--assembler",
            str(assembler),
            "--evaluator",
            str(evaluator),
            "--reconstructor",
            str(reconstructor),
        ]
    ) == 65
    assert "ambit-package-task-authority-v01:" in capsys.readouterr().err  # type: ignore[attr-defined]
