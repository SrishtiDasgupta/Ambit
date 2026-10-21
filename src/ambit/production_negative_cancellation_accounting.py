"""Bounded final-accounting observer for the native N05 transaction."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest
from .slurm_snapshot_collector import (
    SlurmCommandRunner,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
)
from .slurm_snapshot_normalization_run import run_slurm_snapshot_normalization
from .storage.json_slurm_normalization import read_slurm_normalized_snapshot


class ProductionNegativeCancellationAccountingError(RuntimeError):
    """Raised when N05 cannot prove terminal cancelled accounting."""


@dataclass(frozen=True)
class ProductionNegativeCancellationAccountingConfiguration:
    run_id: str
    cluster_name: str
    slurm_version: str
    collector_host: str
    sacct_path: Path
    sacct_sha256: str
    command_timeout_seconds: int = 10
    maximum_attempts: int = 30
    retry_interval_seconds: float = 1.0


SnapshotCollector = Callable[..., Path]
NormalizationRunner = Callable[..., Path]


def _stable_executable(path: Path, expected: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) & 0o111 == 0
            or before.st_size < 1
            or before.st_size > 64 * 1024 * 1024
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeCancellationAccountingError(
            "sacct is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
        item.st_mode,
    )
    if (
        identity(before) != identity(after)
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected
    ):
        raise ProductionNegativeCancellationAccountingError(
            "sacct identity disagrees"
        )
    return payload


def _validate(
    value: ProductionNegativeCancellationAccountingConfiguration,
) -> None:
    if not isinstance(
        value, ProductionNegativeCancellationAccountingConfiguration
    ):
        raise ProductionNegativeCancellationAccountingError(
            "accounting configuration is invalid"
        )
    if (
        not isinstance(value.run_id, str)
        or not value.run_id
        or "/" in value.run_id
        or not isinstance(value.cluster_name, str)
        or not value.cluster_name
        or not isinstance(value.slurm_version, str)
        or not value.slurm_version
        or not isinstance(value.collector_host, str)
        or not value.collector_host
        or not value.sacct_path.is_absolute()
        or not isinstance(value.sacct_sha256, str)
        or len(value.sacct_sha256) != 64
        or any(item not in "0123456789abcdef" for item in value.sacct_sha256)
        or not isinstance(value.command_timeout_seconds, int)
        or isinstance(value.command_timeout_seconds, bool)
        or value.command_timeout_seconds < 1
        or not isinstance(value.maximum_attempts, int)
        or isinstance(value.maximum_attempts, bool)
        or value.maximum_attempts < 1
        or not isinstance(value.retry_interval_seconds, (int, float))
        or isinstance(value.retry_interval_seconds, bool)
        or value.retry_interval_seconds < 0
    ):
        raise ProductionNegativeCancellationAccountingError(
            "accounting configuration is invalid"
        )


def observe_production_negative_cancellation_accounting(
    *,
    staging: Path,
    job_id: int,
    configuration: ProductionNegativeCancellationAccountingConfiguration,
    runner: SlurmCommandRunner,
    sleeper: Callable[[float], None],
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    snapshot_collector: SnapshotCollector = collect_slurm_snapshot,
    normalization_runner: NormalizationRunner = run_slurm_snapshot_normalization,
) -> Path:
    """Retain bounded attempts and return the canonical cancelled observation."""

    _validate(configuration)
    if (
        not isinstance(staging, Path)
        or not staging.is_dir()
        or isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id < 1
        or any(
            not callable(item)
            for item in (
                runner,
                sleeper,
                clock,
                snapshot_collector,
                normalization_runner,
            )
        )
    ):
        raise ProductionNegativeCancellationAccountingError(
            "accounting observation inputs are invalid"
        )
    sacct_before = _stable_executable(
        configuration.sacct_path, configuration.sacct_sha256
    )
    root = staging / "terminal-accounting"
    raw_root = root / "raw"
    normalized_root = root / "normalized"
    root.mkdir(mode=0o700)
    raw_root.mkdir(mode=0o700)
    normalized_root.mkdir(mode=0o700)
    collector_configuration = SlurmSnapshotCollectorConfiguration(
        scontrol_path=configuration.sacct_path,
        sacct_path=configuration.sacct_path,
        slurm_version=configuration.slurm_version,
        collector_host=configuration.collector_host,
        timeout_seconds=configuration.command_timeout_seconds,
    )
    for attempt in range(1, configuration.maximum_attempts + 1):
        suffix = f"{attempt:06d}"
        raw = snapshot_collector(
            root=raw_root,
            request=SlurmSnapshotRequest(
                snapshot_id=f"final-accounting-{suffix}",
                run_id=configuration.run_id,
                kind=SlurmSnapshotKind.FINAL_ACCOUNTING,
                cluster_name=configuration.cluster_name,
                job_id=job_id,
            ),
            configuration=collector_configuration,
            runner=runner,
            clock=clock,
        )
        normalized = normalization_runner(
            root=normalized_root,
            normalization_id=f"final-accounting-{suffix}-normalized",
            source_snapshot_directory=raw,
            clock=clock,
        )
        observation_path = normalized / "observation.json"
        try:
            observation = read_slurm_normalized_snapshot(observation_path)
        except (OSError, ValueError):
            observation = None
        if (
            observation is not None
            and observation.run_id == configuration.run_id
            and observation.source_kind is SlurmSnapshotKind.FINAL_ACCOUNTING
            and observation.job is not None
            and observation.job.identity.locator.cluster_name
            == configuration.cluster_name
            and observation.job.identity.locator.job_id == job_id
            and observation.job.native_states == ("CANCELLED",)
        ):
            if (
                _stable_executable(
                    configuration.sacct_path, configuration.sacct_sha256
                )
                != sacct_before
            ):
                raise ProductionNegativeCancellationAccountingError(
                    "sacct changed during accounting observation"
                )
            return observation_path
        if attempt < configuration.maximum_attempts:
            sleeper(float(configuration.retry_interval_seconds))
    if (
        _stable_executable(configuration.sacct_path, configuration.sacct_sha256)
        != sacct_before
    ):
        raise ProductionNegativeCancellationAccountingError(
            "sacct changed during accounting observation"
        )
    raise ProductionNegativeCancellationAccountingError(
        "cancelled terminal accounting was not observed"
    )
