from __future__ import annotations

import json
from pathlib import Path

import src.ambit.production_negative_package_fault as fault_module
import src.ambit.production_negative_slurm_package as package_module
import src.ambit.production_negative_slurm_verifier as cell_verifier_module

from src.ambit.production_negative_package_fault_cli import main
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
)
from tests.ambit.test_production_negative_package_fault import _baseline


def test_cli_creates_and_replays_manifest_consistent_substitution(
    tmp_path: Path,
    capsys,
) -> None:
    baseline = _baseline(tmp_path)
    destination = tmp_path / "n10"
    common = [
        "--target-package-verifier",
        str(Path(package_module.__file__).resolve()),
        "--target-cell-verifier",
        str(Path(cell_verifier_module.__file__).resolve()),
        "--verifier",
        str(Path(fault_module.__file__).resolve()),
    ]

    assert main(
        [
            "create",
            NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION.value,
            str(baseline),
            str(destination),
            *common,
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["cell"] == "n10-manifest-consistent-substitution"
    assert created["observed_outcome"] == (
        "semantic-replay-rejected-substitution"
    )
    assert created["source"] == "disposable-copy"
    assert created["verification"] == "pass"

    assert main(["verify", str(destination), *common]) == 0
    replayed = json.loads(capsys.readouterr().out)
    assert replayed == created
