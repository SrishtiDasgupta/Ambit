from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_negative_cancellation_linux import (
    ProductionNegativeCancellationConfiguration,
    ProductionNegativeCancellationControllerTransition,
    ProductionNegativeCancellationLinuxError,
    execute_production_negative_cancellation,
)
from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmJobIdentity,
    SlurmJobLocator,
    SlurmJobObservation,
    SlurmNormalizedSnapshot,
)
from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind
from src.ambit.slurm_snapshot_collector import SlurmCommandResult
from src.ambit.storage.json_production_workload_barrier import (
    encode_production_workload_ready,
)
from src.ambit.storage.json_slurm_normalization import (
    write_slurm_normalized_snapshot,
)

from .test_production_seven_channel_lifecycle_linux import inputs


def _configuration(
    tmp_path: Path, barrier_root: Path
) -> ProductionNegativeCancellationConfiguration:
    scancel = tmp_path / "scancel"
    scancel.write_bytes(b"scancel-v1\n")
    scancel.chmod(0o700)
    coordination = tmp_path / "coordination"
    coordination.mkdir()
    return ProductionNegativeCancellationConfiguration(
        coordination_root=coordination,
        barrier_root=barrier_root,
        destination=tmp_path / "n05-source",
        scancel_path=scancel,
        scancel_sha256=hashlib.sha256(scancel.read_bytes()).hexdigest(),
    )


def _prepare_ready(configuration, live) -> None:
    payload = encode_production_workload_ready(live.ready)
    configuration.coordination_root.joinpath("workload-ready.json").write_bytes(
        payload
    )
    configuration.barrier_root.mkdir(mode=0o700)
    configuration.barrier_root.joinpath("workload-ready.json").write_bytes(payload)


def _accounting(staging: Path, live) -> Path:
    directory = staging / "terminal-accounting"
    directory.mkdir()
    path = directory / "observation.json"
    subject = live.ready.subject
    write_slurm_normalized_snapshot(
        path,
        SlurmNormalizedSnapshot(
            snapshot_id="n05-final-accounting",
            run_id=live.ready.run_id,
            source_kind=SlurmSnapshotKind.FINAL_ACCOUNTING,
            source_stdout_sha256="9" * 64,
            normalized_at_utc=datetime(2026, 10, 21, tzinfo=timezone.utc),
            slurm_release="25.05.3",
            data_parser="data_parser/v0.0.43",
            job=SlurmJobObservation(
                identity=SlurmJobIdentity(
                    locator=SlurmJobLocator(
                        subject.cluster_name, subject.job_id
                    ),
                    submission_time_epoch_seconds=1,
                ),
                name="ambit-n05",
                native_states=("CANCELLED",),
                partition="batch",
                node_expression=subject.node_name,
                batch_host=subject.node_name,
                declared_node_count=1,
                task_count=1,
                cpu_count=1,
                start_time_epoch_seconds=1,
                exit_observation=None,
            ),
            steps=(),
            warnings=(),
        ),
    )
    return path


def _transition(live) -> ProductionNegativeCancellationControllerTransition:
    subject = live.ready.subject
    return ProductionNegativeCancellationControllerTransition(
        run_id=live.ready.run_id,
        job_id=subject.job_id,
        step_id=subject.step_id,
        boot_id=subject.boot_id,
        controller_pid=999,
        controller_process_start_ticks=777,
        source_cgroup_path="/system.slice/sshd.service",
        joined_cgroup_path=subject.cgroup_path,
        cancellation_cgroup_path="/system.slice/sshd.service",
    )


def test_cancels_only_owned_job_after_retaining_cleanup(tmp_path: Path) -> None:
    live, order, process = inputs(tmp_path / "live")
    configuration = _configuration(tmp_path, live.apptainer_launch.barrier_root)
    _prepare_ready(configuration, live)
    observed: list[tuple[str, ...]] = []

    def runner(argv: tuple[str, ...], timeout: int) -> SlurmCommandResult:
        assert timeout == 10
        assert configuration.destination.with_name(
            "n05-source.partial"
        ).joinpath("cleanup.json").is_file()
        assert configuration.destination.with_name(
            "n05-source.partial"
        ).joinpath("controller-cgroup-transition.json").is_file()
        observed.append(argv)
        return SlurmCommandResult(0, b"", b"")

    result = execute_production_negative_cancellation(
        configuration=configuration,
        live=live,
        runner=runner,
        terminal_accounting_observer=lambda staging, job_id: _accounting(
            staging, live
        ),
        controller_transition=lambda: _transition(live),
    )

    assert observed == [
        (str(configuration.scancel_path), str(live.ready.subject.job_id))
    ]
    assert result.evidence.terminal_native_states == ("CANCELLED",)
    assert result.evidence.failed_owners == ()
    assert hashlib.sha256(
        result.directory.joinpath("workload-ready.json").read_bytes()
    ).hexdigest() == result.evidence.workload_ready_sha256
    assert result.directory.joinpath("scancel.bin").read_bytes() == b"scancel-v1\n"
    assert order == ["network", "filesystem", "process"]
    assert process.terminated is True
    assert result.directory.is_dir()
    assert not result.directory.with_name("n05-source.partial").exists()


def test_existing_release_refuses_cleanup_and_cancellation(tmp_path: Path) -> None:
    live, order, process = inputs(tmp_path / "live")
    configuration = _configuration(tmp_path, live.apptainer_launch.barrier_root)
    _prepare_ready(configuration, live)
    configuration.coordination_root.joinpath("workload-release.json").write_bytes(
        b"present\n"
    )
    called = False

    def runner(argv: tuple[str, ...], timeout: int) -> SlurmCommandResult:
        del argv, timeout
        nonlocal called
        called = True
        return SlurmCommandResult(0, b"", b"")

    with pytest.raises(
        ProductionNegativeCancellationLinuxError,
        match="release already exists",
    ):
        execute_production_negative_cancellation(
            configuration=configuration,
            live=live,
            runner=runner,
            terminal_accounting_observer=lambda staging, job_id: _accounting(
                staging, live
            ),
            controller_transition=lambda: _transition(live),
        )

    assert called is False
    assert order == []
    assert process.terminated is False


def test_failed_scancel_retains_cleanup_and_command_partial(tmp_path: Path) -> None:
    live, order, process = inputs(tmp_path / "live")
    configuration = _configuration(tmp_path, live.apptainer_launch.barrier_root)
    _prepare_ready(configuration, live)

    with pytest.raises(
        ProductionNegativeCancellationLinuxError,
        match="evidence is unqualified",
    ):
        execute_production_negative_cancellation(
            configuration=configuration,
            live=live,
            runner=lambda argv, timeout: SlurmCommandResult(
                1, b"", b"denied\n"
            ),
            terminal_accounting_observer=lambda staging, job_id: _accounting(
                staging, live
            ),
            controller_transition=lambda: _transition(live),
        )

    partial = configuration.destination.with_name("n05-source.partial")
    assert partial.joinpath("cleanup.json").is_file()
    assert partial.joinpath("controller-cgroup-transition.json").is_file()
    assert partial.joinpath("workload-ready.json").is_file()
    assert partial.joinpath("scancel.bin").is_file()
    assert partial.joinpath("scancel.json").is_file()
    assert not configuration.destination.exists()
    assert order == ["network", "filesystem", "process"]
    assert process.terminated is True
