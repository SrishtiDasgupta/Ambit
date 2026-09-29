"""Deterministic JSON persistence for graph-build accounting reports."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

from src.ambit.schemas.graph_build_report import (
    GRAPH_BUILD_REPORT_SCHEMA_V01,
    GraphBuildReport,
    GraphBuildReportValidationError,
    GraphRecordDisposition,
    GraphRecordDispositionEntry,
)
from src.ambit.schemas.run_artifacts import VersionedReference


class GraphBuildReportAlreadyExistsError(FileExistsError):
    """Raised when immutable report publication would overwrite a path."""


class GraphBuildReportDecodeError(ValueError):
    """Raised when JSON is not an exact supported graph-build report."""


_REPORT_FIELDS = {
    "schema_version",
    "run_id",
    "graph_builder",
    "evidence_policy",
    "canonical_record_stream_sha256",
    "job_graph_sha256",
    "entries",
}
_ENTRY_FIELDS = {"record_id", "disposition", "graph_edge_id", "reason"}
_REFERENCE_FIELDS = {"identifier", "version"}


def _mapping(value: Any, context: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise GraphBuildReportDecodeError(f"{context} must be an object")
    return value


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise GraphBuildReportDecodeError(f"{context} must be an array")
    return value


def _exact_fields(
    data: Mapping[str, Any], expected: set[str], context: str
) -> None:
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise GraphBuildReportDecodeError(
            f"{context} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise GraphBuildReportDecodeError(
            f"{context} has unexpected fields: {', '.join(sorted(unexpected))}"
        )


def _reference_to_data(value: VersionedReference) -> dict[str, str]:
    return {"identifier": value.identifier, "version": value.version}


def _reference_from_data(value: Any, context: str) -> VersionedReference:
    data = _mapping(value, context)
    _exact_fields(data, _REFERENCE_FIELDS, context)
    return VersionedReference(data["identifier"], data["version"])


def _entry_to_data(value: GraphRecordDispositionEntry) -> dict[str, Any]:
    return {
        "record_id": value.record_id,
        "disposition": value.disposition.value,
        "graph_edge_id": value.graph_edge_id,
        "reason": value.reason,
    }


def _entry_from_data(value: Any) -> GraphRecordDispositionEntry:
    data = _mapping(value, "graph-build entry")
    _exact_fields(data, _ENTRY_FIELDS, "graph-build entry")
    try:
        disposition = GraphRecordDisposition(data["disposition"])
    except (TypeError, ValueError) as exc:
        raise GraphBuildReportDecodeError(
            f"invalid disposition: {data['disposition']!r}"
        ) from exc
    return GraphRecordDispositionEntry(
        record_id=data["record_id"],
        disposition=disposition,
        graph_edge_id=data["graph_edge_id"],
        reason=data["reason"],
    )


def _report_to_data(value: GraphBuildReport) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "graph_builder": _reference_to_data(value.graph_builder),
        "evidence_policy": _reference_to_data(value.evidence_policy),
        "canonical_record_stream_sha256": (
            value.canonical_record_stream_sha256
        ),
        "job_graph_sha256": value.job_graph_sha256,
        "entries": [_entry_to_data(item) for item in value.entries],
    }


def _report_from_data(value: Any) -> GraphBuildReport:
    data = _mapping(value, "graph-build report root")
    _exact_fields(data, _REPORT_FIELDS, "graph-build report")
    if data["schema_version"] != GRAPH_BUILD_REPORT_SCHEMA_V01:
        raise GraphBuildReportDecodeError(
            f"unsupported schema_version: {data['schema_version']!r}"
        )
    return GraphBuildReport(
        schema_version=data["schema_version"],
        run_id=data["run_id"],
        graph_builder=_reference_from_data(
            data["graph_builder"], "graph_builder"
        ),
        evidence_policy=_reference_from_data(
            data["evidence_policy"], "evidence_policy"
        ),
        canonical_record_stream_sha256=data[
            "canonical_record_stream_sha256"
        ],
        job_graph_sha256=data["job_graph_sha256"],
        entries=tuple(
            _entry_from_data(item)
            for item in _list(data["entries"], "entries")
        ),
    )


def write_graph_build_report(path: Path, report: GraphBuildReport) -> None:
    """Atomically publish a deterministic report without overwriting."""

    if not isinstance(report, GraphBuildReport):
        raise TypeError("report must be a GraphBuildReport")
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = (
        json.dumps(
            _report_to_data(report),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")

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
            raise GraphBuildReportAlreadyExistsError(str(destination)) from exc
    finally:
        temporary.unlink(missing_ok=True)


def read_graph_build_report(path: Path) -> GraphBuildReport:
    """Read and fully revalidate one versioned graph-build report."""

    try:
        text = Path(path).read_text(encoding="utf-8")
        decoded = json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise GraphBuildReportDecodeError(f"invalid JSON in {path}") from exc
    try:
        return _report_from_data(decoded)
    except GraphBuildReportDecodeError:
        raise
    except (KeyError, TypeError, ValueError, GraphBuildReportValidationError) as exc:
        raise GraphBuildReportDecodeError(
            f"graph-build report violates its schema: {exc}"
        ) from exc
