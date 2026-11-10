from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import pytest

from src.ambit.controller_scheduler_operation_linux import (
    ControllerSchedulerCommandResult,
    ControllerSchedulerOperationLinuxError,
    ControllerSchedulerOperationResult,
    execute_controller_scheduler_operation,
    verify_controller_scheduler_operation_package,
)
from src.ambit.schemas.controller_scheduler_operation import (
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from src.ambit.schemas.operation_records import DecisionSourceType, Operation


@dataclass
class FakeSystem:
    result: ControllerSchedulerCommandResult | BaseException
    times: tuple[int, int] = (1_000, 2_000)
    end_start_ticks: int | None = None
    end_gateway_start_ticks: int | None = None

    def __post_init__(self) -> None:
        self.index = 0
        self.argv: tuple[str, ...] | None = None

    def boottime_ns(self) -> int:
        value = self.times[self.index]
        self.index += 1
        return value

    def source_host(self) -> str:
        return "white-lion-login"

    def boot_id(self) -> str:
        return "12345678-1234-1234-1234-123456789abc"

    def parent_pid(self) -> int:
        return 4000

    def gateway_pid(self) -> int:
        return 4100

    def process_start_ticks(self, pid: int) -> int:
        assert pid in {4000, 4100}
        if pid == 4100:
            if self.end_gateway_start_ticks is not None and getattr(
                self, "gateway_identity_reads", 0
            ):
                return self.end_gateway_start_ticks
            self.gateway_identity_reads = getattr(
                self, "gateway_identity_reads", 0
            ) + 1
            return 9100
        if self.end_start_ticks is not None and getattr(self, "identity_reads", 0):
            return self.end_start_ticks
        self.identity_reads = getattr(self, "identity_reads", 0) + 1
        return 9000

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> ControllerSchedulerCommandResult:
        assert timeout_seconds == 10
        self.argv = argv
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def executable(tmp_path: Path, name: str = "sbatch") -> tuple[Path, str]:
    path = tmp_path / name
    path.write_bytes(b"fixed scheduler executable\n")
    path.chmod(0o500)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def execute(
    tmp_path: Path,
    *,
    system: FakeSystem,
    kind: ControllerSchedulerOperationKind = ControllerSchedulerOperationKind.SUBMIT,
    target_job_id: int | None = None,
    normalizer_path: Path | None = None,
) -> ControllerSchedulerOperationResult:
    command, digest = executable(
        tmp_path,
        "sbatch"
        if kind is ControllerSchedulerOperationKind.SUBMIT
        else "scancel"
        if kind is ControllerSchedulerOperationKind.CANCEL
        else "scontrol",
    )
    return execute_controller_scheduler_operation(
        run_id="production-run-001",
        operation_id="scheduler-operation-000001",
        source_sequence=1,
        decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
        decision_source_identity="bounded-controller:0.1",
        operation=kind,
        scheduler_cluster="white-lion",
        target_job_id=target_job_id,
        command_path=command,
        command_sha256=digest,
        argv=(str(command), "--parsable", "job.sbatch")
        if kind is ControllerSchedulerOperationKind.SUBMIT
        else (str(command), str(target_job_id))
        if kind is ControllerSchedulerOperationKind.CANCEL
        else (str(command), "show", "job", str(target_job_id), "--json"),
        destination=tmp_path / "evidence",
        normalizer_path=normalizer_path or Path(
            "src/ambit/controller_scheduler_operation_normalizer.py"
        ).resolve(),
        timeout_seconds=10,
        system=system,
    )


def test_declared_normalizer_must_match_loaded_code_before_scheduler_execution(tmp_path: Path) -> None:
    normalizer = tmp_path / "different-normalizer.py"
    normalizer.write_bytes(b"# This file is not the loaded normalizer.\n")
    normalizer.chmod(0o400)
    system = FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b""))
    with pytest.raises(ControllerSchedulerOperationLinuxError, match="loaded implementation"):
        execute(tmp_path, system=system, normalizer_path=normalizer)
    assert system.argv is None
    assert not (tmp_path / "evidence.partial").exists()


