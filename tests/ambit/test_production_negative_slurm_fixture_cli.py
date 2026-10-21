from __future__ import annotations

import json
from pathlib import Path

import pytest

import src.ambit.production_negative_slurm_fixture as fixture_module
import src.ambit.production_negative_slurm_fixture_cli as cli_module
import src.ambit.production_negative_slurm_verifier as verifier_module

from src.ambit.production_negative_slurm_fixture_cli import main
from src.ambit.schemas.production_negative_acceptance import NegativeAcceptanceCell
from tests.ambit.test_production_negative_slurm_fixture import _materialize


def test_cli_replays_fixture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    fixture, generator, verifier = _materialize(
        tmp_path,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        monkeypatch,
    )

    assert main(
        [
            "verify",
            str(fixture.directory),
            "--generator",
            str(generator),
            "--verifier",
            str(verifier),
        ]
    ) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["cell"] == "n03-verified-empty-final-job"
    assert report["source"] == "qualification-fixture"
    assert report["verification"] == "pass"


def test_cli_requires_root_for_creation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    monkeypatch.setattr(cli_module.os, "geteuid", lambda: 1001)
    generator = Path(fixture_module.__file__).resolve()
    verifier = Path(verifier_module.__file__).resolve()

    assert main(
        [
            "create",
            "n01-delayed-terminal-accounting",
            str(tmp_path / "coordination"),
            str(tmp_path / "compatibility.json"),
            str(tmp_path / "fixture"),
            "--workload-observation-relative-path",
            "terminal/workload-execution.json",
            "--handoff-relative-path",
            "terminal/slurm-terminal-handoff.json",
            "--scontrol",
            "/usr/bin/scontrol",
            "--scontrol-sha256",
            "0" * 64,
            "--sacct",
            "/usr/bin/sacct",
            "--sacct-sha256",
            "0" * 64,
            "--cluster-name",
            "white-lion",
            "--slurm-version",
            "slurm 25.05.3",
            "--collector-host",
            "white-lion-node3",
            "--command-uid",
            "1001",
            "--command-gid",
            "1002",
            "--generator",
            str(generator),
            "--verifier",
            str(verifier),
        ]
    ) == 65
    assert "must run as root" in capsys.readouterr().err
