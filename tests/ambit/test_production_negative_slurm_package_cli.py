from __future__ import annotations

import json
from pathlib import Path

import src.ambit.production_negative_slurm_verifier as verifier_module

from src.ambit.production_negative_slurm_package_cli import main
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
)
from tests.ambit.test_production_negative_slurm_package import _source


def test_cli_creates_and_replays_delayed_accounting_package(
    tmp_path: Path,
    capsys,
) -> None:
    cell = NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING
    source = _source(tmp_path / "source-run", cell)
    destination = tmp_path / "cell-package"
    verifier = Path(verifier_module.__file__).resolve()

    assert main(
        [
            "create",
            cell.value,
            str(source),
            str(destination),
            "--source",
            "qualification-fixture",
            "--verifier",
            str(verifier),
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["cell"] == cell.value
    assert created["disposition"] == "passed"
    assert created["verification"] == "pass"

    assert main(
        [
            "verify",
            str(destination),
            "--verifier",
            str(verifier),
        ]
    ) == 0
    replayed = json.loads(capsys.readouterr().out)
    assert replayed == created


def test_cli_independently_replays_declared_source_before_packaging(
    tmp_path: Path,
    capsys,
) -> None:
    cell = NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING
    source = _source(tmp_path / "source-run", cell)
    verifier = Path(verifier_module.__file__).resolve()

    assert main(
        [
            "verify-source",
            cell.value,
            str(source),
            "--source",
            "qualification-fixture",
            "--verifier",
            str(verifier),
        ]
    ) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["source_root"] == str(source)
    assert report["cell"] == cell.value
    assert report["source"] == "qualification-fixture"
    assert report["observed_outcome"] == "published-after-terminal-retry"
    assert report["verification"] == "pass"


def test_cli_creates_and_replays_source_substitution_partial(
    tmp_path: Path,
    capsys,
) -> None:
    cell = NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION
    source = _source(tmp_path / "source-run", cell)
    destination = tmp_path / "cell-package"
    verifier = Path(verifier_module.__file__).resolve()

    assert main(
        [
            "create",
            cell.value,
            str(source),
            str(destination),
            "--source",
            "qualification-fixture",
            "--verifier",
            str(verifier),
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["cell"] == cell.value
    assert created["observed_outcome"] == "creation-rejected-source-changed"
    assert created["disposition"] == "passed"

    assert main(
        [
            "verify",
            str(destination),
            "--verifier",
            str(verifier),
        ]
    ) == 0
    replayed = json.loads(capsys.readouterr().out)
    assert replayed == created
