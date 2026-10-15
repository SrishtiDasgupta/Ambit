from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.ambit.workflow_state_package_cli import main
from tests.ambit.test_workflow_state_package import _source
from tests.ambit.test_workflow_state_reconstruction import CLOCK, RUN_ID


def test_cli_materializes_then_independently_verifies_package(
    tmp_path: Path, capsys: object
) -> None:
    source, implementation = _source(tmp_path)
    destination = tmp_path / "workflow-state"
    assert main(
        [
            "create",
            str(source),
            str(destination),
            "--source-sha256",
            hashlib.sha256(source.read_bytes()).hexdigest(),
            "--run-id",
            RUN_ID,
            "--clock-domain-id",
            CLOCK,
            "--reconstructor",
            str(implementation),
        ]
    ) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert output["verification"] == "pass"
    assert output["run_id"] == RUN_ID
    assert output["intervals"] == 4

    assert main(
        [
            "verify",
            str(destination),
            "--reconstructor",
            str(implementation),
        ]
    ) == 0


def test_cli_reports_rejection_without_traceback(
    tmp_path: Path, capsys: object
) -> None:
    implementation = tmp_path / "reconstructor.py"
    implementation.write_text("implementation\n")
    assert main(
        [
            "verify",
            str(tmp_path / "missing"),
            "--reconstructor",
            str(implementation),
        ]
    ) == 65
    assert "ambit-package-workflow-state-v01:" in capsys.readouterr().err  # type: ignore[attr-defined]
