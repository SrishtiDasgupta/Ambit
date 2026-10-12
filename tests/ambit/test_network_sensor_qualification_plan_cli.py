from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.ambit.network_sensor_qualification_plan_cli import main
from src.ambit.schemas.network_sensor_qualification import (
    build_network_qualification_matrix,
)
from src.ambit.storage.json_network_sensor_qualification import (
    read_network_qualification_cell,
)


def test_cli_materializes_the_complete_private_frozen_matrix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destination = tmp_path / "network-matrix"

    assert main([str(destination)]) == 0

    expected = build_network_qualification_matrix()
    assert capsys.readouterr().out == f"matrix={destination} cells=92\n"
    assert destination.stat().st_mode & 0o777 == 0o700
    files = tuple(sorted(destination.iterdir()))
    assert len(files) == 92
    assert tuple(read_network_qualification_cell(path) for path in files) == tuple(
        sorted(expected, key=lambda item: item.cell_id)
    )
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in files)


def test_cli_refuses_relative_existing_and_symlinked_destinations(
    tmp_path: Path,
) -> None:
    with pytest.raises(SystemExit):
        main(["relative"])

    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(SystemExit):
        main([str(existing)])

    link = tmp_path / "link"
    os.symlink(existing, link)
    with pytest.raises(SystemExit):
        main([str(link)])
