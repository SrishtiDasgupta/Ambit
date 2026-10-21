"""Trusted post-allocation Slurm collection and reconciliation."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .production_slurm_terminal_handoff import (
    verify_production_slurm_terminal_handoff,
)
from .schemas.production_slurm_terminal import ProductionSlurmTerminalHandoff
from .schemas.slurm_reconciliation import SlurmReconciliationDisposition
from .schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest
from .slurm_channel_capture_run import (
    adapt_slurm_reconciliation,
    verify_slurm_reconciliation,
)
from .slurm_reconciliation_artifacts import (
    load_slurm_reconciliation_artifacts,
    reconcile_slurm_artifacts,
)
from .slurm_reconciliation_run import run_slurm_reconciliation
from .slurm_snapshot_collector import (
    SlurmCommandRunner,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
)
from .slurm_snapshot_normalization_run import run_slurm_snapshot_normalization
from .storage.json_production_channel_precondition import (
    decode_production_channel_precondition_receipt,
)
from .storage.json_slurm_normalization import read_slurm_normalized_snapshot
from .storage.json_sensor_bundle import decode_sensor_channel_outcome


PRODUCTION_SLURM_TERMINAL_OBSERVER_SCHEMA_V01 = (
    "ambit.production-slurm-terminal-observer/v0.1"
)
_MAX_FILE_BYTES = 1024 * 1024 * 1024
_TERMINAL_STATES = frozenset(
    {
        "BOOT_FAIL",
        "CANCELLED",
        "COMPLETED",
        "DEADLINE",
        "FAILED",
        "NODE_FAIL",
        "OUT_OF_MEMORY",
        "PREEMPTED",
        "REVOKED",
        "TIMEOUT",
    }
)


class ProductionSlurmTerminalObserverError(RuntimeError):
    """Raised when final Slurm evidence cannot be safely produced or replayed."""


@dataclass(frozen=True)
class ProductionSlurmTerminalObserverConfiguration:
    coordination_root: Path
    compatibility_manifest_path: Path
    workload_observation_relative_path: str
    handoff_relative_path: str
    destination: Path
    scontrol_path: Path
    scontrol_sha256: str
    sacct_path: Path
    sacct_sha256: str
    cluster_name: str
    slurm_version: str
    collector_host: str
    command_timeout_seconds: int = 10
    maximum_accounting_attempts: int = 30
    retry_interval_seconds: float = 1.0
    supplementary_artifacts: tuple[tuple[str, bytes], ...] = ()


@dataclass(frozen=True)
class ProductionSlurmTerminalObserverResult:
    directory: Path
    run_id: str
    job_id: int
    accounting_attempts: int
    reconciliation_disposition: SlurmReconciliationDisposition
    manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _relative(value: str, field: str) -> PurePosixPath:
    path = PurePosixPath(value) if isinstance(value, str) else None
    if (
        path is None
        or path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ProductionSlurmTerminalObserverError(f"{field} is invalid")
    return path


def _stable(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionSlurmTerminalObserverError(
            f"{field} is unavailable or unsafe"
        ) from exc
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionSlurmTerminalObserverError(f"{field} changed while read")
    return payload


def _source(root: Path, relative: str, field: str) -> bytes:
    path = _relative(relative, field)
    current = root
    try:
        for part in path.parts[:-1]:
            current /= part
            metadata = current.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise OSError("unsafe")
    except OSError as exc:
        raise ProductionSlurmTerminalObserverError(
            f"{field} parent is unavailable or unsafe"
        ) from exc
    return _stable(root.joinpath(*path.parts), field, allow_empty=True)


def _write_once(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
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
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _executable(path: Path, expected: str, field: str) -> bytes:
    payload = _stable(path, field)
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionSlurmTerminalObserverError(f"{field} is unavailable") from exc
    if (
        not path.is_absolute()
        or stat.S_IMODE(metadata.st_mode) & 0o111 == 0
        or not isinstance(expected, str)
        or len(expected) != 64
        or _sha256(payload) != expected
    ):
        raise ProductionSlurmTerminalObserverError(f"{field} identity disagrees")
    return payload


def _manifest(root: Path) -> bytes:
    lines: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionSlurmTerminalObserverError("package contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            if relative == Path("SHA256SUMS"):
                continue
            payload = _stable(path, relative.as_posix(), allow_empty=True)
            lines.append(f"{_sha256(payload)}  ./{relative.as_posix()}\n")
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionSlurmTerminalObserverError(
                "package contains an unsafe entry"
            )
    return "".join(lines).encode("ascii")


def _copy_source_chain(
    *,
    configuration: ProductionSlurmTerminalObserverConfiguration,
    staging: Path,
) -> None:
    root = configuration.coordination_root
    fixed = (
        "workload-ready.json",
        "workload-release.json",
        "preconditions/slurm.json",
        configuration.workload_observation_relative_path,
        configuration.handoff_relative_path,
    )
    receipt_payload = _source(root, "preconditions/slurm.json", "Slurm receipt")
    try:
        receipt = decode_production_channel_precondition_receipt(receipt_payload)
    except ValueError as exc:
        raise ProductionSlurmTerminalObserverError("Slurm receipt is invalid") from exc
    payloads: dict[str, bytes] = {
        relative: _source(root, relative, relative) for relative in fixed
    }
    for artifact in receipt.artifacts:
        payload = _source(root, artifact.relative_path, artifact.artifact_id)
        if len(payload) != artifact.size_bytes or _sha256(payload) != artifact.sha256:
            raise ProductionSlurmTerminalObserverError(
                "Slurm receipt artifact disagrees"
            )
        payloads[artifact.relative_path] = payload
    for relative, payload in payloads.items():
        _write_once(staging / "source" / "coordination" / relative, payload)
    _write_once(
        staging / "source" / "compatibility-manifest.json",
        _stable(configuration.compatibility_manifest_path, "compatibility manifest"),
    )


def _copy_live_snapshot(staging: Path, name: str) -> Path:
    source = staging / "source" / "coordination" / "live" / "slurm" / name
    destination = staging / "raw" / name
    destination.mkdir(mode=0o700, parents=True)
    for filename in ("snapshot.json", "stdout.json", "stderr.txt"):
        _write_once(
            destination / filename,
            _stable(source / filename, f"{name}/{filename}", allow_empty=True),
        )
    return destination


def _reject_changed_terminal_source(
    *,
    staging: Path,
    handoff: ProductionSlurmTerminalHandoff,
    source: str,
    before: bytes,
    after: bytes,
) -> None:
    if source not in {"sacct", "scontrol"} or before == after:
        raise ProductionSlurmTerminalObserverError(
            "terminal source-change evidence is invalid"
        )
    _write_once(staging / "failure-source-before.bin", before)
    _write_once(staging / "failure-source-after.bin", after)
    _write_once(
        staging / "failure.json",
        _canonical(
            {
                "schema_version": PRODUCTION_SLURM_TERMINAL_OBSERVER_SCHEMA_V01,
                "run_id": handoff.run_id,
                "job_id": handoff.job_id,
                "failure": "terminal-source-changed",
                "source": source,
                "expected_sha256": _sha256(before),
                "observed_sha256": _sha256(after),
            }
        ),
    )
    raise ProductionSlurmTerminalObserverError(
        f"{source} executable changed during observation"
    )


def _terminal_accounting(normalized: Path) -> bool:
    try:
        observation = read_slurm_normalized_snapshot(normalized / "observation.json")
    except (OSError, ValueError):
        return False
    return (
        observation.source_kind is SlurmSnapshotKind.FINAL_ACCOUNTING
        and observation.job is not None
        and bool(observation.job.native_states)
        and all(state in _TERMINAL_STATES for state in observation.job.native_states)
    )


def _validate_configuration(
    value: ProductionSlurmTerminalObserverConfiguration,
) -> None:
    if not isinstance(value, ProductionSlurmTerminalObserverConfiguration):
        raise ProductionSlurmTerminalObserverError("configuration is invalid")
    _relative(value.workload_observation_relative_path, "workload path")
    _relative(value.handoff_relative_path, "handoff path")
    if (
        not isinstance(value.supplementary_artifacts, tuple)
        or any(
            not isinstance(item, tuple)
            or len(item) != 2
            or not isinstance(item[0], str)
            or not item[0].startswith("qualification/")
            or _relative(item[0], "supplementary artifact").as_posix()
            != item[0]
            or not isinstance(item[1], bytes)
            or not 1 <= len(item[1]) <= _MAX_FILE_BYTES
            for item in value.supplementary_artifacts
        )
        or len({item[0] for item in value.supplementary_artifacts})
        != len(value.supplementary_artifacts)
    ):
        raise ProductionSlurmTerminalObserverError(
            "supplementary artifacts are invalid"
        )
    if (
        not isinstance(value.cluster_name, str)
        or not value.cluster_name
        or "/" in value.cluster_name
        or not isinstance(value.slurm_version, str)
        or not value.slurm_version
        or not isinstance(value.collector_host, str)
        or not value.collector_host
        or not value.coordination_root.is_absolute()
        or not value.compatibility_manifest_path.is_absolute()
        or not value.destination.is_absolute()
        or value.destination.exists()
        or value.destination.is_symlink()
        or value.destination.with_name(f"{value.destination.name}.partial").exists()
        or value.destination.parent.is_symlink()
        or not value.destination.parent.is_dir()
        or not isinstance(value.command_timeout_seconds, int)
        or isinstance(value.command_timeout_seconds, bool)
        or value.command_timeout_seconds < 1
        or not isinstance(value.maximum_accounting_attempts, int)
        or isinstance(value.maximum_accounting_attempts, bool)
        or value.maximum_accounting_attempts < 1
        or not isinstance(value.retry_interval_seconds, (int, float))
        or isinstance(value.retry_interval_seconds, bool)
        or value.retry_interval_seconds < 0
    ):
        raise ProductionSlurmTerminalObserverError("configuration is invalid")


def observe_production_slurm_terminal(
    *,
    configuration: ProductionSlurmTerminalObserverConfiguration,
    runner: SlurmCommandRunner,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    sleeper: Callable[[float], None],
) -> ProductionSlurmTerminalObserverResult:
    """Collect final state after allocation exit and publish one replayed package."""

    _validate_configuration(configuration)
    if not callable(runner) or not callable(clock) or not callable(sleeper):
        raise ProductionSlurmTerminalObserverError("observer dependency is invalid")
    scontrol_before = _executable(
        configuration.scontrol_path, configuration.scontrol_sha256, "scontrol"
    )
    sacct_before = _executable(
        configuration.sacct_path, configuration.sacct_sha256, "sacct"
    )
    handoff = verify_production_slurm_terminal_handoff(
        coordination_root=configuration.coordination_root,
        compatibility_manifest_path=configuration.compatibility_manifest_path,
        workload_observation_relative_path=(
            configuration.workload_observation_relative_path
        ),
        handoff_path=(
            configuration.coordination_root / configuration.handoff_relative_path
        ),
    )
    staging = configuration.destination.with_name(
        f"{configuration.destination.name}.partial"
    )
    staging.mkdir(mode=0o700)
    _copy_source_chain(configuration=configuration, staging=staging)
    for relative, payload in configuration.supplementary_artifacts:
        _write_once(staging / relative, payload)
    copied_root = staging / "source" / "coordination"
    copied_handoff = verify_production_slurm_terminal_handoff(
        coordination_root=copied_root,
        compatibility_manifest_path=staging / "source" / "compatibility-manifest.json",
        workload_observation_relative_path=(
            configuration.workload_observation_relative_path
        ),
        handoff_path=copied_root / configuration.handoff_relative_path,
    )
    if copied_handoff != handoff:
        raise ProductionSlurmTerminalObserverError("copied handoff chain disagrees")

    raw_live_job = _copy_live_snapshot(staging, "live-job")
    raw_live_step = _copy_live_snapshot(staging, "live-step")
    normalized_root = staging / "normalized"
    normalized_root.mkdir(mode=0o700)
    normalized_live_job = run_slurm_snapshot_normalization(
        root=normalized_root,
        normalization_id="live-job-normalized",
        source_snapshot_directory=raw_live_job,
        clock=clock,
    )
    normalized_live_step = run_slurm_snapshot_normalization(
        root=normalized_root,
        normalization_id="live-step-normalized",
        source_snapshot_directory=raw_live_step,
        clock=clock,
    )
    collector_configuration = SlurmSnapshotCollectorConfiguration(
        scontrol_path=configuration.scontrol_path,
        sacct_path=configuration.sacct_path,
        slurm_version=configuration.slurm_version,
        collector_host=configuration.collector_host,
        timeout_seconds=configuration.command_timeout_seconds,
    )
    attempts_raw = staging / "attempts" / "raw"
    attempts_normalized = staging / "attempts" / "normalized"
    attempts_raw.mkdir(mode=0o700, parents=True)
    attempts_normalized.mkdir(mode=0o700, parents=True)
    selected_raw: Path | None = None
    selected_normalized: Path | None = None
    attempt_count = 0
    for attempt_count in range(1, configuration.maximum_accounting_attempts + 1):
        snapshot_id = f"final-accounting-{attempt_count:06d}"
        selected_raw = collect_slurm_snapshot(
            root=attempts_raw,
            request=SlurmSnapshotRequest(
                snapshot_id=snapshot_id,
                run_id=handoff.run_id,
                kind=SlurmSnapshotKind.FINAL_ACCOUNTING,
                cluster_name=configuration.cluster_name,
                job_id=handoff.job_id,
            ),
            configuration=collector_configuration,
            runner=runner,
            clock=clock,
        )
        selected_normalized = run_slurm_snapshot_normalization(
            root=attempts_normalized,
            normalization_id=f"{snapshot_id}-normalized",
            source_snapshot_directory=selected_raw,
            clock=clock,
        )
        if _terminal_accounting(selected_normalized):
            break
        if attempt_count < configuration.maximum_accounting_attempts:
            sleeper(float(configuration.retry_interval_seconds))
    else:
        _write_once(
            staging / "failure.json",
            _canonical(
                {
                    "schema_version": PRODUCTION_SLURM_TERMINAL_OBSERVER_SCHEMA_V01,
                    "run_id": handoff.run_id,
                    "job_id": handoff.job_id,
                    "failure": "terminal-accounting-not-observed",
                    "accounting_attempts": attempt_count,
                }
            ),
        )
        raise ProductionSlurmTerminalObserverError(
            "terminal Slurm accounting was not observed"
        )
    assert selected_raw is not None and selected_normalized is not None

    final_raw_root = staging / "raw"
    final_job_raw = collect_slurm_snapshot(
        root=final_raw_root,
        request=SlurmSnapshotRequest(
            snapshot_id="final-job",
            run_id=handoff.run_id,
            kind=SlurmSnapshotKind.FINAL_JOB,
            cluster_name=configuration.cluster_name,
            job_id=handoff.job_id,
        ),
        configuration=collector_configuration,
        runner=runner,
        clock=clock,
    )
    final_job_normalized = run_slurm_snapshot_normalization(
        root=normalized_root,
        normalization_id="final-job-normalized",
        source_snapshot_directory=final_job_raw,
        clock=clock,
    )
    artifacts = load_slurm_reconciliation_artifacts(
        run_id=handoff.run_id,
        live_job_directories=(raw_live_job, normalized_live_job),
        live_step_directories=(raw_live_step, normalized_live_step),
        final_accounting_directories=(selected_raw, selected_normalized),
        final_job_directories=(final_job_raw, final_job_normalized),
    )
    reconciliations = staging / "reconciliations"
    reconciliations.mkdir(mode=0o700)
    reconciliation = run_slurm_reconciliation(
        root=reconciliations,
        reconciliation_id="slurm-terminal-reconciliation",
        artifacts=artifacts,
        explicit_step_component=handoff.step_id.split(".", 1)[1],
        clock=clock,
    )
    verified = verify_slurm_reconciliation(reconciliation)
    adapt_slurm_reconciliation(reconciliation, staging / "channel-outcome.json")
    scontrol_after = _stable(configuration.scontrol_path, "scontrol")
    if scontrol_after != scontrol_before:
        _reject_changed_terminal_source(
            staging=staging,
            handoff=handoff,
            source="scontrol",
            before=scontrol_before,
            after=scontrol_after,
        )
    sacct_after = _stable(configuration.sacct_path, "sacct")
    if sacct_after != sacct_before:
        _reject_changed_terminal_source(
            staging=staging,
            handoff=handoff,
            source="sacct",
            before=sacct_before,
            after=sacct_after,
        )
    provenance = {
        "schema_version": PRODUCTION_SLURM_TERMINAL_OBSERVER_SCHEMA_V01,
        "run_id": handoff.run_id,
        "job_id": handoff.job_id,
        "step_id": handoff.step_id,
        "handoff_sha256": _sha256(
            _stable(copied_root / configuration.handoff_relative_path, "handoff")
        ),
        "scontrol_sha256": configuration.scontrol_sha256,
        "sacct_sha256": configuration.sacct_sha256,
        "cluster_name": configuration.cluster_name,
        "workload_observation_relative_path": (
            configuration.workload_observation_relative_path
        ),
        "handoff_relative_path": configuration.handoff_relative_path,
        "accounting_attempts": attempt_count,
        "selected_accounting_raw": selected_raw.relative_to(staging).as_posix(),
        "selected_accounting_normalized": (
            selected_normalized.relative_to(staging).as_posix()
        ),
        "reconciliation": reconciliation.relative_to(staging).as_posix(),
        "reconciliation_disposition": verified.result.disposition.value,
    }
    _write_once(staging / "provenance.json", _canonical(provenance))
    manifest = _manifest(staging)
    _write_once(staging / "SHA256SUMS", manifest)
    expected = verify_production_slurm_terminal_observer_package(staging)
    os.rename(staging, configuration.destination)
    return ProductionSlurmTerminalObserverResult(
        directory=configuration.destination,
        run_id=handoff.run_id,
        job_id=handoff.job_id,
        accounting_attempts=attempt_count,
        reconciliation_disposition=expected.reconciliation_disposition,
        manifest_sha256=_sha256(manifest),
    )


def verify_production_slurm_terminal_observer_package(
    directory: Path,
) -> ProductionSlurmTerminalObserverResult:
    """Replay manifest, source chain, reconciliation, and common outcome."""

    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ProductionSlurmTerminalObserverError("observer package is unsafe")
    manifest = _stable(root / "SHA256SUMS", "SHA256SUMS")
    if manifest != _manifest(root):
        raise ProductionSlurmTerminalObserverError("package manifest disagrees")
    try:
        provenance = json.loads(_stable(root / "provenance.json", "provenance"))
        expected = {
            "schema_version",
            "run_id",
            "job_id",
            "step_id",
            "handoff_sha256",
            "scontrol_sha256",
            "sacct_sha256",
            "cluster_name",
            "workload_observation_relative_path",
            "handoff_relative_path",
            "accounting_attempts",
            "selected_accounting_raw",
            "selected_accounting_normalized",
            "reconciliation",
            "reconciliation_disposition",
        }
        if not isinstance(provenance, dict) or set(provenance) != expected:
            raise ValueError("field set")
        reconciliation = root / _relative(
            provenance["reconciliation"], "reconciliation"
        ).as_posix()
        verified = verify_slurm_reconciliation(reconciliation)
        copied_root = root / "source" / "coordination"
        handoff = verify_production_slurm_terminal_handoff(
            coordination_root=copied_root,
            compatibility_manifest_path=(
                root / "source" / "compatibility-manifest.json"
            ),
            workload_observation_relative_path=provenance[
                "workload_observation_relative_path"
            ],
            handoff_path=(
                copied_root / provenance["handoff_relative_path"]
            ),
        )
        if (
            handoff.run_id != provenance["run_id"]
            or handoff.job_id != provenance["job_id"]
            or handoff.step_id != provenance["step_id"]
            or _sha256(
                _stable(
                    copied_root / provenance["handoff_relative_path"],
                    "handoff",
                )
            )
            != provenance["handoff_sha256"]
        ):
            raise ValueError("handoff")
        artifacts = load_slurm_reconciliation_artifacts(
            run_id=provenance["run_id"],
            live_job_directories=(
                root / "raw" / "live-job",
                root / "normalized" / "live-job-normalized",
            ),
            live_step_directories=(
                root / "raw" / "live-step",
                root / "normalized" / "live-step-normalized",
            ),
            final_accounting_directories=(
                root / _relative(
                    provenance["selected_accounting_raw"], "accounting raw"
                ).as_posix(),
                root / _relative(
                    provenance["selected_accounting_normalized"],
                    "accounting normalized",
                ).as_posix(),
            ),
            final_job_directories=(
                root / "raw" / "final-job",
                root / "normalized" / "final-job-normalized",
            ),
        )
        replayed = reconcile_slurm_artifacts(
            artifacts,
            explicit_step_component=provenance["step_id"].split(".", 1)[1],
        )
        if (
            verified.result != replayed
            or verified.result.disposition.value
            != provenance["reconciliation_disposition"]
            or decode_sensor_channel_outcome(
                _stable(root / "channel-outcome.json", "channel outcome")
            )
            != verified.outcome
        ):
            raise ValueError("reconciliation")
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise ProductionSlurmTerminalObserverError(
            "observer package semantic replay failed"
        ) from exc
    return ProductionSlurmTerminalObserverResult(
        directory=root,
        run_id=provenance["run_id"],
        job_id=provenance["job_id"],
        accounting_attempts=provenance["accounting_attempts"],
        reconciliation_disposition=verified.result.disposition,
        manifest_sha256=_sha256(manifest),
    )
