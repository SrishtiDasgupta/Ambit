from __future__ import annotations

from src.ambit.lammps_native_evidence_import_cli import main


def test_cli_rejects_missing_import(capsys) -> None:
    assert main(["verify", "/does/not/exist"]) == 65
    assert "native import is unavailable" in capsys.readouterr().err