def test_replay_cannot_pin_an_unrelated_normalizer_file(tmp_path: Path) -> None:
    result = execute(tmp_path, system=FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b"")))
    normalizer = tmp_path / "different-normalizer.py"
    normalizer.write_bytes(b"# Unrelated implementation.\n")
    normalizer.chmod(0o400)
    with pytest.raises(ControllerSchedulerOperationLinuxError, match="loaded implementation"):
        verify_controller_scheduler_operation_package(result.destination, normalizer_path=normalizer)


def test_execute_and_replay_successful_submit(tmp_path: Path) -> None:
    system = FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b""))
    result = execute(tmp_path, system=system)
    assert result.observation.schema_version == "ambit.controller-scheduler-operation/v0.2"
    assert result.observation.clock_source == "CLOCK_BOOTTIME"
    assert result.observation.clock_domain_id == "linux-boottime:" + system.boot_id()
    assert result.observation.claimed_submitted_job_id == 14154
    assert result.operation.operation is Operation.SCHEDULER_SUBMIT
    assert result.command_stdout == b"14154\n"
    assert result.command_stderr == b""
    replay = verify_controller_scheduler_operation_package(
        result.destination,
        normalizer_path=Path(
            "src/ambit/controller_scheduler_operation_normalizer.py"
        ).resolve(),
    )
    assert replay == result
    assert system.argv is not None


def test_execute_and_replay_failed_query(tmp_path: Path) -> None:
    system = FakeSystem(ControllerSchedulerCommandResult(1, b"", b"not found\n"))
    result = execute(
        tmp_path,
        system=system,
        kind=ControllerSchedulerOperationKind.QUERY,
        target_job_id=14154,
    )
    assert result.observation.outcome is ControllerSchedulerOperationOutcome.FAILED
    assert result.observation.exit_code == 1
    assert result.operation.operation is Operation.SCHEDULER_QUERY


def test_execute_and_replay_successful_cancel(tmp_path: Path) -> None:
    result = execute(
        tmp_path,
        system=FakeSystem(ControllerSchedulerCommandResult(0, b"", b"")),
        kind=ControllerSchedulerOperationKind.CANCEL,
        target_job_id=14154,
    )
    assert result.operation.operation is Operation.SCHEDULER_CANCEL
    assert result.observation.target_job_id == 14154


def test_command_failure_retains_started_attempt(tmp_path: Path) -> None:
    system = FakeSystem(OSError("execution unavailable"))
    with pytest.raises(OSError):
        execute(tmp_path, system=system)
    partial = tmp_path / "evidence.partial"
    assert (partial / "request.json").is_file()
    assert not (tmp_path / "evidence").exists()
    assert not (partial / "SHA256SUMS").exists()


def test_controller_identity_change_retains_unsealed_outputs(tmp_path: Path) -> None:
    system = FakeSystem(
        ControllerSchedulerCommandResult(0, b"14154\n", b""),
        end_start_ticks=9001,
    )
    with pytest.raises(
        ControllerSchedulerOperationLinuxError,
        match="process identity changed",
    ):
        execute(tmp_path, system=system)
    partial = tmp_path / "evidence.partial"
    assert (partial / "request.json").is_file()
    assert (partial / "stdout.raw").read_bytes() == b"14154\n"
    assert not (partial / "observation.json").exists()


def test_gateway_identity_change_retains_unsealed_outputs(tmp_path: Path) -> None:
    system = FakeSystem(
        ControllerSchedulerCommandResult(0, b"14154\n", b""),
        end_gateway_start_ticks=9101,
    )
    with pytest.raises(
        ControllerSchedulerOperationLinuxError,
        match="process identity changed",
    ):
        execute(tmp_path, system=system)
    partial = tmp_path / "evidence.partial"
    assert (partial / "request.json").is_file()
    assert (partial / "stdout.raw").read_bytes() == b"14154\n"
    assert not (partial / "observation.json").exists()


