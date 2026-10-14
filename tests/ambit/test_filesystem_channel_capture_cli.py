from pathlib import Path

from src.ambit.filesystem_channel_capture_cli import main
from tests.ambit.test_filesystem_channel_capture_run import _source


def test_cli_finalizes_verified_filesystem_capture(
    tmp_path: Path, capsys,
) -> None:
    source = _source(tmp_path)
    destination = tmp_path / "package"

    assert main((str(source), str(destination))) == 0
    assert "disposition=collected" in capsys.readouterr().out


def test_cli_rejects_reused_destination(tmp_path: Path, capsys) -> None:
    source = _source(tmp_path)
    destination = tmp_path / "package"
    destination.mkdir()

    assert main((str(source), str(destination))) == 65
    assert "ambit-finalize-filesystem-channel-v01" in capsys.readouterr().err
