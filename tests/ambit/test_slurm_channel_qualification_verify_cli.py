from __future__ import annotations

import json
from pathlib import Path

from src.ambit import slurm_channel_qualification_verify_cli as cli
from src.ambit.slurm_channel_qualification_linux import SlurmQualificationResult


def test_verify_cli_reports_replayed_package(
    tmp_path: Path, monkeypatch: object, capsys: object
) -> None:
    package = tmp_path / "qualification"
    package.mkdir()

    def verify(path: Path) -> SlurmQualificationResult:
        assert path == package
        return SlurmQualificationResult(
            destination=package,
            job_id=14202,
            step_component="0",
            terminal_state="COMPLETED",
            exit_code="0:0",
            manifest_sha256="b" * 64,
        )

    monkeypatch.setattr(  # type: ignore[attr-defined]
        cli, "verify_slurm_channel_qualification_package", verify
    )
    assert cli.main([str(package)]) == 0
    summary = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert summary == {
        "exit_code": "0:0",
        "job_id": 14202,
        "manifest_sha256": "b" * 64,
        "output": str(package),
        "step_component": "0",
        "terminal_state": "COMPLETED",
        "verification": "pass",
    }


def test_verify_cli_fails_closed(tmp_path: Path, capsys: object) -> None:
    assert cli.main([str(tmp_path / "missing")]) == 65
    error = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "ambit-verify-slurm-channel-qualification-v01" in error
