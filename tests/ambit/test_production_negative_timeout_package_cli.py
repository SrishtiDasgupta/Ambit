from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.production_negative_timeout_package as package_module
from src.ambit.production_negative_timeout_package_cli import main

from .test_production_negative_timeout_package import (
    _arrange,
    _patch_channel_replay,
)


def test_cli_creates_and_replays_n06_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root, workload = _arrange(tmp_path)
    _patch_channel_replay(monkeypatch)
    destination = tmp_path / "n06-package"
    verifier = Path(package_module.__file__).resolve()
    common = ["--verifier", str(verifier)]

    assert main(
        [
            "create",
            str(root),
            str(workload),
            str(destination),
            "--workload-sha256",
            hashlib.sha256(workload.read_bytes()).hexdigest(),
            "--workload-timeout-seconds",
            "7",
            *common,
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert main(["verify", str(destination), *common]) == 0
    replayed = json.loads(capsys.readouterr().out)

    assert created == replayed
    assert created["verification"] == "pass"
    assert created["observed_outcome"] == "timeout-with-recoverable-finalization"
