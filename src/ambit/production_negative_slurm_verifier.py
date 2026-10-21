"""Semantic N01--N03 verification from retained production Slurm evidence."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_slurm_terminal_observer import (
    PRODUCTION_SLURM_TERMINAL_OBSERVER_SCHEMA_V01,
    ProductionSlurmTerminalObserverError,
    verify_production_slurm_terminal_observer_package,
)
from .schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptanceDisposition,
    NegativeAcceptanceOutcome,
    NegativeAcceptanceSource,
)
from .schemas.slurm_normalization_report import (
    SlurmNormalizationDisposition,
)
from .schemas.slurm_reconciliation import SlurmReconciliationDisposition
from .schemas.slurm_snapshot import (
    SlurmCommandStatus,
    SlurmPayloadDisposition,
    SlurmSnapshotKind,
)
from .storage.json_slurm_normalization import (
    read_slurm_normalization_report,
    read_slurm_normalized_snapshot,
)
from .storage.json_slurm_snapshot import read_slurm_snapshot_result


PRODUCTION_NEGATIVE_SLURM_EVIDENCE_SCHEMA_V01 = (
    "ambit.production-negative-slurm-evidence/v0.1"
)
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
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionNegativeSlurmVerifierError(ValueError):
    """Raised when retained Slurm evidence does not prove the requested cell."""


@dataclass(frozen=True)
class ProductionNegativeSlurmVerification:
    result: NegativeAcceptanceCellResult
    evidence_payload: bytes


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


def _regular(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionNegativeSlurmVerifierError(
            f"{field} is unavailable or unsafe"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeSlurmVerifierError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativeSlurmVerifierError(f"{field} changed while read")
    return payload


def _real_directory(path: Path, field: str) -> Path:
    value = Path(path)
    try:
        metadata = value.lstat()
    except OSError as exc:
        raise ProductionNegativeSlurmVerifierError(
            f"{field} is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativeSlurmVerifierError(f"{field} is unsafe")
    return value


def _tree_manifest(root: Path) -> bytes:
    lines: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionNegativeSlurmVerifierError(
                "Slurm evidence contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode):
            payload = _regular(path, relative, allow_empty=True)
            lines.append(f"{_sha256(payload)}  {relative}\n")
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionNegativeSlurmVerifierError(
                "Slurm evidence contains an unsafe entry"
            )
    return "".join(lines).encode("ascii")


def _terminal(observation) -> bool:
    return (
        observation.source_kind is SlurmSnapshotKind.FINAL_ACCOUNTING
        and observation.job is not None
        and bool(observation.job.native_states)
        and all(state in _TERMINAL_STATES for state in observation.job.native_states)
    )


def _attempt_names(count: int) -> tuple[tuple[str, ...], tuple[str, ...]]:
    raw = tuple(f"final-accounting-{index:06d}" for index in range(1, count + 1))
    normalized = tuple(f"{name}-normalized" for name in raw)
    return raw, normalized


def _directory_names(path: Path, field: str) -> tuple[str, ...]:
    root = _real_directory(path, field)
    try:
        return tuple(sorted(item.name for item in root.iterdir()))
    except OSError as exc:
        raise ProductionNegativeSlurmVerifierError(
            f"{field} cannot be enumerated"
        ) from exc


def _observer_provenance(root: Path) -> dict[str, object]:
    try:
        document = json.loads(_regular(root / "provenance.json", "provenance"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeSlurmVerifierError(
            "observer provenance is invalid"
        ) from exc
    if not isinstance(document, dict):
        raise ProductionNegativeSlurmVerifierError(
            "observer provenance is invalid"
        )
    return document


def _stable_read(path: Path, field: str, reader):
    payload = _regular(path, field)
    value = reader(path)
    if _regular(path, field) != payload:
        raise ProductionNegativeSlurmVerifierError(
            f"{field} changed while decoded"
        )
    return payload, value


def _result(
    *,
    cell: NegativeAcceptanceCell,
    source: NegativeAcceptanceSource,
    outcome: NegativeAcceptanceOutcome,
    verifier_sha256: str,
    receipt: dict[str, object],
) -> ProductionNegativeSlurmVerification:
    payload = _canonical(
        {
            "schema_version": PRODUCTION_NEGATIVE_SLURM_EVIDENCE_SCHEMA_V01,
            **receipt,
        }
    )
    return ProductionNegativeSlurmVerification(
        result=NegativeAcceptanceCellResult(
            cell=cell,
            source=source,
            observed_outcome=outcome,
            evidence_schema_version=(
                PRODUCTION_NEGATIVE_SLURM_EVIDENCE_SCHEMA_V01
            ),
            evidence_sha256=_sha256(payload),
            verifier_sha256=verifier_sha256,
            disposition=NegativeAcceptanceDisposition.PASSED,
            reason_code=None,
        ),
        evidence_payload=payload,
    )


def _verified_observer(directory: Path):
    root = _real_directory(directory, "observer package")
    try:
        verified = verify_production_slurm_terminal_observer_package(root)
    except (
        OSError,
        TypeError,
        ValueError,
        ProductionSlurmTerminalObserverError,
    ) as exc:
        raise ProductionNegativeSlurmVerifierError(
            "observer package replay failed"
        ) from exc
    provenance = _observer_provenance(root)
    count = provenance.get("accounting_attempts")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ProductionNegativeSlurmVerifierError(
            "observer accounting count is invalid"
        )
    raw_names, normalized_names = _attempt_names(count)
    if (
        _directory_names(root / "attempts" / "raw", "raw attempts") != raw_names
        or _directory_names(
            root / "attempts" / "normalized",
            "normalized attempts",
        )
        != normalized_names
    ):
        raise ProductionNegativeSlurmVerifierError(
            "observer attempt accounting is incomplete"
        )
    try:
        observations = tuple(
            _stable_read(
                root
                / "attempts"
                / "normalized"
                / name
                / "observation.json",
                f"{name} observation",
                read_slurm_normalized_snapshot,
            )[1]
            for name in normalized_names
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionNegativeSlurmVerifierError(
            "observer accounting observation is invalid"
        ) from exc
    if any(
        item.run_id != verified.run_id
        or item.source_kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
        for item in observations
    ):
        raise ProductionNegativeSlurmVerifierError(
            "observer attempt identity disagrees"
        )
    return root, verified, provenance, observations


def verify_delayed_terminal_accounting(
    *,
    directory: Path,
    source: NegativeAcceptanceSource,
    verifier_sha256: str,
) -> ProductionNegativeSlurmVerification:
    """Prove N01 from a replayed package with a nonterminal prefix."""

    root, verified, provenance, observations = _verified_observer(directory)
    count = len(observations)
    expected_selected = (
        f"attempts/normalized/final-accounting-{count:06d}-normalized"
    )
    if (
        count < 2
        or any(_terminal(item) for item in observations[:-1])
        or not _terminal(observations[-1])
        or provenance.get("selected_accounting_normalized") != expected_selected
    ):
        raise ProductionNegativeSlurmVerifierError(
            "delayed accounting evidence does not prove retry to terminal"
        )
    manifest = _regular(root / "SHA256SUMS", "observer manifest")
    return _result(
        cell=NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        source=source,
        outcome=NegativeAcceptanceOutcome.PUBLISHED_AFTER_TERMINAL_RETRY,
        verifier_sha256=verifier_sha256,
        receipt={
            "run_id": verified.run_id,
            "job_id": verified.job_id,
            "accounting_attempts": count,
            "attempt_observation_sha256": [
                _sha256(
                    _regular(
                        root
                        / "attempts"
                        / "normalized"
                        / f"final-accounting-{index:06d}-normalized"
                        / "observation.json",
                        f"attempt {index} observation",
                    )
                )
                for index in range(1, count + 1)
            ],
            "source_manifest_sha256": _sha256(manifest),
            "final_job_empty": None,
        },
    )


def _validate_partial_attempt(
    *,
    raw: Path,
    normalized: Path,
    run_id: str,
    job_id: int,
    index: int,
):
    snapshot_name = f"final-accounting-{index:06d}"
    try:
        sidecar_payload, sidecar = _stable_read(
            raw / "snapshot.json",
            "snapshot sidecar",
            read_slurm_snapshot_result,
        )
        stdout = _regular(raw / "stdout.json", "snapshot stdout", allow_empty=True)
        stderr = _regular(raw / "stderr.txt", "snapshot stderr", allow_empty=True)
        _, report = _stable_read(
            normalized / "normalization-report.json",
            "normalization report",
            read_slurm_normalization_report,
        )
        observation_payload, observation = _stable_read(
            normalized / "observation.json",
            "normalized observation",
            read_slurm_normalized_snapshot,
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionNegativeSlurmVerifierError(
            f"accounting attempt {index} is invalid"
        ) from exc
    if (
        _directory_names(raw, "raw attempt")
        != ("snapshot.json", "stderr.txt", "stdout.json")
        or _directory_names(normalized, "normalized attempt")
        != ("normalization-report.json", "observation.json")
        or sidecar.snapshot_id != snapshot_name
        or sidecar.run_id != run_id
        or sidecar.job_id != job_id
        or sidecar.kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
        or sidecar.stdout_relative_path != "stdout.json"
        or sidecar.stderr_relative_path != "stderr.txt"
        or _sha256(stdout) != sidecar.stdout_sha256
        or len(stdout) != sidecar.stdout_size_bytes
        or _sha256(stderr) != sidecar.stderr_sha256
        or len(stderr) != sidecar.stderr_size_bytes
        or report.normalization_id != f"{snapshot_name}-normalized"
        or report.run_id != run_id
        or report.source_snapshot_id != snapshot_name
        or report.source_kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
        or report.source_snapshot_sidecar_sha256 != _sha256(sidecar_payload)
        or report.declared_stdout_sha256 != sidecar.stdout_sha256
        or report.observed_stdout_sha256 != _sha256(stdout)
        or report.disposition is not SlurmNormalizationDisposition.NORMALIZED
        or report.observation_sha256 != _sha256(observation_payload)
        or report.observation_size_bytes != len(observation_payload)
        or observation.snapshot_id != snapshot_name
        or observation.run_id != run_id
        or observation.source_kind is not SlurmSnapshotKind.FINAL_ACCOUNTING
        or observation.source_stdout_sha256 != sidecar.stdout_sha256
        or _terminal(observation)
    ):
        raise ProductionNegativeSlurmVerifierError(
            f"accounting attempt {index} disagrees"
        )
    return _sha256(observation_payload)


def verify_exhausted_terminal_accounting(
    *,
    directory: Path,
    source: NegativeAcceptanceSource,
    verifier_sha256: str,
) -> ProductionNegativeSlurmVerification:
    """Prove N02 from a retained failure partial and every nonterminal attempt."""

    root = _real_directory(directory, "observer partial")
    if not root.name.endswith(".partial"):
        raise ProductionNegativeSlurmVerifierError(
            "exhausted accounting evidence must remain partial"
        )
    try:
        failure_payload = _regular(root / "failure.json", "failure record")
        failure = json.loads(failure_payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeSlurmVerifierError(
            "failure record is invalid"
        ) from exc
    fields = {
        "schema_version",
        "run_id",
        "job_id",
        "failure",
        "accounting_attempts",
    }
    if (
        not isinstance(failure, dict)
        or set(failure) != fields
        or _canonical(failure) != failure_payload
        or failure["schema_version"]
        != PRODUCTION_SLURM_TERMINAL_OBSERVER_SCHEMA_V01
        or failure["failure"] != "terminal-accounting-not-observed"
        or not isinstance(failure["run_id"], str)
        or not failure["run_id"]
        or not isinstance(failure["job_id"], int)
        or isinstance(failure["job_id"], bool)
        or failure["job_id"] < 1
        or not isinstance(failure["accounting_attempts"], int)
        or isinstance(failure["accounting_attempts"], bool)
        or failure["accounting_attempts"] < 1
    ):
        raise ProductionNegativeSlurmVerifierError(
            "failure record does not prove accounting exhaustion"
        )
    count = failure["accounting_attempts"]
    raw_names, normalized_names = _attempt_names(count)
    raw_root = root / "attempts" / "raw"
    normalized_root = root / "attempts" / "normalized"
    if (
        _directory_names(raw_root, "raw attempts") != raw_names
        or _directory_names(normalized_root, "normalized attempts")
        != normalized_names
    ):
        raise ProductionNegativeSlurmVerifierError(
            "exhausted accounting attempts are incomplete"
        )
    observation_digests = tuple(
        _validate_partial_attempt(
            raw=raw_root / raw_names[index - 1],
            normalized=normalized_root / normalized_names[index - 1],
            run_id=failure["run_id"],
            job_id=failure["job_id"],
            index=index,
        )
        for index in range(1, count + 1)
    )
    source_manifest = _tree_manifest(root)
    return _result(
        cell=NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        source=source,
        outcome=(
            NegativeAcceptanceOutcome.PARTIAL_TERMINAL_ACCOUNTING_NOT_OBSERVED
        ),
        verifier_sha256=verifier_sha256,
        receipt={
            "run_id": failure["run_id"],
            "job_id": failure["job_id"],
            "accounting_attempts": count,
            "attempt_observation_sha256": list(observation_digests),
            "source_manifest_sha256": _sha256(source_manifest),
            "final_job_empty": None,
        },
    )


def verify_verified_empty_final_job(
    *,
    directory: Path,
    source: NegativeAcceptanceSource,
    verifier_sha256: str,
) -> ProductionNegativeSlurmVerification:
    """Prove N03 from a consistent package whose final controller job is absent."""

    root, verified, _, observations = _verified_observer(directory)
    final_raw = root / "raw" / "final-job"
    final_normalized = root / "normalized" / "final-job-normalized"
    try:
        final_sidecar_payload, final_sidecar = _stable_read(
            final_raw / "snapshot.json",
            "final job snapshot sidecar",
            read_slurm_snapshot_result,
        )
        final_report_payload, final_report = _stable_read(
            final_normalized / "normalization-report.json",
            "final job normalization report",
            read_slurm_normalization_report,
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionNegativeSlurmVerifierError(
            "final job absence evidence is invalid"
        ) from exc
    observation_path = final_normalized / "observation.json"
    if (
        verified.reconciliation_disposition
        is not SlurmReconciliationDisposition.CONSISTENT
        or final_sidecar.run_id != verified.run_id
        or final_sidecar.kind is not SlurmSnapshotKind.FINAL_JOB
        or final_sidecar.command_status is not SlurmCommandStatus.SUCCEEDED
        or final_sidecar.payload_disposition is not SlurmPayloadDisposition.EMPTY
        or final_sidecar.record_count != 0
        or final_sidecar.match_count != 0
        or final_report.run_id != verified.run_id
        or final_report.source_kind is not SlurmSnapshotKind.FINAL_JOB
        or final_report.source_snapshot_id != final_sidecar.snapshot_id
        or final_report.source_snapshot_sidecar_sha256
        != _sha256(final_sidecar_payload)
        or final_report.disposition is not SlurmNormalizationDisposition.REJECTED
        or final_report.failure_code != "snapshot-not-matched"
        or final_report.observation_relative_path is not None
        or final_report.observation_sha256 is not None
        or final_report.observation_size_bytes is not None
        or observation_path.exists()
        or observation_path.is_symlink()
        or not _terminal(observations[-1])
    ):
        raise ProductionNegativeSlurmVerifierError(
            "final job is not verified empty after terminal accounting"
        )
    manifest = _regular(root / "SHA256SUMS", "observer manifest")
    return _result(
        cell=NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        source=source,
        outcome=NegativeAcceptanceOutcome.CONSISTENT_WITH_EMPTY_FINAL_JOB,
        verifier_sha256=verifier_sha256,
        receipt={
            "run_id": verified.run_id,
            "job_id": verified.job_id,
            "accounting_attempts": len(observations),
            "attempt_observation_sha256": [
                _sha256(
                    _regular(
                        root
                        / "attempts"
                        / "normalized"
                        / f"final-accounting-{index:06d}-normalized"
                        / "observation.json",
                        f"attempt {index} observation",
                    )
                )
                for index in range(1, len(observations) + 1)
            ],
            "source_manifest_sha256": _sha256(manifest),
            "final_job_empty": True,
            "final_job_snapshot_sidecar_sha256": _sha256(
                final_sidecar_payload
            ),
            "final_job_normalization_report_sha256": _sha256(
                final_report_payload
            ),
        },
    )


def verify_terminal_source_substitution(
    *,
    directory: Path,
    source: NegativeAcceptanceSource,
    verifier_sha256: str,
) -> ProductionNegativeSlurmVerification:
    """Prove N04 from retained unequal terminal-source byte versions."""

    root = _real_directory(directory, "observer partial")
    if not root.name.endswith(".partial"):
        raise ProductionNegativeSlurmVerifierError(
            "terminal source substitution evidence must remain partial"
        )
    try:
        failure_payload = _regular(root / "failure.json", "failure record")
        failure = json.loads(failure_payload)
        before = _regular(
            root / "failure-source-before.bin",
            "source before substitution",
        )
        after = _regular(
            root / "failure-source-after.bin",
            "source after substitution",
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeSlurmVerifierError(
            "source substitution failure evidence is invalid"
        ) from exc
    fields = {
        "schema_version",
        "run_id",
        "job_id",
        "failure",
        "source",
        "expected_sha256",
        "observed_sha256",
    }
    if (
        not isinstance(failure, dict)
        or set(failure) != fields
        or _canonical(failure) != failure_payload
        or failure["schema_version"]
        != PRODUCTION_SLURM_TERMINAL_OBSERVER_SCHEMA_V01
        or failure["failure"] != "terminal-source-changed"
        or failure["source"] not in {"sacct", "scontrol"}
        or not isinstance(failure["run_id"], str)
        or not failure["run_id"]
        or not isinstance(failure["job_id"], int)
        or isinstance(failure["job_id"], bool)
        or failure["job_id"] < 1
        or failure["expected_sha256"] != _sha256(before)
        or failure["observed_sha256"] != _sha256(after)
        or before == after
        or (root / "SHA256SUMS").exists()
        or (root / "SHA256SUMS").is_symlink()
    ):
        raise ProductionNegativeSlurmVerifierError(
            "source substitution is not proven by exact unequal bytes"
        )
    source_manifest = _tree_manifest(root)
    return _result(
        cell=NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
        source=source,
        outcome=NegativeAcceptanceOutcome.CREATION_REJECTED_SOURCE_CHANGED,
        verifier_sha256=verifier_sha256,
        receipt={
            "run_id": failure["run_id"],
            "job_id": failure["job_id"],
            "changed_source": failure["source"],
            "expected_sha256": failure["expected_sha256"],
            "observed_sha256": failure["observed_sha256"],
            "source_manifest_sha256": _sha256(source_manifest),
        },
    )
