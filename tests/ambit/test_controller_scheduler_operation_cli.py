from __future__ import annotations

from dataclasses import replace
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
from src.ambit.controller_scheduler_operation_recovery import (
    ControllerSchedulerOperationRecoveryResult,
)
from src.ambit.schemas.controller_scheduler_operation_recovery import (
    ControllerSchedulerOperationRecovery,
    ControllerSchedulerOperationRecoveryDisposition,
    ControllerSchedulerOperationRecoveryPhase,
)


NORMALIZER = Path(
    "src/ambit/controller_scheduler_operation_normalizer.py"
).resolve()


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
    assert '"claimed_submitted_job_id":14154' in output.out
    assert '"source_sequence":1' in output.out
    assert '"argv":[' in output.out


def test_infrastructure_error_returns_65(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    def fail(**kwargs):
        raise ControllerSchedulerOperationLinuxError("unsafe evidence")

    monkeypatch.setattr(cli, "execute_controller_scheduler_operation", fail)
    assert cli.main(execute_args(tmp_path)) == 65
    assert "unsafe evidence" in capsys.readouterr().err


def test_discovers_unique_replay_verified_submit_for_exact_batch_script(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    root = tmp_path / "scheduler-operations"
    first = root / "operation-000001"
    third = root / "operation-000003"
    first.mkdir(parents=True)
    third.mkdir()
    batch = tmp_path / "workspace/attempts/attempt-2/attempt.sbatch"
    first_observation = replace(
        operation(),
        argv=("/usr/bin/sbatch", "--parsable", "/other/attempt.sbatch"),
    )
    third_observation = replace(
        operation(),
        operation_id="scheduler-operation-000003",
        source_sequence=3,
        claimed_submitted_job_id=14155,
        argv=("/usr/bin/sbatch", "--parsable", str(batch)),
    )

    def replay(path: Path, **kwargs):
        observed = first_observation if path == first else third_observation
        return replace(result(path), observation=observed)

    monkeypatch.setattr(
        cli,
        "verify_controller_scheduler_operation_package",
        replay,
    )
    assert cli.main(
        [
            "discover-submit",
            str(root),
            "--run-id",
            "production-run-001",
            "--batch-script",
            str(batch),
            "--normalizer",
            str(NORMALIZER),
        ]
    ) == 0
    output = capsys.readouterr().out
    assert '"operation_id":"scheduler-operation-000003"' in output
    assert '"claimed_submitted_job_id":14155' in output
    assert '"verification":"pass"' in output


def test_submit_discovery_rejects_ambiguous_matching_operations(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    root = tmp_path / "scheduler-operations"
    (root / "operation-000001").mkdir(parents=True)
    (root / "operation-000002").mkdir()
    batch = tmp_path / "attempt.sbatch"
    matching = replace(
        operation(),
        argv=("/usr/bin/sbatch", "--parsable", str(batch)),
    )
    monkeypatch.setattr(
        cli,
        "verify_controller_scheduler_operation_package",
        lambda path, **kwargs: replace(result(path), observation=matching),
    )

    assert cli.main(
        [
            "discover-submit",
            str(root),
            "--run-id",
            "production-run-001",
            "--batch-script",
            str(batch),
            "--normalizer",
            str(NORMALIZER),
        ]
    ) == 65
    assert "exactly one matching submit" in capsys.readouterr().err


def recovery_result(path: Path) -> ControllerSchedulerOperationRecoveryResult:
    recovered = result(path)
    return ControllerSchedulerOperationRecoveryResult(
        destination=path,
        recovery=ControllerSchedulerOperationRecovery(
            run_id="production-run-001",
            operation_id="scheduler-operation-000001",
            source_sequence=1,
            source_partial_manifest_sha256="a" * 64,
            source_file_names=("request.json",),
            phase=ControllerSchedulerOperationRecoveryPhase.REQUEST_RECORDED,
            disposition=(
                ControllerSchedulerOperationRecoveryDisposition.INTERRUPTED_UNKNOWN
            ),
            recovered_operation_record_id=recovered.operation.envelope.record_id,
            command_completion_confirmed=False,
            original_publication_completed=False,
        ),
        operation=recovered.operation,
        manifest_sha256="e" * 64,
    )


def test_recover_and_verify_recovery_print_machine_readable_summary(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    expected = recovery_result(tmp_path / "recovery")
    monkeypatch.setattr(
        cli,
        "recover_controller_scheduler_operation",
        lambda **kwargs: expected,
    )
    assert cli.main(
        [
            "recover",
            str(tmp_path / "evidence.partial"),
            str(expected.destination),
            "--normalizer",
            str(NORMALIZER),
        ]
    ) == 0
    output = capsys.readouterr().out
    assert '"disposition":"interrupted-unknown"' in output
    assert '"verification":"pass"' in output

    monkeypatch.setattr(
        cli,
        "verify_controller_scheduler_operation_recovery",
        lambda *args, **kwargs: expected,
    )
    assert cli.main(
        [
            "verify-recovery",
            str(expected.destination),
            "--normalizer",
            str(NORMALIZER),
        ]
    ) == 0
    assert '"phase":"request-recorded"' in capsys.readouterr().out
