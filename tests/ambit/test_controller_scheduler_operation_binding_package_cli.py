from __future__ import annotations

import json
from pathlib import Path

from src.ambit import controller_scheduler_operation_binding_package_cli as cli
from tests.ambit.test_controller_scheduler_operation_binding_package import (
    BINDER,
    source_files,
)


def test_cli_creates_and_independently_verifies_package(
    tmp_path: Path, capsys
) -> None:
    paths, digests = source_files(tmp_path)
    destination = tmp_path / "binding"
    assert cli.main(
        [
            "create",
            str(paths["observation"]),
            str(paths["operation"]),
            str(paths["gateway_manifest"]),
            str(paths["projection"]),
            str(paths["reconciliation"]),
            str(paths["reconciliation_report"]),
            str(destination),
            "--observation-sha256",
            digests[0],
            "--operation-sha256",
            digests[1],
            "--gateway-manifest-sha256",
            digests[2],
            "--controller-projection-sha256",
            digests[3],
            "--slurm-reconciliation-sha256",
            digests[4],
            "--slurm-reconciliation-report-sha256",
            digests[5],
            "--binder",
            str(BINDER),
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["verification"] == "pass"
    assert created["status"] == "confirmed"

    assert cli.main(
        ["verify", str(destination), "--binder", str(BINDER)]
    ) == 0
    assert json.loads(capsys.readouterr().out) == created
