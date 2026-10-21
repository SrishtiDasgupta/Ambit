from __future__ import annotations

import hashlib
from pathlib import Path

from src.ambit.production_negative_cancellation_qualification_linux_cli import (
    parser,
)

from .test_production_seven_channel_qualification_linux_cli import (
    _argv as seven_channel_argv,
    _file,
)


def test_parser_extends_the_frozen_seven_channel_invocation_for_n05(
    tmp_path: Path,
) -> None:
    artifacts = tmp_path / "artifacts"
    scancel = _file(artifacts / "scancel", b"scancel\n", 0o555)
    sacct = _file(artifacts / "sacct", b"sacct\n", 0o555)
    verifier = _file(artifacts / "cancellation-verifier.py", b"verifier\n")
    trusted = tmp_path / "run"
    arguments = parser().parse_args(
        [
            *seven_channel_argv(tmp_path),
            "--scancel",
            str(scancel),
            "--scancel-sha256",
            hashlib.sha256(scancel.read_bytes()).hexdigest(),
            "--sacct",
            str(sacct),
            "--sacct-sha256",
            hashlib.sha256(sacct.read_bytes()).hexdigest(),
            "--slurm-version",
            "slurm 25.05.3",
            "--cancellation-source",
            str(trusted / "negative-cancellation-source"),
            "--package-destination",
            str(tmp_path / "n05-package"),
            "--cancellation-verifier",
            str(verifier),
            "--cancellation-verifier-sha256",
            hashlib.sha256(verifier.read_bytes()).hexdigest(),
            "--accounting-attempts",
            "12",
            "--accounting-retry-seconds",
            "0.5",
        ]
    )

    assert arguments.coordination_root == trusted
    assert arguments.cancellation_source == (
        trusted / "negative-cancellation-source"
    )
    assert arguments.scancel == scancel
    assert arguments.sacct == sacct
    assert arguments.slurm_version == "slurm 25.05.3"
    assert arguments.accounting_attempts == 12
    assert arguments.accounting_retry_seconds == 0.5
