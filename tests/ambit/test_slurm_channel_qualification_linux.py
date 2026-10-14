from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from src.ambit.slurm_channel_qualification_linux import (
    SlurmQualificationCommandResult,
    SlurmQualificationLinuxError,
    execute_slurm_channel_qualification,
    verify_slurm_channel_qualification_package,
)


@dataclass
class FakeSystem:
    root: Path
    job_id: int = 14200
    effective_user_id: int = 1000

    def __post_init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.cancelled = False

    def geteuid(self) -> int:
        return self.effective_user_id

    def monotonic(self) -> float:
        return 0.0

    def sleep(self, seconds: float) -> None:
        del seconds

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmQualificationCommandResult:
        del timeout_seconds
        self.calls.append(argv)
        command = Path(argv[0]).name
        if command == "sbatch":
            staging = self.root.with_name(self.root.name + ".partial")
            (staging / "step-ready.json").write_text(
                json.dumps({"job_id": self.job_id, "step_id": "0"}) + "\n",
                encoding="utf-8",
            )
            return SlurmQualificationCommandResult(
                0, f"{self.job_id}\n".encode(), b""
            )
        if command == "sacct":
            return SlurmQualificationCommandResult(
                0, f"{self.job_id}|COMPLETED|0:0\n".encode(), b""
            )
        if command == "scancel":
            self.cancelled = True
            return SlurmQualificationCommandResult(0, b"", b"")
        if "src.ambit.slurm_snapshot_capture_cli" in argv:
            raw = Path(argv[argv.index("--raw-root") + 1])
            derived = Path(argv[argv.index("--derived-root") + 1])
            snapshot_id = argv[argv.index("--snapshot-id") + 1]
            normalization_id = argv[argv.index("--normalization-id") + 1]
            (raw / snapshot_id).mkdir()
            (raw / snapshot_id / "snapshot.json").write_text("{}\n")
            (derived / normalization_id).mkdir()
            (derived / normalization_id / "normalization-report.json").write_text(
                "{}\n"
            )
            kind = argv[argv.index("--kind") + 1]
            status = 2 if kind == "final-job" else 0
            return SlurmQualificationCommandResult(status, b"", b"")
        if "src.ambit.slurm_reconciliation_cli" in argv:
            output = Path(argv[argv.index("--output-root") + 1])
            identifier = argv[argv.index("--reconciliation-id") + 1]
            destination = output / identifier
            destination.mkdir()
            (destination / "reconciliation.json").write_text("{}\n")
            (destination / "reconciliation-report.json").write_text("{}\n")
            return SlurmQualificationCommandResult(0, b"", b"")
        raise AssertionError(argv)


def executable(path: Path) -> Path:
    path.write_text("executable\n", encoding="utf-8")
    path.chmod(0o700)
    return path


def tools(tmp_path: Path) -> dict[str, Path]:
    return {
        name: executable(tmp_path / name)
        for name in (
            "python3.10",
            "sbatch",
            "sacct",
            "scontrol",
            "scancel",
            "srun",
            "sh",
        )
    }


def test_executes_four_phase_capture_and_seals_package(tmp_path: Path) -> None:
    destination = tmp_path / "slurm-production-qualification-001"
    system = FakeSystem(destination)
    paths = tools(tmp_path)
    progress: list[str] = []

    result = execute_slurm_channel_qualification(
        run_id="slurm-production-qualification-001",
        destination=destination,
        cluster_name="white-lion",
        partition="batch",
        target_node="white-lion-node3",
        python_path=paths["python3.10"],
        sbatch_path=paths["sbatch"],
        sacct_path=paths["sacct"],
        scontrol_path=paths["scontrol"],
        scancel_path=paths["scancel"],
        srun_path=paths["srun"],
        shell_path=paths["sh"],
        readiness_timeout_seconds=5,
        completion_timeout_seconds=5,
        command_timeout_seconds=3,
        system=system,
        reconciliation_verifier=lambda path: path,
        progress=progress.append,
    )

    assert result.destination == destination
    assert result.job_id == 14200
    assert result.step_component == "0"
    assert result.terminal_state == "COMPLETED"
    assert result.exit_code == "0:0"
    assert destination.is_dir()
    assert not destination.with_name(destination.name + ".partial").exists()
    assert (destination / "SHA256SUMS").is_file()
    assert all(
        line[64:68] == "  ./"
        for line in (destination / "SHA256SUMS").read_text().splitlines()
    )
    assert (destination / "qualification.json").is_file()
    assert (
        destination / "reconciliations" / "reconciliation" / "reconciliation.json"
    ).is_file()
    capture_kinds = [
        call[call.index("--kind") + 1]
        for call in system.calls
        if "src.ambit.slurm_snapshot_capture_cli" in call
    ]
    assert capture_kinds == [
        "live-job",
        "live-step",
        "final-accounting",
        "final-job",
    ]
    assert not system.cancelled
    submission = next(call for call in system.calls if Path(call[0]).name == "sbatch")
    assert "--export=NIL" in submission
    assert "--export=NONE" not in submission
    assert progress == [
        "submitted job_id=14200",
        "step-ready job_id=14200 step=0",
        "captured live-job and live-step",
        "released job_id=14200 step=0",
        "terminal job_id=14200 state=COMPLETED exit_code=0:0",
        "captured final-accounting and final-job",
        "reconciliation=pass",
        "publication=pass",
    ]

    verified = verify_slurm_channel_qualification_package(
        destination, reconciliation_verifier=lambda path: path
    )
    assert verified.job_id == 14200


