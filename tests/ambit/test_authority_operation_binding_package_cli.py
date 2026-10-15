from __future__ import annotations

import json
from pathlib import Path

from src.ambit.authority_operation_binding_package_cli import main
from tests.ambit.test_authority_operation_binding_package import digest, sources


def test_create_and_verify_report_exact_binding_package(
    tmp_path: Path, capsys
) -> None:
    operations, projected, binder = sources(tmp_path)
    destination = tmp_path / "bindings"
    assert main(
        [
            "create",
            str(operations),
            str(projected),
            str(destination),
            "--operations-sha256",
            digest(operations),
            "--task-projection-sha256",
            digest(projected),
            "--binder",
            str(binder),
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["bindings"] == 2
    assert created["confirmed"] == 2
    assert created["unresolved"] == 0
    assert created["verification"] == "pass"

    assert main(
        ["verify", str(destination), "--binder", str(binder)]
    ) == 0
    assert json.loads(capsys.readouterr().out) == created


def test_cli_reports_verification_failure(tmp_path: Path, capsys) -> None:
    _operations, _projected, binder = sources(tmp_path)
    assert main(
        ["verify", str(tmp_path / "missing"), "--binder", str(binder)]
    ) == 65
    assert "ambit-bind-authority-operations-v01:" in capsys.readouterr().err
