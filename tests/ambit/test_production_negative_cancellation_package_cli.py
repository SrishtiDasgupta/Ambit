from __future__ import annotations

import json
from pathlib import Path

import src.ambit.production_negative_cancellation_verifier as verifier_module
from src.ambit.production_negative_cancellation_package_cli import main

from .test_production_negative_cancellation_package import _native_source


def test_cli_creates_and_replays_n05_package(tmp_path: Path, capsys) -> None:
    source = _native_source(tmp_path)
    destination = tmp_path / "n05-package"
    verifier = Path(verifier_module.__file__).resolve()

    assert main(
        [
            "create",
            str(source.directory),
            str(destination),
            "--verifier",
            str(verifier),
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["cell"] == "n05-pre-release-cancellation"
    assert created["source"] == "native-platform"
    assert created["observed_outcome"] == "cancelled-before-release"
    assert created["accounting_attempts"] == 1
    assert created["verification"] == "pass"

    assert main(
        [
            "verify",
            str(destination),
            "--verifier",
            str(verifier),
        ]
    ) == 0
    assert json.loads(capsys.readouterr().out) == created
