"""Independent semantic replay of one completed native N05 source."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .production_negative_cancellation_linux import (
    PRODUCTION_NEGATIVE_CANCELLATION_CLEANUP_SCHEMA_V01,
    PRODUCTION_NEGATIVE_CANCELLATION_COMMAND_SCHEMA_V01,
    PRODUCTION_NEGATIVE_CANCELLATION_CONTROLLER_TRANSITION_SCHEMA_V01,
)
from .schemas.production_negative_cancellation import (
    ProductionNegativeCancellationEvidence,
)
from .schemas.slurm_normalization_report import SlurmNormalizationDisposition
from .schemas.slurm_snapshot import SlurmSnapshotKind
from .storage.json_production_negative_cancellation import (
    decode_production_negative_cancellation_evidence,
)
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
)
from .storage.json_slurm_normalization import (
    read_slurm_normalization_report,
    read_slurm_normalized_snapshot,
)
from .storage.json_slurm_snapshot import read_slurm_snapshot_result


_ROOT_NAMES = {
    "cleanup.json",
    "controller-cgroup-transition.json",
    "negative-cell-evidence.json",
    "scancel.bin",
    "scancel.json",
    "scancel.stderr",
    "scancel.stdout",
    "terminal-accounting",
    "workload-ready.json",
}
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionNegativeCancellationVerifierError(ValueError):
    """Raised when retained N05 evidence cannot prove the required outcome."""


@dataclass(frozen=True)
class VerifiedProductionNegativeCancellation:
    directory: Path
    evidence: ProductionNegativeCancellationEvidence
    accounting_attempts: int
    source_manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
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
        raise ProductionNegativeCancellationVerifierError(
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
        raise ProductionNegativeCancellationVerifierError(
            f"{field} changed while read"
        )
    return payload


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


def _cgroup(value: object) -> bool:
    if not isinstance(value, str):
        return False
    path = PurePosixPath(value)
    return (
        path.is_absolute()
        and path.as_posix() == value
        and ".." not in path.parts
    )


def _document(path: Path, fields: set[str], field: str) -> dict[str, object]:
    payload = _regular(path, field)
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeCancellationVerifierError(
            f"{field} is invalid"
        ) from exc
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or _canonical(value) != payload
    ):
        raise ProductionNegativeCancellationVerifierError(
            f"{field} is invalid or noncanonical"
        )
    return value


def _tree_manifest(root: Path) -> bytes:
    lines: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionNegativeCancellationVerifierError(
                "cancellation source contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode):
            payload = _regular(path, relative, allow_empty=True)
            lines.append(f"{_sha256(payload)}  ./{relative}\n")
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionNegativeCancellationVerifierError(
                "cancellation source contains an unsafe entry"
            )
    return "".join(lines).encode("ascii")


def verify_production_negative_cancellation_source(
    directory: Path,
) -> VerifiedProductionNegativeCancellation:
    """Replay cleanup, command, readiness, and every accounting attempt."""

    root = Path(directory)
    try:
        metadata = root.lstat()
        names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise ProductionNegativeCancellationVerifierError(
            "cancellation source is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or names != _ROOT_NAMES
    ):
        raise ProductionNegativeCancellationVerifierError(
            "cancellation source root disagrees"
        )
    evidence_payload = _regular(
        root / "negative-cell-evidence.json", "cancellation evidence"
    )
    try:
        evidence = decode_production_negative_cancellation_evidence(
            evidence_payload
        )
        ready_payload = _regular(root / "workload-ready.json", "workload ready")
        ready = decode_production_workload_ready(ready_payload)
    except ValueError as exc:
        raise ProductionNegativeCancellationVerifierError(
            "cancellation identity source is invalid"
        ) from exc
    if (
        ready.run_id != evidence.run_id
        or ready.subject.job_id != evidence.job_id
        or ready.subject.step_id != evidence.step_id
        or _sha256(ready_payload) != evidence.workload_ready_sha256
        or _sha256(_regular(root / "scancel.bin", "scancel implementation"))
        != evidence.scancel_sha256
    ):
        raise ProductionNegativeCancellationVerifierError(
            "cancellation identity source disagrees"
        )
    cleanup = _document(
        root / "cleanup.json",
        {
            "schema_version",
            "run_id",
            "job_id",
            "step_id",
            "reason",
            "owner_order",
            "stopped_owners",
            "already_inactive_owners",
            "failed_owners",
            "trusted_release_absent",
            "barrier_release_absent",
        },
        "cleanup record",
    )
    if cleanup != {
        "schema_version": PRODUCTION_NEGATIVE_CANCELLATION_CLEANUP_SCHEMA_V01,
        "run_id": evidence.run_id,
        "job_id": evidence.job_id,
        "step_id": evidence.step_id,
        "reason": evidence.cleanup_reason,
        "owner_order": list(evidence.owner_order),
        "stopped_owners": list(evidence.stopped_owners),
        "already_inactive_owners": list(evidence.already_inactive_owners),
        "failed_owners": list(evidence.failed_owners),
        "trusted_release_absent": True,
        "barrier_release_absent": True,
    }:
        raise ProductionNegativeCancellationVerifierError(
            "cleanup record disagrees"
        )
    transition = _document(
        root / "controller-cgroup-transition.json",
        {
            "schema_version",
            "run_id",
            "job_id",
            "step_id",
            "boot_id",
            "controller_pid",
            "controller_process_start_ticks",
            "source_cgroup_path",
            "joined_cgroup_path",
            "cancellation_cgroup_path",
        },
        "controller cgroup transition",
    )
    if (
        transition.get("schema_version")
        != PRODUCTION_NEGATIVE_CANCELLATION_CONTROLLER_TRANSITION_SCHEMA_V01
        or transition.get("run_id") != evidence.run_id
        or transition.get("job_id") != evidence.job_id
        or transition.get("step_id") != evidence.step_id
        or transition.get("boot_id") != ready.subject.boot_id
        or not isinstance(transition.get("controller_pid"), int)
        or isinstance(transition.get("controller_pid"), bool)
        or transition["controller_pid"] < 1
        or not isinstance(
            transition.get("controller_process_start_ticks"), int
        )
        or isinstance(
            transition.get("controller_process_start_ticks"), bool
        )
        or transition["controller_process_start_ticks"] < 1
        or transition.get("joined_cgroup_path")
        != ready.subject.cgroup_path
        or not _cgroup(transition.get("source_cgroup_path"))
        or not _cgroup(transition.get("joined_cgroup_path"))
        or not _cgroup(transition.get("cancellation_cgroup_path"))
        or transition.get("source_cgroup_path")
        != transition.get("cancellation_cgroup_path")
        or transition.get("source_cgroup_path")
        == transition.get("joined_cgroup_path")
    ):
        raise ProductionNegativeCancellationVerifierError(
            "controller cgroup transition disagrees"
        )
    stdout = _regular(root / "scancel.stdout", "scancel stdout", allow_empty=True)
    stderr = _regular(root / "scancel.stderr", "scancel stderr", allow_empty=True)
    command = _document(
        root / "scancel.json",
        {
            "schema_version",
            "argv",
            "exit_code",
            "stdout_sha256",
            "stdout_size_bytes",
            "stderr_sha256",
            "stderr_size_bytes",
        },
        "scancel record",
    )
    if command != {
        "schema_version": PRODUCTION_NEGATIVE_CANCELLATION_COMMAND_SCHEMA_V01,
        "argv": list(evidence.scancel_argv),
        "exit_code": evidence.scancel_exit_code,
        "stdout_sha256": _sha256(stdout),
        "stdout_size_bytes": len(stdout),
        "stderr_sha256": _sha256(stderr),
        "stderr_size_bytes": len(stderr),
    }:
        raise ProductionNegativeCancellationVerifierError(
            "scancel record disagrees"
        )
    accounting = root / "terminal-accounting"
    raw_root = accounting / "raw"
    normalized_root = accounting / "normalized"
    try:
        raw_names = sorted(item.name for item in raw_root.iterdir())
        normalized_names = sorted(item.name for item in normalized_root.iterdir())
    except OSError as exc:
        raise ProductionNegativeCancellationVerifierError(
            "accounting attempts are unavailable"
        ) from exc
    expected_raw = [
        f"final-accounting-{index:06d}"
        for index in range(1, len(raw_names) + 1)
    ]
    expected_normalized = [f"{item}-normalized" for item in expected_raw]
    if (
        not raw_names
        or raw_names != expected_raw
        or normalized_names != expected_normalized
    ):
        raise ProductionNegativeCancellationVerifierError(
            "accounting attempt sequence disagrees"
        )
    selected_payload: bytes | None = None
    for index, raw_name in enumerate(expected_raw):
        raw = raw_root / raw_name
        normalized = normalized_root / expected_normalized[index]
        if {item.name for item in raw.iterdir()} != {
            "snapshot.json",
            "stdout.json",
            "stderr.txt",
        }:
            raise ProductionNegativeCancellationVerifierError(
                "raw accounting attempt members disagree"
            )
        sidecar_payload = _regular(raw / "snapshot.json", f"{raw_name} sidecar")
        sidecar = read_slurm_snapshot_result(raw / "snapshot.json")
        stdout_payload = _regular(
            raw / "stdout.json", f"{raw_name} stdout", allow_empty=True
        )
        stderr_payload = _regular(
            raw / "stderr.txt", f"{raw_name} stderr", allow_empty=True
        )
        report = read_slurm_normalization_report(
            normalized / "normalization-report.json"
        )
        if (
            sidecar.run_id != evidence.run_id
            or sidecar.kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
            or sidecar.cluster_name != ready.subject.cluster_name
            or sidecar.job_id != evidence.job_id
            or sidecar.command_argv[1:]
            != ("--json", "-j", str(evidence.job_id))
            or sidecar.stdout_sha256 != _sha256(stdout_payload)
            or sidecar.stdout_size_bytes != len(stdout_payload)
            or sidecar.stderr_sha256 != _sha256(stderr_payload)
            or sidecar.stderr_size_bytes != len(stderr_payload)
            or report.run_id != evidence.run_id
            or report.source_snapshot_id != sidecar.snapshot_id
            or report.source_kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
            or report.source_snapshot_sidecar_sha256 != _sha256(sidecar_payload)
            or report.declared_stdout_sha256 != sidecar.stdout_sha256
            or report.observed_stdout_sha256 != sidecar.stdout_sha256
        ):
            raise ProductionNegativeCancellationVerifierError(
                "accounting attempt binding disagrees"
            )
        observation_path = normalized / "observation.json"
        if report.disposition is SlurmNormalizationDisposition.REJECTED:
            if {item.name for item in normalized.iterdir()} != {
                "normalization-report.json"
            }:
                raise ProductionNegativeCancellationVerifierError(
                    "rejected accounting attempt members disagree"
                )
            if observation_path.exists() or observation_path.is_symlink():
                raise ProductionNegativeCancellationVerifierError(
                    "rejected accounting attempt has an observation"
                )
            continue
        if {item.name for item in normalized.iterdir()} != {
            "normalization-report.json",
            "observation.json",
        }:
            raise ProductionNegativeCancellationVerifierError(
                "normalized accounting attempt members disagree"
            )
        observation_payload = _regular(
            observation_path, f"{raw_name} observation"
        )
        observation = read_slurm_normalized_snapshot(observation_path)
        if (
            report.observation_sha256 != _sha256(observation_payload)
            or report.observation_size_bytes != len(observation_payload)
            or observation.run_id != evidence.run_id
            or observation.source_kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
            or observation.source_stdout_sha256 != sidecar.stdout_sha256
            or observation.job is None
            or observation.job.identity.locator.cluster_name
            != ready.subject.cluster_name
            or observation.job.identity.locator.job_id != evidence.job_id
        ):
            raise ProductionNegativeCancellationVerifierError(
                "normalized accounting attempt disagrees"
            )
        if observation.job.native_states == ("CANCELLED",):
            if index != len(expected_raw) - 1 or selected_payload is not None:
                raise ProductionNegativeCancellationVerifierError(
                    "cancelled accounting was not the terminal attempt"
                )
            selected_payload = observation_payload
    if (
        selected_payload is None
        or _sha256(selected_payload) != evidence.terminal_accounting_sha256
    ):
        raise ProductionNegativeCancellationVerifierError(
            "terminal cancelled accounting disagrees"
        )
    return VerifiedProductionNegativeCancellation(
        directory=root,
        evidence=evidence,
        accounting_attempts=len(expected_raw),
        source_manifest_sha256=_sha256(_tree_manifest(root)),
    )
