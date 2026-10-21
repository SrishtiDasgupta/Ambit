from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_negative_cancellation_accounting import (
    ProductionNegativeCancellationAccountingConfiguration,
    ProductionNegativeCancellationAccountingError,
    observe_production_negative_cancellation_accounting,
)
from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmJobIdentity,
    SlurmJobLocator,
    SlurmJobObservation,
    SlurmNormalizedSnapshot,
)
from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind
from src.ambit.storage.json_slurm_normalization import (
    write_slurm_normalized_snapshot,
)


NOW = datetime(2026, 10, 21, tzinfo=timezone.utc)


def _configuration(
    tmp_path: Path,
) -> ProductionNegativeCancellationAccountingConfiguration:
    sacct = tmp_path / "sacct"
    sacct.write_bytes(b"sacct-v1\n")
    sacct.chmod(0o700)
    return ProductionNegativeCancellationAccountingConfiguration(
        run_id="n05-run-001",
        cluster_name="white-lion",
        slurm_version="slurm 25.05.3",
        collector_host="white-lion-node3",
        sacct_path=sacct,
        sacct_sha256=hashlib.sha256(sacct.read_bytes()).hexdigest(),
        maximum_attempts=3,
        retry_interval_seconds=0,
    )


def _observation(path: Path, states: tuple[str, ...]) -> None:
    write_slurm_normalized_snapshot(
        path,
        SlurmNormalizedSnapshot(
            snapshot_id="attempt",
            run_id="n05-run-001",
            source_kind=SlurmSnapshotKind.FINAL_ACCOUNTING,
            source_stdout_sha256="a" * 64,
            normalized_at_utc=NOW,
            slurm_release="25.05.3",
            data_parser="data_parser/v0.0.43",
            job=SlurmJobObservation(
                identity=SlurmJobIdentity(
                    SlurmJobLocator("white-lion", 14210), 1
                ),
                name="ambit-n05",
                native_states=states,
                partition="batch",
                node_expression="white-lion-node3",
                batch_host="white-lion-node3",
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


def test_retries_nonterminal_accounting_and_retains_every_attempt(
    tmp_path: Path,
) -> None:
    configuration = _configuration(tmp_path)
    staging = tmp_path / "source.partial"
    staging.mkdir()
    attempts = 0
    sleeps: list[float] = []

    def collect(**kwargs: object) -> Path:
        root = kwargs["root"]
        request = kwargs["request"]
        assert isinstance(root, Path)
        destination = root / request.snapshot_id
        destination.mkdir()
        return destination

    def normalize(**kwargs: object) -> Path:
        nonlocal attempts
        attempts += 1
        root = kwargs["root"]
        identifier = kwargs["normalization_id"]
        assert isinstance(root, Path)
        assert isinstance(identifier, str)
        destination = root / identifier
        destination.mkdir()
        _observation(
            destination / "observation.json",
            ("RUNNING",) if attempts == 1 else ("CANCELLED",),
        )
        return destination

    result = observe_production_negative_cancellation_accounting(
        staging=staging,
        job_id=14210,
        configuration=configuration,
        runner=lambda argv, timeout: None,
        sleeper=sleeps.append,
        snapshot_collector=collect,
        normalization_runner=normalize,
    )

    assert attempts == 2
    assert sleeps == [0.0]
    assert result.name == "observation.json"
    assert len(tuple(staging.glob("terminal-accounting/raw/*"))) == 2
    assert len(tuple(staging.glob("terminal-accounting/normalized/*"))) == 2


def test_exhaustion_retains_all_attempts_and_fails_closed(tmp_path: Path) -> None:
    configuration = _configuration(tmp_path)
    staging = tmp_path / "source.partial"
    staging.mkdir()

    def collect(**kwargs: object) -> Path:
        root = kwargs["root"]
        request = kwargs["request"]
        destination = root / request.snapshot_id
        destination.mkdir()
        return destination

    def normalize(**kwargs: object) -> Path:
        root = kwargs["root"]
        destination = root / kwargs["normalization_id"]
        destination.mkdir()
        _observation(destination / "observation.json", ("RUNNING",))
        return destination

    with pytest.raises(
        ProductionNegativeCancellationAccountingError,
        match="was not observed",
    ):
        observe_production_negative_cancellation_accounting(
            staging=staging,
            job_id=14210,
            configuration=configuration,
            runner=lambda argv, timeout: None,
            sleeper=lambda interval: None,
            snapshot_collector=collect,
            normalization_runner=normalize,
        )

    assert len(tuple(staging.glob("terminal-accounting/raw/*"))) == 3
    assert len(tuple(staging.glob("terminal-accounting/normalized/*"))) == 3
