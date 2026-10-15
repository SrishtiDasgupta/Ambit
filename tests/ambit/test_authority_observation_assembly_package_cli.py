from __future__ import annotations

import json
from pathlib import Path

import src.ambit.authority_observation_assembly_package as assembly_module
from src.ambit.authority_observation_assembly_package_cli import main
from tests.ambit.test_authority_observation_assembly_package import (
    _projection_roots,
)


def test_cli_creates_and_replays_assembly(
    tmp_path: Path, capsys: object
) -> None:
    projections, projector = _projection_roots(tmp_path)
    destination = tmp_path / "assembled"
    common = [
        "--projector",
        str(projector),
        "--assembler",
        str(Path(assembly_module.__file__).resolve()),
    ]
    assert (
        main(
            [
                "create",
                str(projections["canonical"]),
                str(projections["filesystem"]),
                str(projections["network"]),
                str(destination),
                *common,
            ]
        )
        == 0
    )
    created = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert created["verification"] == "pass"
    assert created["observations"] == 3
    assert main(["verify", str(destination), *common]) == 0
    replayed = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert replayed == created


def test_cli_fails_closed_for_reused_destination(
    tmp_path: Path, capsys: object
) -> None:
    projections, projector = _projection_roots(tmp_path)
    destination = tmp_path / "assembled"
    destination.mkdir()
    assert (
        main(
            [
                "create",
                str(projections["canonical"]),
                str(projections["filesystem"]),
                str(projections["network"]),
                str(destination),
                "--projector",
                str(projector),
                "--assembler",
                str(Path(assembly_module.__file__).resolve()),
            ]
        )
        == 65
    )
    assert "ambit-assemble-authority-observations-v01" in (
        capsys.readouterr().err  # type: ignore[attr-defined]
    )
