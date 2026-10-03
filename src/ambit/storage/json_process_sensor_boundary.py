"""Canonical JSON storage for process-sensor boundary selection records."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

from ..schemas.process_sensor_boundary import (
    ProcessSensorBoundarySelection,
    ProcessSensorBoundarySelectionValidationError,
)


class ProcessSensorBoundarySelectionDecodeError(
    ProcessSensorBoundarySelectionValidationError
):
    """Raised when selection JSON is not the exact supported document."""


_FIELDS = {
    "schema_version",
    "campaign_id",
    "source_campaign_id",
    "source_analysis_sha256",
    "selection_policy",
    "burst_operation_counts",
    "exec_heavy_worker_counts",
    "execs_per_worker",
    "campaign_plan_sha256",
}


def _to_data(value: ProcessSensorBoundarySelection) -> dict[str, Any]:
    if not isinstance(value, ProcessSensorBoundarySelection):
        raise TypeError("value must be a ProcessSensorBoundarySelection")
    return {
        "schema_version": value.schema_version,
        "campaign_id": value.campaign_id,
        "source_campaign_id": value.source_campaign_id,
        "source_analysis_sha256": value.source_analysis_sha256,
        "selection_policy": value.selection_policy,
        "burst_operation_counts": list(value.burst_operation_counts),
        "exec_heavy_worker_counts": list(value.exec_heavy_worker_counts),
        "execs_per_worker": value.execs_per_worker,
        "campaign_plan_sha256": value.campaign_plan_sha256,
    }


def _canonical_bytes(value: ProcessSensorBoundarySelection) -> bytes:
    return (
        json.dumps(
            _to_data(value),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _pair(value: object, field: str) -> tuple[int, int]:
    if not isinstance(value, list) or len(value) != 2:
        raise ProcessSensorBoundarySelectionDecodeError(
            f"{field} must be a two-item array"
        )
    return (value[0], value[1])


def _from_data(value: object) -> ProcessSensorBoundarySelection:
    if not isinstance(value, Mapping) or set(value) != _FIELDS:
        raise ProcessSensorBoundarySelectionDecodeError(
            "boundary selection contains missing or unknown fields"
        )
    try:
        return ProcessSensorBoundarySelection(
            schema_version=value["schema_version"],
            campaign_id=value["campaign_id"],
            source_campaign_id=value["source_campaign_id"],
            source_analysis_sha256=value["source_analysis_sha256"],
            selection_policy=value["selection_policy"],
            burst_operation_counts=_pair(
                value["burst_operation_counts"], "burst_operation_counts"
            ),
            exec_heavy_worker_counts=_pair(
                value["exec_heavy_worker_counts"],
                "exec_heavy_worker_counts",
            ),
            execs_per_worker=value["execs_per_worker"],
            campaign_plan_sha256=value["campaign_plan_sha256"],
        )
    except (KeyError, TypeError, ProcessSensorBoundarySelectionValidationError) as exc:
        if isinstance(exc, ProcessSensorBoundarySelectionValidationError):
            raise
        raise ProcessSensorBoundarySelectionDecodeError(
            "invalid boundary selection values"
        ) from exc


def boundary_selection_sha256(value: ProcessSensorBoundarySelection) -> str:
    """Digest the exact canonical bytes of a selection record."""

    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def write_boundary_selection(
    path: Path, value: ProcessSensorBoundarySelection
) -> None:
    """Create one canonical selection record without overwrite."""

    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(_canonical_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_boundary_selection(path: Path) -> ProcessSensorBoundarySelection:
    """Read one exact boundary selection record."""

    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessSensorBoundarySelectionDecodeError(
            f"invalid boundary selection JSON in {path}"
        ) from exc
    return _from_data(value)
