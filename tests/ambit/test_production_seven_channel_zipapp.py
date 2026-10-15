from __future__ import annotations

import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from src.ambit.production_seven_channel_zipapp import (
    ProductionSevenChannelZipappBuildError,
    build_production_seven_channel_zipapp_v01,
)


ROOT = Path(__file__).resolve().parents[2]


def test_seven_channel_zipapp_is_reproducible_and_complete(tmp_path: Path) -> None:
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"

    first_digest = build_production_seven_channel_zipapp_v01(ROOT, first)
    second_digest = build_production_seven_channel_zipapp_v01(ROOT, second)

    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest == hashlib.sha256(first.read_bytes()).hexdigest()
    assert first.stat().st_mode & 0o777 == 0o555
    expected = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src" / "ambit").rglob("*.py")
    }
    with zipfile.ZipFile(first) as archive:
        names = set(archive.namelist())
    assert expected <= names
    assert {"__main__.py", "src/__init__.py"} <= names
    completed = subprocess.run(
        (sys.executable, str(first), "--help"),
        check=False,
        capture_output=True,
    )
    assert completed.returncode == 0, completed.stderr.decode()


def test_seven_channel_zipapp_refuses_to_replace_output(tmp_path: Path) -> None:
    output = tmp_path / "coordinator.pyz"
    output.write_bytes(b"existing\n")

    with pytest.raises(ProductionSevenChannelZipappBuildError, match="already exists"):
        build_production_seven_channel_zipapp_v01(ROOT, output)
