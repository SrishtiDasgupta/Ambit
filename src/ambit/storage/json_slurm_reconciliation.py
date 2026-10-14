"""Strict canonical JSON codecs for Slurm reconciliation artifacts."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping, TypeVar

from ..schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
)
from ..schemas.slurm_reconciliation import (
    SLURM_RECONCILIATION_SCHEMA_V01,
    SlurmFinalJobEvidenceKind,
    SlurmReconciliationDisposition,
    SlurmReconciliationIssueCode,
    SlurmReconciliationResult,
)
from ..schemas.slurm_reconciliation_artifacts import (
    SlurmReconciliationArtifactReference,
)
from ..schemas.slurm_reconciliation_run_report import (
    SLURM_RECONCILIATION_RUN_REPORT_SCHEMA_V01,
    SlurmReconciliationRunReport,
)
from ..schemas.slurm_snapshot import SlurmSnapshotKind


class SlurmReconciliationDecodeError(ValueError):
    """Raised when persisted reconciliation JSON violates its exact schema."""


T = TypeVar("T")


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise SlurmReconciliationDecodeError(
            f"{name} contains missing or unknown fields"
        )
    return value


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise SlurmReconciliationDecodeError(f"{field} must be canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise SlurmReconciliationDecodeError(f"invalid {field}") from exc
    if _timestamp(parsed) != value:
        raise SlurmReconciliationDecodeError(f"non-canonical {field}")
    return parsed


def _write(path: Path, value: Mapping[str, Any]) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = _encode(value)
    descriptor = os.open(
        destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def _encode(value: Mapping[str, Any]) -> bytes:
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


def _decode(payload: bytes, decoder: Callable[[object], T]) -> T:
    try:
        value = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SlurmReconciliationDecodeError("invalid reconciliation JSON") from exc
    result = decoder(value)
    if _encode(value) != payload:
        raise SlurmReconciliationDecodeError(
            "reconciliation JSON is not canonical"
        )
    return result


def _read(path: Path, decoder: Callable[[object], T]) -> T:
    return _decode(Path(path).read_bytes(), decoder)


def _exit_data(value: SlurmExitObservation | None) -> object:
    if value is None:
        return None
    return {
        "native_statuses": list(value.native_statuses),
        "return_code": value.return_code,
        "signal_id": value.signal_id,
        "signal_name": value.signal_name,
    }


def _exit(value: object) -> SlurmExitObservation | None:
    if value is None:
        return None
    item = _exact(
        value,
        {"native_statuses", "return_code", "signal_id", "signal_name"},
        "exit observation",
    )
    statuses = item["native_statuses"]
    if not isinstance(statuses, list):
        raise SlurmReconciliationDecodeError("native_statuses must be an array")
    return SlurmExitObservation(
        tuple(statuses),
        item["return_code"],
        item["signal_id"],
        item["signal_name"],
    )


_RESULT_FIELDS = {
    "schema_version",
    "run_id",
    "disposition",
    "job_identity",
    "explicit_step_id",
    "node_names",
    "authoritative_job_exit",
    "authoritative_step_exit",
    "final_job_evidence",
    "source_snapshot_ids",
    "issue_codes",
}


def _result_data(value: SlurmReconciliationResult) -> dict[str, Any]:
    identity = value.job_identity
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "disposition": value.disposition.value,
        "job_identity": (
            {
                "cluster_name": identity.locator.cluster_name,
                "job_id": identity.locator.job_id,
                "submission_time_epoch_seconds": (
                    identity.submission_time_epoch_seconds
                ),
            }
            if identity is not None
            else None
        ),
        "explicit_step_id": value.explicit_step_id,
        "node_names": list(value.node_names),
        "authoritative_job_exit": _exit_data(value.authoritative_job_exit),
        "authoritative_step_exit": _exit_data(value.authoritative_step_exit),
        "final_job_evidence": value.final_job_evidence.value,
        "source_snapshot_ids": list(value.source_snapshot_ids),
        "issue_codes": [item.value for item in value.issue_codes],
    }


def _result(value: object) -> SlurmReconciliationResult:
    item = _exact(value, _RESULT_FIELDS, "reconciliation result")
    if item["schema_version"] != SLURM_RECONCILIATION_SCHEMA_V01:
        raise SlurmReconciliationDecodeError("unsupported result schema")
    identity_raw = item["job_identity"]
    if identity_raw is None:
        identity = None
    else:
        identity_item = _exact(
            identity_raw,
            {"cluster_name", "job_id", "submission_time_epoch_seconds"},
            "job identity",
        )
        identity = SlurmJobIdentity(
            SlurmJobLocator(
                identity_item["cluster_name"], identity_item["job_id"]
            ),
            identity_item["submission_time_epoch_seconds"],
        )
    nodes = item["node_names"]
    sources = item["source_snapshot_ids"]
    issues = item["issue_codes"]
    if not all(isinstance(value, list) for value in (nodes, sources, issues)):
        raise SlurmReconciliationDecodeError("result arrays must be arrays")
    try:
        return SlurmReconciliationResult(
            schema_version=item["schema_version"],
            run_id=item["run_id"],
            disposition=SlurmReconciliationDisposition(item["disposition"]),
            job_identity=identity,
            explicit_step_id=item["explicit_step_id"],
            node_names=tuple(nodes),
            authoritative_job_exit=_exit(item["authoritative_job_exit"]),
            authoritative_step_exit=_exit(item["authoritative_step_exit"]),
            final_job_evidence=SlurmFinalJobEvidenceKind(
                item["final_job_evidence"]
            ),
            source_snapshot_ids=tuple(sources),
            issue_codes=tuple(SlurmReconciliationIssueCode(code) for code in issues),
        )
    except (TypeError, ValueError) as exc:
        raise SlurmReconciliationDecodeError(
            f"invalid reconciliation result: {exc}"
        ) from exc


def _reference_data(
    value: SlurmReconciliationArtifactReference,
) -> dict[str, Any]:
    return {
        "source_kind": value.source_kind.value,
        "source_snapshot_id": value.source_snapshot_id,
        "source_snapshot_sidecar_sha256": value.source_snapshot_sidecar_sha256,
        "normalization_id": value.normalization_id,
        "normalization_report_sha256": value.normalization_report_sha256,
        "observation_sha256": value.observation_sha256,
    }


_REFERENCE_FIELDS = {
    "source_kind",
    "source_snapshot_id",
    "source_snapshot_sidecar_sha256",
    "normalization_id",
    "normalization_report_sha256",
    "observation_sha256",
}


def _reference(value: object) -> SlurmReconciliationArtifactReference:
    item = _exact(value, _REFERENCE_FIELDS, "input reference")
    return SlurmReconciliationArtifactReference(
        source_kind=SlurmSnapshotKind(item["source_kind"]),
        source_snapshot_id=item["source_snapshot_id"],
        source_snapshot_sidecar_sha256=item["source_snapshot_sidecar_sha256"],
        normalization_id=item["normalization_id"],
        normalization_report_sha256=item["normalization_report_sha256"],
        observation_sha256=item["observation_sha256"],
    )


_REPORT_FIELDS = {
    "schema_version",
    "reconciliation_id",
    "run_id",
    "explicit_step_component",
    "reconciler_identifier",
    "reconciler_version",
    "started_at_utc",
    "finished_at_utc",
    "input_references",
    "reconciliation_result_relative_path",
    "reconciliation_result_sha256",
    "reconciliation_result_size_bytes",
    "result_disposition",
}


def _report_data(value: SlurmReconciliationRunReport) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "reconciliation_id": value.reconciliation_id,
        "run_id": value.run_id,
        "explicit_step_component": value.explicit_step_component,
        "reconciler_identifier": value.reconciler_identifier,
        "reconciler_version": value.reconciler_version,
        "started_at_utc": _timestamp(value.started_at_utc),
        "finished_at_utc": _timestamp(value.finished_at_utc),
        "input_references": [
            _reference_data(reference) for reference in value.input_references
        ],
        "reconciliation_result_relative_path": (
            value.reconciliation_result_relative_path
        ),
        "reconciliation_result_sha256": value.reconciliation_result_sha256,
        "reconciliation_result_size_bytes": value.reconciliation_result_size_bytes,
        "result_disposition": value.result_disposition.value,
    }


def _report(value: object) -> SlurmReconciliationRunReport:
    item = _exact(value, _REPORT_FIELDS, "reconciliation report")
    if item["schema_version"] != SLURM_RECONCILIATION_RUN_REPORT_SCHEMA_V01:
        raise SlurmReconciliationDecodeError("unsupported report schema")
    references = item["input_references"]
    if not isinstance(references, list):
        raise SlurmReconciliationDecodeError("input_references must be an array")
    try:
        return SlurmReconciliationRunReport(
            schema_version=item["schema_version"],
            reconciliation_id=item["reconciliation_id"],
            run_id=item["run_id"],
            explicit_step_component=item["explicit_step_component"],
            reconciler_identifier=item["reconciler_identifier"],
            reconciler_version=item["reconciler_version"],
            started_at_utc=_parse_timestamp(
                item["started_at_utc"], "started_at_utc"
            ),
            finished_at_utc=_parse_timestamp(
                item["finished_at_utc"], "finished_at_utc"
            ),
            input_references=tuple(_reference(value) for value in references),
            reconciliation_result_relative_path=item[
                "reconciliation_result_relative_path"
            ],
            reconciliation_result_sha256=item[
                "reconciliation_result_sha256"
            ],
            reconciliation_result_size_bytes=item[
                "reconciliation_result_size_bytes"
            ],
            result_disposition=SlurmReconciliationDisposition(
                item["result_disposition"]
            ),
        )
    except (TypeError, ValueError) as exc:
        raise SlurmReconciliationDecodeError(
            f"invalid reconciliation report: {exc}"
        ) from exc


def write_slurm_reconciliation_result(
    path: Path, value: SlurmReconciliationResult
) -> None:
    _write(path, _result_data(value))


def encode_slurm_reconciliation_result(
    value: SlurmReconciliationResult,
) -> bytes:
    if not isinstance(value, SlurmReconciliationResult):
        raise TypeError("value must be a SlurmReconciliationResult")
    return _encode(_result_data(value))


def decode_slurm_reconciliation_result(
    payload: bytes,
) -> SlurmReconciliationResult:
    return _decode(payload, _result)


def read_slurm_reconciliation_result(path: Path) -> SlurmReconciliationResult:
    return _read(path, _result)


def write_slurm_reconciliation_run_report(
    path: Path, value: SlurmReconciliationRunReport
) -> None:
    _write(path, _report_data(value))


def encode_slurm_reconciliation_run_report(
    value: SlurmReconciliationRunReport,
) -> bytes:
    if not isinstance(value, SlurmReconciliationRunReport):
        raise TypeError("value must be a SlurmReconciliationRunReport")
    return _encode(_report_data(value))


def decode_slurm_reconciliation_run_report(
    payload: bytes,
) -> SlurmReconciliationRunReport:
    return _decode(payload, _report)


def read_slurm_reconciliation_run_report(
    path: Path,
) -> SlurmReconciliationRunReport:
    return _read(path, _report)
