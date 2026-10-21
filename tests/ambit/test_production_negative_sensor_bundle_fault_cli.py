from __future__ import annotations

import json
from pathlib import Path

import pytest

import src.ambit.production_negative_sensor_bundle_fault as fault_module
import src.ambit.production_sensor_bundle_package as bundle_module
from src.ambit.production_negative_sensor_bundle_fault_cli import main
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
)

from .test_production_negative_sensor_bundle_fault import (
    _baseline,
    _fake_channel_verifier,
)


def test_cli_creates_and_replays_production_manifest_substitution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    baseline = _baseline(tmp_path, monkeypatch)
    destination = tmp_path / "n10"
    common = [
        "--target-verifier",
        str(Path(bundle_module.__file__).resolve()),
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
    assert created["target"] == "production-seven-channel-sensor-bundle"
    assert created["verification"] == "pass"

    monkeypatch.setattr(
        bundle_module,
        "_verify_channel_source",
        _fake_channel_verifier,
    )
    assert main(["verify", str(destination), *common]) == 0
    assert json.loads(capsys.readouterr().out) == created
