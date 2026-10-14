from __future__ import annotations

import json
from pathlib import Path

from src.ambit import slurm_channel_qualification_linux_cli as cli
from src.ambit.slurm_channel_qualification_linux import SlurmQualificationResult


def test_cli_maps_exact_white_lion_inputs_and_prints_summary(
    tmp_path: Path, monkeypatch: object, capsys: object
) -> None:
    observed: dict[str, object] = {}
    destination = tmp_path / "qualification"

    def execute(**kwargs: object) -> SlurmQualificationResult:
        observed.update(kwargs)
        destination.mkdir()
        return SlurmQualificationResult(
            destination=destination,
            job_id=14201,
            step_component="0",
            terminal_state="COMPLETED",
            exit_code="0:0",
            manifest_sha256="a" * 64,
        )

    monkeypatch.setattr(  # type: ignore[attr-defined]
        cli, "execute_slurm_channel_qualification", execute
    )
    status = cli.main(
        [
            "slurm-production-qualification-001",
            str(destination),
            "--cluster-name",
            "white-lion",
            "--partition",
            "batch",
            "--target-node",
            "white-lion-node3",
        ]
    )

    assert status == 0
    assert observed["run_id"] == "slurm-production-qualification-001"
    assert observed["destination"] == destination
    assert observed["python_path"] == Path("/usr/bin/python3.10")
    assert observed["shell_path"] == Path("/bin/sh").resolve(strict=True)
    summary = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert summary["verification"] == "pass"
    assert summary["job_id"] == 14201


def test_cli_reports_infrastructure_failure(
    tmp_path: Path, monkeypatch: object, capsys: object
) -> None:
    def execute(**kwargs: object) -> SlurmQualificationResult:
        del kwargs
        raise FileExistsError("used")

    monkeypatch.setattr(  # type: ignore[attr-defined]
        cli, "execute_slurm_channel_qualification", execute
    )
    assert (
        cli.main(
            [
                "slurm-production-qualification-002",
                str(tmp_path / "used"),
                "--cluster-name",
                "white-lion",
                "--partition",
                "batch",
                "--target-node",
                "white-lion-node3",
            ]
        )
        == 65
    )
    error = capsys.readouterr().err  # type: ignore[attr-defined]
    assert "ambit-qualify-slurm-channel-v01" in error
