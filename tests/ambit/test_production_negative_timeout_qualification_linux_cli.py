from __future__ import annotations

import hashlib
from pathlib import Path

from src.ambit.production_negative_timeout_qualification_linux_cli import parser

from .test_production_seven_channel_qualification_linux_cli import (
    _argv as seven_channel_argv,
    _file,
)


def test_parser_extends_the_frozen_seven_channel_invocation_for_n06(
    tmp_path: Path,
) -> None:
    verifier = _file(tmp_path / "timeout-verifier.py", b"verifier\n")
    arguments = parser().parse_args(
        [
            *seven_channel_argv(tmp_path),
            "--package-destination",
            str(tmp_path / "n06-package"),
            "--timeout-verifier",
            str(verifier),
            "--timeout-verifier-sha256",
            hashlib.sha256(verifier.read_bytes()).hexdigest(),
            "--workload-timeout-seconds",
            "7",
        ]
    )

    assert arguments.package_destination == tmp_path / "n06-package"
    assert arguments.timeout_verifier == verifier
    assert arguments.workload_timeout_seconds == 7
