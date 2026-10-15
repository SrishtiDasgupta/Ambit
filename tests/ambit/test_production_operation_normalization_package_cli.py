from __future__ import annotations

import json
from pathlib import Path

from src.ambit.production_operation_normalization_package_cli import main
from tests.ambit.test_json_pilot_task_process_projection import value as projection
from tests.ambit.test_production_operation_normalization_package import digest, sources


def test_create_and_verify_commands_report_exact_package(tmp_path: Path, capsys) -> None:
    process, projected, apptainer, normalizer = sources(tmp_path)
    destination = tmp_path / "operations"
    assert main(
        [
            "create",
            "--run-id",
            projection().run_id,
            "--process-stream",
            str(process),
            "--process-stream-sha256",
            digest(process),
            "--process-projection",
            str(projected),
            "--process-projection-sha256",
            digest(projected),
            "--apptainer-observation",
            str(apptainer),
            "--apptainer-observation-sha256",
            digest(apptainer),
            "--normalizer",
            str(normalizer),
            str(destination),
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["operation_count"] == 2
    assert created["verification"] == "pass"

    assert main(
        ["verify", "--normalizer", str(normalizer), str(destination)]
    ) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified == created


def test_cli_reports_validation_failure(tmp_path: Path, capsys) -> None:
    _process, _projected, _apptainer, normalizer = sources(tmp_path)
    assert main(
        ["verify", "--normalizer", str(normalizer), str(tmp_path / "missing")]
    ) == 65
    assert "ambit-normalize-production-operations-v01:" in capsys.readouterr().err
