from __future__ import annotations

import hashlib
from pathlib import Path

from src.ambit.production_negative_collector_failure_qualification_linux_cli import parser

from .test_production_seven_channel_qualification_linux_cli import _argv as seven_channel_argv, _file


def test_parser_extends_frozen_seven_channel_invocation_for_n07(tmp_path: Path) -> None:
    verifier = _file(tmp_path / "collector-failure-verifier.py", b"verifier\n")
    arguments = parser().parse_args([
        *seven_channel_argv(tmp_path),
        "--package-destination", str(tmp_path / "n07-package"),
        "--collector-failure-verifier", str(verifier),
        "--collector-failure-verifier-sha256", hashlib.sha256(verifier.read_bytes()).hexdigest(),
    ])
    assert arguments.package_destination == tmp_path / "n07-package"
    assert arguments.collector_failure_verifier == verifier
