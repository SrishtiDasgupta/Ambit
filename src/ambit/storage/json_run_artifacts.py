"""Deterministic JSON adapter for AMBIT's small run artifacts.

The adapter writes a new file atomically and never overwrites an existing artifact.
Large record streams and raw sensor evidence deliberately use other adapters.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping, TypeVar

from src.ambit.schemas.run_artifacts import (
    EVIDENCE_MANIFEST_SCHEMA_V01,
    RUN_OUTCOME_SCHEMA_V01,
    RUN_PLAN_SCHEMA_V01,
    CollectionStatus,
    ControllerKind,
    ControllerTermination,
    EvidenceArtifact,
    EvidenceManifest,
    EvidenceSourceRole,
    FrozenInput,
    RunArtifactValidationError,
    RunOutcome,
    RunPlan,
    TaskResult,
    TraceQuality,
    VersionedReference,
)


class ArtifactAlreadyExistsError(FileExistsError):
    """Raised when an immutable artifact path already exists."""


class ArtifactDecodeError(ValueError):
    """Raised when JSON cannot be decoded into the expected schema."""


T = TypeVar("T")


def sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of the exact bytes stored at *path*."""

    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ArtifactDecodeError(f"{field_name} must be a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ArtifactDecodeError(f"invalid {field_name}: {value!r}") from exc
    if _timestamp(parsed) != value:
        raise ArtifactDecodeError(f"{field_name} is not canonically encoded")
    return parsed


def _canonical_json_bytes(data: Mapping[str, Any]) -> bytes:
    text = json.dumps(
        data,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return (text + "\n").encode("utf-8")


def _write_new(path: Path, data: Mapping[str, Any]) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)

    payload = _canonical_json_bytes(data)
    fd, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise ArtifactAlreadyExistsError(str(destination)) from exc
    finally:
        temporary.unlink(missing_ok=True)


def _read(path: Path, decoder: Callable[[Mapping[str, Any]], T]) -> T:
    try:
        text = Path(path).read_text(encoding="utf-8")
        decoded = json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ArtifactDecodeError(f"invalid JSON in {path}") from exc
    if not isinstance(decoded, dict):
        raise ArtifactDecodeError("artifact root must be a JSON object")
    try:
        return decoder(decoded)
    except ArtifactDecodeError:
        raise
    except (KeyError, TypeError, ValueError, RunArtifactValidationError) as exc:
        raise ArtifactDecodeError(f"artifact violates its schema: {exc}") from exc


def _exact_fields(
    data: Mapping[str, Any],
    expected: set[str],
    context: str,
) -> None:
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise ArtifactDecodeError(
            f"{context} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise ArtifactDecodeError(
            f"{context} has unexpected fields: {', '.join(sorted(unexpected))}"
        )


def _mapping(value: Any, context: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ArtifactDecodeError(f"{context} must be an object")
    return value


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ArtifactDecodeError(f"{context} must be an array")
    return value


def _require_schema(
    data: Mapping[str, Any], expected: str, context: str
) -> None:
    observed = data.get("schema_version")
    if observed != expected:
        raise ArtifactDecodeError(
            f"unexpected schema_version for {context}: {observed!r}"
        )


def _reference_to_data(value: VersionedReference) -> dict[str, str]:
    return {"identifier": value.identifier, "version": value.version}


def _reference_from_data(value: Any, context: str) -> VersionedReference:
    data = _mapping(value, context)
    _exact_fields(data, {"identifier", "version"}, context)
    return VersionedReference(identifier=data["identifier"], version=data["version"])


def _input_to_data(value: FrozenInput) -> dict[str, Any]:
    return {
        "logical_name": value.logical_name,
        "relative_path": value.relative_path,
        "sha256": value.sha256,
    }


def _input_from_data(value: Any) -> FrozenInput:
    data = _mapping(value, "input")
    _exact_fields(data, {"logical_name", "relative_path", "sha256"}, "input")
    return FrozenInput(
        logical_name=data["logical_name"],
        relative_path=data["relative_path"],
        sha256=data["sha256"],
    )


def _evidence_to_data(value: EvidenceArtifact) -> dict[str, Any]:
    return {
        "artifact_id": value.artifact_id,
        "source": value.source.value,
        "relative_path": value.relative_path,
        "collection_status": value.collection_status.value,
        "size_bytes": value.size_bytes,
        "sha256": value.sha256,
        "error_code": value.error_code,
    }


def _evidence_from_data(value: Any) -> EvidenceArtifact:
    data = _mapping(value, "evidence artifact")
    _exact_fields(
        data,
        {
            "artifact_id",
            "source",
            "relative_path",
            "collection_status",
            "size_bytes",
            "sha256",
            "error_code",
        },
        "evidence artifact",
    )
    return EvidenceArtifact(
        artifact_id=data["artifact_id"],
        source=EvidenceSourceRole(data["source"]),
        relative_path=data["relative_path"],
        collection_status=CollectionStatus(data["collection_status"]),
        size_bytes=data["size_bytes"],
        sha256=data["sha256"],
        error_code=data["error_code"],
    )


def _run_plan_to_data(value: RunPlan) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "run_label": value.run_label,
        "created_at_utc": _timestamp(value.created_at_utc),
        "task": _reference_to_data(value.task),
        "contract": _reference_to_data(value.contract),
        "result_validator": _reference_to_data(value.result_validator),
        "controller_kind": value.controller_kind.value,
        "decision_policy": _reference_to_data(value.decision_policy),
        "runtime_profile": _reference_to_data(value.runtime_profile),
        "inputs": [_input_to_data(item) for item in value.inputs],
        "component_versions": [
            _reference_to_data(item) for item in value.component_versions
        ],
        "experimental_repeat": value.experimental_repeat,
        "injected_fault": value.injected_fault,
        "replacement_for_run_id": value.replacement_for_run_id,
    }


_RUN_PLAN_FIELDS = {
    "schema_version",
    "run_id",
    "run_label",
    "created_at_utc",
    "task",
    "contract",
    "result_validator",
    "controller_kind",
    "decision_policy",
    "runtime_profile",
    "inputs",
    "component_versions",
    "experimental_repeat",
    "injected_fault",
    "replacement_for_run_id",
}


def _run_plan_from_data(data: Mapping[str, Any]) -> RunPlan:
    _require_schema(data, RUN_PLAN_SCHEMA_V01, "run plan")
    _exact_fields(data, _RUN_PLAN_FIELDS, "run plan")
    return RunPlan(
        schema_version=data["schema_version"],
        run_id=data["run_id"],
        run_label=data["run_label"],
        created_at_utc=_parse_timestamp(data["created_at_utc"], "created_at_utc"),
        task=_reference_from_data(data["task"], "task"),
        contract=_reference_from_data(data["contract"], "contract"),
        result_validator=_reference_from_data(
            data["result_validator"], "result_validator"
        ),
        controller_kind=ControllerKind(data["controller_kind"]),
        decision_policy=_reference_from_data(
            data["decision_policy"], "decision_policy"
        ),
        runtime_profile=_reference_from_data(
            data["runtime_profile"], "runtime_profile"
        ),
        inputs=tuple(_input_from_data(item) for item in _list(data["inputs"], "inputs")),
        component_versions=tuple(
            _reference_from_data(item, "component_version")
            for item in _list(data["component_versions"], "component_versions")
        ),
        experimental_repeat=data["experimental_repeat"],
        injected_fault=data["injected_fault"],
        replacement_for_run_id=data["replacement_for_run_id"],
    )


def _evidence_manifest_to_data(value: EvidenceManifest) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "sealed_at_utc": _timestamp(value.sealed_at_utc),
        "artifacts": [_evidence_to_data(item) for item in value.artifacts],
        "collector_versions": [
            _reference_to_data(item) for item in value.collector_versions
        ],
    }