def test_package_replay_rejects_changed_source(tmp_path: Path) -> None:
    destination = tmp_path / "slurm-production-qualification-tamper"
    system = FakeSystem(destination)
    paths = tools(tmp_path)
    execute_slurm_channel_qualification(
        run_id="slurm-production-qualification-tamper",
        destination=destination,
        cluster_name="white-lion",
        partition="batch",
        target_node="white-lion-node3",
        python_path=paths["python3.10"],
        sbatch_path=paths["sbatch"],
        sacct_path=paths["sacct"],
        scontrol_path=paths["scontrol"],
        scancel_path=paths["scancel"],
        srun_path=paths["srun"],
        shell_path=paths["sh"],
        system=system,
        reconciliation_verifier=lambda path: path,
    )
    (destination / "raw" / "live-job" / "snapshot.json").write_text(
        '{"changed":true}\n'
    )

    with pytest.raises(SlurmQualificationLinuxError, match="manifest digest"):
        verify_slurm_channel_qualification_package(
            destination, reconciliation_verifier=lambda path: path
        )


def test_readiness_timeout_retains_partial_and_cancels_owned_job(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "slurm-production-qualification-002"
    system = FakeSystem(destination)
    paths = tools(tmp_path)

    def no_ready(
        argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmQualificationCommandResult:
        if Path(argv[0]).name == "sbatch":
            system.calls.append(argv)
            return SlurmQualificationCommandResult(0, b"14200\n", b"")
        return FakeSystem.run(system, argv, timeout_seconds)

    system.run = no_ready  # type: ignore[method-assign]
    ticks = iter((0.0, 0.0, 6.0, 6.0))
    system.monotonic = lambda: next(ticks)  # type: ignore[method-assign]

    with pytest.raises(
        SlurmQualificationLinuxError, match="step readiness timed out"
    ):
        execute_slurm_channel_qualification(
            run_id="slurm-production-qualification-002",
            destination=destination,
            cluster_name="white-lion",
            partition="batch",
            target_node="white-lion-node3",
            python_path=paths["python3.10"],
            sbatch_path=paths["sbatch"],
            sacct_path=paths["sacct"],
            scontrol_path=paths["scontrol"],
            scancel_path=paths["scancel"],
            srun_path=paths["srun"],
            shell_path=paths["sh"],
            readiness_timeout_seconds=5,
            completion_timeout_seconds=5,
            command_timeout_seconds=3,
            system=system,
            reconciliation_verifier=lambda path: path,
        )

    assert not destination.exists()
    assert destination.with_name(destination.name + ".partial").is_dir()
    assert system.cancelled


def test_interruption_retains_named_failure_and_cancels_owned_job(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "slurm-production-qualification-interrupted"
    system = FakeSystem(destination)
    paths = tools(tmp_path)
    original_run = system.run

    def interrupt_capture(
        argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmQualificationCommandResult:
        if "src.ambit.slurm_snapshot_capture_cli" in argv:
            raise KeyboardInterrupt
        return original_run(argv, timeout_seconds)

    system.run = interrupt_capture  # type: ignore[method-assign]

    with pytest.raises(KeyboardInterrupt):
        execute_slurm_channel_qualification(
            run_id="slurm-production-qualification-interrupted",
            destination=destination,
            cluster_name="white-lion",
            partition="batch",
            target_node="white-lion-node3",
            python_path=paths["python3.10"],
            sbatch_path=paths["sbatch"],
            sacct_path=paths["sacct"],
            scontrol_path=paths["scontrol"],
            scancel_path=paths["scancel"],
            srun_path=paths["srun"],
            shell_path=paths["sh"],
            system=system,
        )

    failure = json.loads(
        destination.with_name(destination.name + ".partial")
        .joinpath("failure.json")
        .read_text(encoding="utf-8")
    )
    assert failure["failure"] == "KeyboardInterrupt"
    assert system.cancelled


def test_refuses_root_and_reused_destination(tmp_path: Path) -> None:
    destination = tmp_path / "slurm-production-qualification-003"
    paths = tools(tmp_path)
    root_system = FakeSystem(destination, effective_user_id=0)
    with pytest.raises(PermissionError, match="ordinary user"):
        execute_slurm_channel_qualification(
            run_id="slurm-production-qualification-003",
            destination=destination,
            cluster_name="white-lion",
            partition="batch",
            target_node="white-lion-node3",
            python_path=paths["python3.10"],
            sbatch_path=paths["sbatch"],
            sacct_path=paths["sacct"],
            scontrol_path=paths["scontrol"],
            scancel_path=paths["scancel"],
            srun_path=paths["srun"],
            shell_path=paths["sh"],
            system=root_system,
        )

    destination.mkdir()
    with pytest.raises(FileExistsError):
        execute_slurm_channel_qualification(
            run_id="slurm-production-qualification-003",
            destination=destination,
            cluster_name="white-lion",
            partition="batch",
            target_node="white-lion-node3",
            python_path=paths["python3.10"],
            sbatch_path=paths["sbatch"],
            sacct_path=paths["sacct"],
            scontrol_path=paths["scontrol"],
            scancel_path=paths["scancel"],
            srun_path=paths["srun"],
            shell_path=paths["sh"],
            system=FakeSystem(destination),
        )
