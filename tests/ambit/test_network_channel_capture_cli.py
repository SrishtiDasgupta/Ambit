from __future__ import annotations

from pathlib import Path

from src.ambit.network_channel_capture_cli import main
from tests.ambit.test_network_channel_capture_run import source_package


def test_cli_materializes_production_channel(
    tmp_path: Path, capsys: object
) -> None:
    source = source_package(tmp_path)
    output = tmp_path / "output"

    assert main((str(source), str(output))) == 0

    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert f"output={output}" in captured.out
    assert "run_id=production-network-001" in captured.out
    assert "events=3" in captured.out
    assert "lost_records=0" in captured.out
    assert "disposition=collected" in captured.out
    assert len((output / "manifest.json").read_bytes()) > 0


def test_cli_fails_closed_for_relative_paths(
    tmp_path: Path, capsys: object
) -> None:
    assert main(("relative-source", str(tmp_path / "output"))) == 65

    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert "all paths must be absolute" in captured.err