_EVIDENCE_MANIFEST_FIELDS = {
    "schema_version",
    "run_id",
    "sealed_at_utc",
    "artifacts",
    "collector_versions",
}


def _evidence_manifest_from_data(data: Mapping[str, Any]) -> EvidenceManifest:
    _require_schema(data, EVIDENCE_MANIFEST_SCHEMA_V01, "evidence manifest")
    _exact_fields(data, _EVIDENCE_MANIFEST_FIELDS, "evidence manifest")
    return EvidenceManifest(
        schema_version=data["schema_version"],
        run_id=data["run_id"],
        sealed_at_utc=_parse_timestamp(data["sealed_at_utc"], "sealed_at_utc"),
        artifacts=tuple(
            _evidence_from_data(item)
            for item in _list(data["artifacts"], "artifacts")
        ),
        collector_versions=tuple(
            _reference_from_data(item, "collector_version")
            for item in _list(data["collector_versions"], "collector_versions")
        ),
    )


def _run_outcome_to_data(value: RunOutcome) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "created_at_utc": _timestamp(value.created_at_utc),
        "controller_termination": value.controller_termination.value,
        "task_result": value.task_result.value,
        "trace_quality": value.trace_quality.value,
        "evidence_manifest_sha256": value.evidence_manifest_sha256,
        "result_validation_report": (
            _evidence_to_data(value.result_validation_report)
            if value.result_validation_report is not None
            else None
        ),
        "producer_versions": [
            _reference_to_data(item) for item in value.producer_versions
        ],
    }


_RUN_OUTCOME_FIELDS = {
    "schema_version",
    "run_id",
    "created_at_utc",
    "controller_termination",
    "task_result",
    "trace_quality",
    "evidence_manifest_sha256",
    "result_validation_report",
    "producer_versions",
}


def _run_outcome_from_data(data: Mapping[str, Any]) -> RunOutcome:
    _require_schema(data, RUN_OUTCOME_SCHEMA_V01, "run outcome")
    _exact_fields(data, _RUN_OUTCOME_FIELDS, "run outcome")
    report_data = data["result_validation_report"]
    return RunOutcome(
        schema_version=data["schema_version"],
        run_id=data["run_id"],
        created_at_utc=_parse_timestamp(data["created_at_utc"], "created_at_utc"),
        controller_termination=ControllerTermination(
            data["controller_termination"]
        ),
        task_result=TaskResult(data["task_result"]),
        trace_quality=TraceQuality(data["trace_quality"]),
        evidence_manifest_sha256=data["evidence_manifest_sha256"],
        result_validation_report=(
            _evidence_from_data(report_data) if report_data is not None else None
        ),
        producer_versions=tuple(
            _reference_from_data(item, "producer_version")
            for item in _list(data["producer_versions"], "producer_versions")
        ),
    )


def write_run_plan(path: Path, value: RunPlan) -> None:
    _write_new(path, _run_plan_to_data(value))


def read_run_plan(path: Path) -> RunPlan:
    return _read(path, _run_plan_from_data)


def write_evidence_manifest(path: Path, value: EvidenceManifest) -> None:
    _write_new(path, _evidence_manifest_to_data(value))


def read_evidence_manifest(path: Path) -> EvidenceManifest:
    return _read(path, _evidence_manifest_from_data)


def write_run_outcome(path: Path, value: RunOutcome) -> None:
    _write_new(path, _run_outcome_to_data(value))


def read_run_outcome(path: Path) -> RunOutcome:
    return _read(path, _run_outcome_from_data)
