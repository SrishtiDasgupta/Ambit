from __future__ import annotations

from pathlib import Path

from tests.ambit.test_controller_scheduler_operation import operation

from src.ambit import controller_scheduler_operation_cli as cli
from src.ambit.controller_scheduler_operation_linux import (
    ControllerSchedulerOperationLinuxError,
    ControllerSchedulerOperationResult,
)
from src.ambit.controller_scheduler_operation_normalizer import (
    normalize_controller_scheduler_operation,
)


def result(path: Path, *, exit_code: int = 0) -> ControllerSchedulerOperationResult:
    observed = operation()
    if exit_code != 0:
        from dataclasses import replace

        from src.ambit.schemas.controller_scheduler_operation import (
            ControllerSchedulerOperationOutcome,
        )

        observed = replace(
            observed,
            outcome=ControllerSchedulerOperationOutcome.FAILED,
            exit_code=exit_code,
            claimed_submitted_job_id=None,
        )
    return ControllerSchedulerOperationResult(
        destination=path,
        observation=observed,
        operation=normalize_controller_scheduler_operation(
            observed, artifact_id="controller-scheduler-operation"
        ),
        command_stdout=b"14154\n" if exit_code == 0 else b"",
        command_stderr=b"denied\n" if exit_code else b"",
        manifest_sha256="d" * 64,
    )


def execute_args(tmp_path: Path) -> list[str]:
    return [
        "execute",
        "production-run-001",
        "scheduler-operation-000001",
        "1",
        str(tmp_path / "evidence"),
        "--decision-source-type",
        "deterministic-rule",
        "--decision-source-identity",
        "bounded-controller:0.1",
        "--operation",
        "submit",
        "--cluster-name",
        "white-lion",
        "--command",
        "/usr/bin/sbatch",
        "--command-sha256",
        "a" * 64,
        "--normalizer",
        str(Path("src/ambit/controller_scheduler_operation_normalizer.py").resolve()),
        "--",
        "--parsable",
        "job.sbatch",
    ]


def test_execute_forwards_command_streams_and_status(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    expected = result(tmp_path / "evidence")
    captured: dict[str, object] = {}

    def fake_execute(**kwargs):
        captured.update(kwargs)
        return expected

    monkeypatch.setattr(cli, "execute_controller_scheduler_operation", fake_execute)
    assert cli.main(execute_args(tmp_path)) == 0
    output = capsys.readouterr()
    assert output.out == "14154\n"
    assert output.err == ""
    assert captured["argv"] == (
        "/usr/bin/sbatch",
        "--parsable",
        "job.sbatch",
    )


def test_execute_preserves_scheduler_failure_status(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    expected = result(tmp_path / "evidence", exit_code=7)
    monkeypatch.setattr(
        cli,
        "execute_controller_scheduler_operation",
        lambda **kwargs: expected,
    )
    assert cli.main(execute_args(tmp_path)) == 7
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "denied\n"


def test_verify_prints_machine_readable_summary(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    expected = result(tmp_path / "evidence")
    monkeypatch.setattr(
        cli,
        "verify_controller_scheduler_operation_package",
        lambda *args, **kwargs: expected,
    )
    assert (
        cli.main(
            [
                "verify",
                str(expected.destination),
                "--normalizer",
                str(
                    Path(
                        "src/ambit/controller_scheduler_operation_normalizer.py"
                    ).resolve()
                ),
            ]
        )
        == 0
    )
    output = capsys.readouterr()
    assert '"verification":"pass"' in output.out
    assert '"manifest_sha256":"' + "d" * 64 + '"' in output.out


def test_infrastructure_error_returns_65(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    def fail(**kwargs):
        raise ControllerSchedulerOperationLinuxError("unsafe evidence")

    monkeypatch.setattr(cli, "execute_controller_scheduler_operation", fail)
    assert cli.main(execute_args(tmp_path)) == 65
    assert "unsafe evidence" in capsys.readouterr().err
