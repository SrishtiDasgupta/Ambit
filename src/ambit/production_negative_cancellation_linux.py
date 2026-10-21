"""Native N05 transaction for cancellation before workload release."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelLiveInputs,
    abort_production_seven_channel_pre_release,
)
from .schemas.production_negative_cancellation import (
    ProductionNegativeCancellationEvidence,
    ProductionNegativeCancellationValidationError,
)
from .schemas.slurm_snapshot import SlurmSnapshotKind
from .slurm_snapshot_collector import SlurmCommandResult, SlurmCommandRunner
from .storage.json_production_negative_cancellation import (
    encode_production_negative_cancellation_evidence,
)
from .storage.json_production_workload_barrier import (
    encode_production_workload_ready,
)
from .storage.json_slurm_normalization import read_slurm_normalized_snapshot


PRODUCTION_NEGATIVE_CANCELLATION_CLEANUP_SCHEMA_V01 = (
    "ambit.production-negative-cancellation-cleanup/v0.1"
)
PRODUCTION_NEGATIVE_CANCELLATION_COMMAND_SCHEMA_V01 = (
    "ambit.production-negative-cancellation-command/v0.1"
)
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionNegativeCancellationLinuxError(RuntimeError):
    """Raised after retaining the furthest safe N05 transaction boundary."""


@dataclass(frozen=True)
class ProductionNegativeCancellationConfiguration:
    coordination_root: Path
    barrier_root: Path
    destination: Path
    scancel_path: Path
    scancel_sha256: str
    command_timeout_seconds: int = 10


@dataclass(frozen=True)
class ProductionNegativeCancellationResult:
    directory: Path
    evidence: ProductionNegativeCancellationEvidence


TerminalAccountingObserver = Callable[[Path, int], Path]


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _stable(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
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
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeCancellationLinuxError(
            f"{field} is unavailable or unsafe"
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
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativeCancellationLinuxError(
            f"{field} changed while read"
        )
    return payload


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _validate_configuration(
    value: ProductionNegativeCancellationConfiguration,
) -> None:
    if not isinstance(value, ProductionNegativeCancellationConfiguration):
        raise ProductionNegativeCancellationLinuxError(
            "cancellation configuration is invalid"
        )
    if (
        not value.coordination_root.is_absolute()
        or not value.barrier_root.is_absolute()
        or not value.destination.is_absolute()
        or not value.scancel_path.is_absolute()
        or value.destination.exists()
        or value.destination.is_symlink()
        or value.destination.with_name(f"{value.destination.name}.partial").exists()
        or value.destination.parent.is_symlink()
        or not value.destination.parent.is_dir()
        or not isinstance(value.scancel_sha256, str)
        or len(value.scancel_sha256) != 64
        or any(item not in "0123456789abcdef" for item in value.scancel_sha256)
        or not isinstance(value.command_timeout_seconds, int)
        or isinstance(value.command_timeout_seconds, bool)
        or value.command_timeout_seconds < 1
    ):
        raise ProductionNegativeCancellationLinuxError(
            "cancellation configuration is invalid"
        )


def _release_absent(configuration: ProductionNegativeCancellationConfiguration) -> bool:
    return not any(
        path.exists() or path.is_symlink()
        for path in (
            configuration.coordination_root / "workload-release.json",
            configuration.barrier_root / "workload-release.json",
        )
    )


def execute_production_negative_cancellation(
    *,
    configuration: ProductionNegativeCancellationConfiguration,
    live: ProductionSevenChannelLiveInputs,
    runner: SlurmCommandRunner,
    terminal_accounting_observer: TerminalAccountingObserver,
) -> ProductionNegativeCancellationResult:
    """Stop owned lifetimes, cancel only their job, and retain exact proof."""

    _validate_configuration(configuration)
    if (
        not isinstance(live, ProductionSevenChannelLiveInputs)
        or not callable(runner)
        or not callable(terminal_accounting_observer)
    ):
        raise ProductionNegativeCancellationLinuxError(
            "cancellation transaction inputs are invalid"
        )
    if (
        live.apptainer_launch.barrier_root != configuration.barrier_root
        or live.ready.run_id != live.ready.subject.run_id
    ):
        raise ProductionNegativeCancellationLinuxError(
            "cancellation ownership identity disagrees"
        )
    ready_payload = encode_production_workload_ready(live.ready)
    for root, label in (
        (configuration.coordination_root, "trusted workload ready"),
        (configuration.barrier_root, "barrier workload ready"),
    ):
        if _stable(root / "workload-ready.json", label) != ready_payload:
            raise ProductionNegativeCancellationLinuxError(
                "workload-ready sources disagree"
            )
    if not _release_absent(configuration):
        raise ProductionNegativeCancellationLinuxError(
            "workload release already exists"
        )
    scancel_before = _stable(configuration.scancel_path, "scancel")
    try:
        scancel_metadata = configuration.scancel_path.lstat()
    except OSError as exc:
        raise ProductionNegativeCancellationLinuxError(
            "scancel is unavailable"
        ) from exc
    if (
        stat.S_IMODE(scancel_metadata.st_mode) & 0o111 == 0
        or _sha256(scancel_before) != configuration.scancel_sha256
    ):
        raise ProductionNegativeCancellationLinuxError(
            "scancel digest disagrees"
        )
    staging = configuration.destination.with_name(
        f"{configuration.destination.name}.partial"
    )
    staging.mkdir(mode=0o700)
    _write_once(staging / "workload-ready.json", ready_payload)
    _write_once(staging / "scancel.bin", scancel_before)
    cleanup = abort_production_seven_channel_pre_release(live)
    cleanup_payload = _canonical(
        {
            "schema_version": PRODUCTION_NEGATIVE_CANCELLATION_CLEANUP_SCHEMA_V01,
            "run_id": live.ready.run_id,
            "job_id": live.ready.subject.job_id,
            "step_id": live.ready.subject.step_id,
            "reason": cleanup.reason,
            "owner_order": list(cleanup.owner_order),
            "stopped_owners": list(cleanup.stopped_owners),
            "already_inactive_owners": list(cleanup.already_inactive_owners),
            "failed_owners": list(cleanup.failed_owners),
            "trusted_release_absent": True,
            "barrier_release_absent": True,
        }
    )
    _write_once(staging / "cleanup.json", cleanup_payload)

    argv = (str(configuration.scancel_path), str(live.ready.subject.job_id))
    command = runner(argv, configuration.command_timeout_seconds)
    if not isinstance(command, SlurmCommandResult):
        raise ProductionNegativeCancellationLinuxError(
            "scancel command result is invalid"
        )
    _write_once(staging / "scancel.stdout", command.stdout)
    _write_once(staging / "scancel.stderr", command.stderr)
    _write_once(
        staging / "scancel.json",
        _canonical(
            {
                "schema_version": (
                    PRODUCTION_NEGATIVE_CANCELLATION_COMMAND_SCHEMA_V01
                ),
                "argv": list(argv),
                "exit_code": command.returncode,
                "stdout_sha256": _sha256(command.stdout),
                "stdout_size_bytes": len(command.stdout),
                "stderr_sha256": _sha256(command.stderr),
                "stderr_size_bytes": len(command.stderr),
            }
        ),
    )
    scancel_after = _stable(configuration.scancel_path, "scancel")
    if scancel_after != scancel_before:
        raise ProductionNegativeCancellationLinuxError(
            "scancel changed during cancellation"
        )
    accounting_path = terminal_accounting_observer(
        staging, live.ready.subject.job_id
    )
    if not isinstance(accounting_path, Path) or not accounting_path.is_relative_to(
        staging
    ):
        raise ProductionNegativeCancellationLinuxError(
            "terminal accounting result is invalid"
        )
    accounting_payload = _stable(accounting_path, "terminal accounting")
    try:
        accounting = read_slurm_normalized_snapshot(accounting_path)
    except (OSError, ValueError) as exc:
        raise ProductionNegativeCancellationLinuxError(
            "terminal accounting is invalid"
        ) from exc
    states = accounting.job.native_states if accounting.job is not None else ()
    if (
        accounting.run_id != live.ready.run_id
        or accounting.source_kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
        or accounting.job is None
        or accounting.job.identity.locator.job_id != live.ready.subject.job_id
    ):
        raise ProductionNegativeCancellationLinuxError(
            "terminal accounting identity disagrees"
        )
    if not _release_absent(configuration):
        raise ProductionNegativeCancellationLinuxError(
            "workload release appeared during cancellation"
        )
    try:
        evidence = ProductionNegativeCancellationEvidence(
            run_id=live.ready.run_id,
            job_id=live.ready.subject.job_id,
            step_id=live.ready.subject.step_id,
            workload_ready_sha256=_sha256(ready_payload),
            cleanup_reason=cleanup.reason,
            owner_order=cleanup.owner_order,
            stopped_owners=cleanup.stopped_owners,
            already_inactive_owners=cleanup.already_inactive_owners,
            failed_owners=cleanup.failed_owners,
            trusted_release_absent=True,
            barrier_release_absent=True,
            scancel_path=str(configuration.scancel_path),
            scancel_sha256=configuration.scancel_sha256,
            scancel_argv=argv,
            scancel_exit_code=command.returncode,
            scancel_stdout_sha256=_sha256(command.stdout),
            scancel_stdout_size_bytes=len(command.stdout),
            scancel_stderr_sha256=_sha256(command.stderr),
            scancel_stderr_size_bytes=len(command.stderr),
            terminal_accounting_sha256=_sha256(accounting_payload),
            terminal_native_states=states,
        )
    except ProductionNegativeCancellationValidationError as exc:
        raise ProductionNegativeCancellationLinuxError(
            "cancellation evidence is unqualified"
        ) from exc
    _write_once(
        staging / "negative-cell-evidence.json",
        encode_production_negative_cancellation_evidence(evidence),
    )
    os.rename(staging, configuration.destination)
    return ProductionNegativeCancellationResult(configuration.destination, evidence)
