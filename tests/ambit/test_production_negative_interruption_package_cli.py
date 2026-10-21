from __future__ import annotations

import json
from pathlib import Path

import pytest

import src.ambit.production_negative_interruption_package as interruption_module
import src.ambit.production_sensor_bundle_package as bundle_module
from src.ambit.production_negative_interruption_package_cli import main

from .test_production_negative_interruption_package import _interrupted_sources


def test_cli_creates_and_replays_all_four_n08_milestones(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    rows = _interrupted_sources(tmp_path, monkeypatch)
    destination = tmp_path / "n08-package"
    common = [
        "--target-verifier",
        str(Path(bundle_module.__file__).resolve()),
        "--verifier",
        str(Path(interruption_module.__file__).resolve()),
    ]
    sources: list[str] = []
    for milestone, partial, intended, redispatch in rows:
        sources.extend(
            [
                f"--{milestone}-partial",
                str(partial),
                f"--{milestone}-intended",
                str(intended),
                f"--{milestone}-redispatch",
                str(redispatch),
            ]
        )

    assert main(["create", str(destination), *sources, *common]) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["cell"] == "n08-interrupted-publication"
    assert created["source"] == "native-platform"
    assert created["observed_outcome"] == "partial-classified-no-resume"
    assert created["milestones"] == list(
        bundle_module.PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
    )
    assert created["verification"] == "pass"

    assert main(["verify", str(destination), *common]) == 0
    assert json.loads(capsys.readouterr().out) == created
