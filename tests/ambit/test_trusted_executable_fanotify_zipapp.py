from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from src.ambit.trusted_executable_fanotify_zipapp import (
    build_trusted_executable_fanotify_zipapp_v01,
)


def test_builds_reproducible_executable_producer(tmp_path: Path) -> None:
    repository = Path(__file__).resolve().parents[2]
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"

    first_digest = build_trusted_executable_fanotify_zipapp_v01(
        repository, first
    )
    second_digest = build_trusted_executable_fanotify_zipapp_v01(
        repository, second
    )

    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest
    assert os.stat(first).st_mode & 0o777 == 0o555
    completed = subprocess.run(
        [sys.executable, first, "--help"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert "{collect,verify}" in completed.stdout
    collect_help = subprocess.run([sys.executable, first, 'collect', '--help'],
                                  check=False, capture_output=True, text=True)
    assert collect_help.returncode == 0
    assert '--mark-scope {mount,filesystem}' in collect_help.stdout
