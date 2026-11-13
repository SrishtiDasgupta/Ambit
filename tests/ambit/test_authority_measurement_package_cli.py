from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.ambit.authority_measurement_package_cli import main
from tests.ambit.test_authority_measurement_package import _inputs


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _common(inputs: dict[str, Path]) -> list[str]:
    return [
        "--projector",
        str(inputs["projector"]),
        "--assembler",
        str(inputs["assembler"]),
        "--evaluator",
        str(inputs["evaluator"]),
        "--reconstructor",
        str(inputs["reconstructor"]),
        "--measurer",
        str(inputs["measurer"]),
    ]


def test_cli_creates_and_independently_replays_measurement_package(
    tmp_path: Path, capsys: object
) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "authority-measurement-package"
    assert main(
        [
            "create",
            str(inputs["authority_package"]),
            str(inputs["reachability"]),
            str(inputs["utility"]),
            str(destination),
            "--task-authority-manifest-sha256",
            _digest(inputs["authority_package"] / "SHA256SUMS"),
            "--reachability-sha256",
            _digest(inputs["reachability"]),
            "--utility-sha256",
            _digest(inputs["utility"]),
            *_common(inputs),
        ]
    ) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert output["verification"] == "pass"
    assert output["qualified"] is False
    assert output['measurement_schema_version'] == 'ambit.task-authority-measurement/v0.2'
    assert 'contract_violation_observations' in output
    assert 'unknown_outcome_observations' in output
    assert output["reachability_coverage"] == "partial"
    assert main(["verify", str(destination), *_common(inputs)]) == 0


def test_cli_reports_fail_closed_rejection_without_traceback(
    tmp_path: Path, capsys: object
) -> None:
    implementation = tmp_path / "implementation.py"
    implementation.write_text("invalid\n")
    common = [
        "--projector",
        str(implementation),
        "--assembler",
        str(implementation),
        "--evaluator",
        str(implementation),
        "--reconstructor",
        str(implementation),
        "--measurer",
        str(implementation),
    ]
    assert main(["verify", str(tmp_path / "missing"), *common]) == 65
    assert "ambit-package-authority-measurement-v01:" in (  # type: ignore[attr-defined]
        capsys.readouterr().err
    )