def test_wrong_command_digest_is_rejected_before_attempt(tmp_path: Path) -> None:
    command, _ = executable(tmp_path)
    system = FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b""))
    with pytest.raises(ControllerSchedulerOperationLinuxError, match="digest"):
        execute_controller_scheduler_operation(
            run_id="production-run-001",
            operation_id="scheduler-operation-000001",
            source_sequence=1,
            decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
            decision_source_identity="bounded-controller:0.1",
            operation=ControllerSchedulerOperationKind.SUBMIT,
            scheduler_cluster="white-lion",
            target_job_id=None,
            command_path=command,
            command_sha256="0" * 64,
            argv=(str(command), "--parsable", "job.sbatch"),
            destination=tmp_path / "evidence",
            normalizer_path=Path(
                "src/ambit/controller_scheduler_operation_normalizer.py"
            ).resolve(),
            system=system,
        )
    assert not (tmp_path / "evidence.partial").exists()


def test_non_slurm_command_role_is_rejected(tmp_path: Path) -> None:
    command, digest = executable(tmp_path, "sh")
    system = FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b""))
    with pytest.raises(ControllerSchedulerOperationLinuxError, match="command role"):
        execute_controller_scheduler_operation(
            run_id="production-run-001",
            operation_id="scheduler-operation-000001",
            source_sequence=1,
            decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
            decision_source_identity="bounded-controller:0.1",
            operation=ControllerSchedulerOperationKind.SUBMIT,
            scheduler_cluster="white-lion",
            target_job_id=None,
            command_path=command,
            command_sha256=digest,
            argv=(str(command), "job.sbatch"),
            destination=tmp_path / "evidence",
            normalizer_path=Path(
                "src/ambit/controller_scheduler_operation_normalizer.py"
            ).resolve(),
            system=system,
        )


def test_manifest_consistent_operation_substitution_is_rejected(
    tmp_path: Path,
) -> None:
    result = execute(
        tmp_path,
        system=FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b"")),
    )
    operation_path = result.destination / "operation.jsonl"
    payload = operation_path.read_bytes().replace(b"claimed-job:14154", b"claimed-job:14155")
    operation_path.write_bytes(payload)
    manifest_path = result.destination / "SHA256SUMS"
    lines = []
    for path in sorted(
        item for item in result.destination.iterdir() if item.name != "SHA256SUMS"
    ):
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    manifest_path.chmod(0o600)
    manifest_path.write_text("".join(lines), encoding="ascii")
    with pytest.raises(ControllerSchedulerOperationLinuxError):
        verify_controller_scheduler_operation_package(
            result.destination,
            normalizer_path=Path(
                "src/ambit/controller_scheduler_operation_normalizer.py"
            ).resolve(),
        )


def test_destination_reuse_is_rejected(tmp_path: Path) -> None:
    result = execute(
        tmp_path,
        system=FakeSystem(ControllerSchedulerCommandResult(0, b"14154\n", b"")),
    )
    assert result.destination.exists()
    command = tmp_path / "sbatch"
    digest = hashlib.sha256(command.read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):
        execute_controller_scheduler_operation(
            run_id="production-run-001",
            operation_id="scheduler-operation-000002",
            source_sequence=2,
            decision_source_type=DecisionSourceType.DETERMINISTIC_RULE,
            decision_source_identity="bounded-controller:0.1",
            operation=ControllerSchedulerOperationKind.SUBMIT,
            scheduler_cluster="white-lion",
            target_job_id=None,
            command_path=command,
            command_sha256=digest,
            argv=(str(command), "--parsable", "job.sbatch"),
            destination=result.destination,
            normalizer_path=Path(
                "src/ambit/controller_scheduler_operation_normalizer.py"
            ).resolve(),
            system=FakeSystem(
                ControllerSchedulerCommandResult(0, b"14155\n", b"")
            ),
        )
