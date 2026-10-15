"""Fail-closed handoff to an external post-allocation Slurm observer."""

from __future__ import annotations

import hashlib
import os
import stat
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .production_workload_barrier import validate_production_workload_release
from .schemas.production_channel_precondition import (
    ProductionChannelPreconditionKind,
)
from .schemas.production_slurm_terminal import ProductionSlurmTerminalHandoff
from .schemas.sensor_bundle import SensorChannel
from .storage.json_compatibility_manifest import decode_compatibility_manifest
from .storage.json_production_channel_precondition import (
    decode_production_channel_precondition_receipt,
    production_channel_precondition_receipt_sha256,
)
from .storage.json_production_slurm_terminal import (
    decode_production_slurm_terminal_handoff,
    write_production_slurm_terminal_handoff,
)
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
    decode_production_workload_release,
    encode_production_workload_release,
)
from .storage.json_production_workload_execution import (
    decode_production_workload_execution_observation,
)


_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionSlurmTerminalHandoffError(ValueError):
    """Raised when an external terminal observer cannot be safely authorized."""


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
        raise ProductionSlurmTerminalHandoffError(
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
        raise ProductionSlurmTerminalHandoffError(f"{field} changed while read")
    return payload


def _relative(root: Path, relative: str, field: str) -> bytes:
    parsed = PurePosixPath(relative) if isinstance(relative, str) else None
    if (
        parsed is None
        or parsed.is_absolute()
        or not parsed.parts
        or ".." in parsed.parts
        or parsed.as_posix() != relative
    ):
        raise ProductionSlurmTerminalHandoffError(f"{field} path is invalid")
    current = root
    try:
        for part in parsed.parts[:-1]:
            current /= part
            metadata = current.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise OSError("unsafe")
    except OSError as exc:
        raise ProductionSlurmTerminalHandoffError(
            f"{field} path is unavailable or unsafe"
        ) from exc
    return _stable(root.joinpath(*parsed.parts), field, allow_empty=True)


def _derive_production_slurm_terminal_handoff(
    *,
    coordination_root: Path,
    compatibility_manifest_path: Path,
    workload_observation_relative_path: str,
    created_at_utc: datetime,
) -> ProductionSlurmTerminalHandoff:
    """Derive the exact handoff authorized by immutable source evidence."""

    root = Path(coordination_root)
    try:
        root_metadata = root.lstat()
    except OSError as exc:
        raise ProductionSlurmTerminalHandoffError(
            "coordination root is unavailable"
        ) from exc
    if (
        not root.is_absolute()
        or stat.S_ISLNK(root_metadata.st_mode)
        or not stat.S_ISDIR(root_metadata.st_mode)
        or stat.S_IMODE(root_metadata.st_mode) != 0o700
    ):
        raise ProductionSlurmTerminalHandoffError("coordination root is invalid")
    ready_payload = _stable(root / "workload-ready.json", "workload ready")
    release_payload = _stable(root / "workload-release.json", "workload release")
    receipt_payload = _stable(
        root / "preconditions" / "slurm.json",
        "Slurm precondition",
    )
    compatibility_payload = _stable(
        Path(compatibility_manifest_path),
        "compatibility manifest",
    )
    workload_payload = _relative(
        root,
        workload_observation_relative_path,
        "workload execution",
    )
    try:
        ready = decode_production_workload_ready(ready_payload)
        release = decode_production_workload_release(release_payload)
        receipt = decode_production_channel_precondition_receipt(receipt_payload)
        compatibility = decode_compatibility_manifest(compatibility_payload)
        workload = decode_production_workload_execution_observation(workload_payload)
        validate_production_workload_release(ready, release)
    except (TypeError, ValueError) as exc:
        raise ProductionSlurmTerminalHandoffError(
            "Slurm terminal handoff source is invalid"
        ) from exc
    release_sha256 = hashlib.sha256(
        encode_production_workload_release(release)
    ).hexdigest()
    admitted = compatibility.channel_by_name[SensorChannel.SLURM]
    released_precondition = next(
        item
        for item in release.channel_preconditions
        if item.channel is SensorChannel.SLURM
    )
    if (
        receipt.channel is not SensorChannel.SLURM
        or receipt.kind
        is not ProductionChannelPreconditionKind.SCHEDULER_STEP_OBSERVED
        or receipt.run_id != release.run_id
        or receipt.subject_sha256 != release.subject_sha256
        or receipt.compatibility_epoch_id != release.compatibility_epoch_id
        or receipt.compatibility_manifest_sha256
        != release.compatibility_manifest_sha256
        or receipt.channel_implementation_sha256 != admitted.implementation_sha256
        or receipt.channel_configuration_sha256 != admitted.configuration_sha256
        or receipt.qualification_evidence_sha256
        != admitted.qualification_evidence_sha256
        or production_channel_precondition_receipt_sha256(receipt)
        != released_precondition.evidence_sha256
        or hashlib.sha256(compatibility_payload).hexdigest()
        != release.compatibility_manifest_sha256
        or workload.run_id != release.run_id
        or workload.workload_release_sha256 != release_sha256
    ):
        raise ProductionSlurmTerminalHandoffError(
            "Slurm terminal handoff source chain disagrees"
        )
    for artifact in receipt.artifacts:
        payload = _relative(root, artifact.relative_path, artifact.artifact_id)
        if (
            len(payload) != artifact.size_bytes
            or hashlib.sha256(payload).hexdigest() != artifact.sha256
        ):
            raise ProductionSlurmTerminalHandoffError(
                "Slurm precondition artifact disagrees"
            )
    if (
        not isinstance(created_at_utc, datetime)
        or created_at_utc.tzinfo is None
        or created_at_utc.utcoffset()
        != timezone.utc.utcoffset(created_at_utc)
        or created_at_utc < workload.observed_at_utc
    ):
        raise ProductionSlurmTerminalHandoffError("handoff time is invalid")
    return ProductionSlurmTerminalHandoff(
        run_id=release.run_id,
        created_at_utc=created_at_utc,
        job_id=ready.subject.job_id,
        step_id=ready.subject.step_id,
        subject_sha256=release.subject_sha256,
        workload_release_sha256=release_sha256,
        workload_execution_sha256=hashlib.sha256(workload_payload).hexdigest(),
        slurm_precondition_sha256=hashlib.sha256(receipt_payload).hexdigest(),
        compatibility_manifest_sha256=release.compatibility_manifest_sha256,
    )


def materialize_production_slurm_terminal_handoff(
    *,
    coordination_root: Path,
    compatibility_manifest_path: Path,
    workload_observation_relative_path: str,
    destination: Path,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> ProductionSlurmTerminalHandoff:
    """Authorize post-job collection without claiming in-job Slurm finality."""

    if not callable(clock):
        raise ProductionSlurmTerminalHandoffError("clock is invalid")
    handoff = _derive_production_slurm_terminal_handoff(
        coordination_root=coordination_root,
        compatibility_manifest_path=compatibility_manifest_path,
        workload_observation_relative_path=workload_observation_relative_path,
        created_at_utc=clock(),
    )
    write_production_slurm_terminal_handoff(Path(destination), handoff)
    return handoff


def verify_production_slurm_terminal_handoff(
    *,
    coordination_root: Path,
    compatibility_manifest_path: Path,
    workload_observation_relative_path: str,
    handoff_path: Path,
) -> ProductionSlurmTerminalHandoff:
    """Independently replay and verify an existing handoff without writing."""

    try:
        observed = decode_production_slurm_terminal_handoff(
            _stable(Path(handoff_path), "Slurm terminal handoff")
        )
    except (OSError, ValueError) as exc:
        raise ProductionSlurmTerminalHandoffError(
            "Slurm terminal handoff is unavailable or invalid"
        ) from exc
    expected = _derive_production_slurm_terminal_handoff(
        coordination_root=coordination_root,
        compatibility_manifest_path=compatibility_manifest_path,
        workload_observation_relative_path=workload_observation_relative_path,
        created_at_utc=observed.created_at_utc,
    )
    if observed != expected:
        raise ProductionSlurmTerminalHandoffError(
            "Slurm terminal handoff disagrees with its source chain"
        )
    return observed
