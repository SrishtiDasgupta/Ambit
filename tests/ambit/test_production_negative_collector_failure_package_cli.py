from __future__ import annotations

from pathlib import Path

import src.ambit.production_negative_collector_failure_package as package_module
from src.ambit.production_negative_collector_failure_package_cli import main

from .test_production_negative_collector_failure_package import _arrange, _patch_replay


def test_cli_creates_and_replays_n07_package(tmp_path: Path, monkeypatch, capsys) -> None:
    root = _arrange(tmp_path)
    _patch_replay(monkeypatch)
    destination = tmp_path / "n07-package"
    verifier = Path(package_module.__file__).resolve()
    assert main(["create", str(root), str(destination), "--verifier", str(verifier)]) == 0
    capsys.readouterr()
    assert main(["verify", str(destination), "--verifier", str(verifier)]) == 0
    assert '"verification":"pass"' in capsys.readouterr().out
