from __future__ import annotations

from pathlib import Path

import src.ambit.authority_observation_federation_package as federation_module
import src.ambit.authority_observation_projection as projection_module
from src.ambit.authority_observation_federation_package_cli import main
from tests.ambit.test_authority_observation_federation_package import _projection


def test_cli_creates_and_verifies_federation(tmp_path: Path, capsys) -> None:
    projections = tuple(
        _projection(tmp_path, channel, ordinal)
        for ordinal, channel in enumerate(
            ("canonical", "filesystem", "network"), 1
        )
    )
    destination = tmp_path / "federation"
    common = [
        "--projector",
        str(Path(projection_module.__file__).resolve()),
        "--assembler",
        str(Path(federation_module.__file__).resolve()),
    ]
    create = ["create", str(destination)]
    for projection in projections:
        create.extend(("--projection", str(projection)))
    assert main([*create, *common]) == 0
    assert '"projection_count":3' in capsys.readouterr().out
    assert main(["verify", str(destination), *common]) == 0
    assert '"verification":"pass"' in capsys.readouterr().out

