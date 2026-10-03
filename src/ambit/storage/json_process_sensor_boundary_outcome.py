"""Canonical JSON storage for process-sensor boundary outcomes."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from ..schemas.process_sensor_boundary_outcome import (
    PROCESS_SENSOR_BOUNDARY_OUTCOME_SCHEMA_V01,
    CalibrationBoundaryTermination,
    ProcessSensorBoundaryOutcomeValidationError,
    ProcessSensorCalibrationBoundaryOutcome,
)
from ..schemas.process_sensor_calibration import CalibrationTraceDisposition
from ..schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignRunIndexEntry,
)


class ProcessSensorBoundaryOutcomeDecodeError(
    ProcessSensorBoundaryOutcomeValidationError
):
    """Raised when boundary outcome JSON violates the exact schema."""


_FIELDS = {
    "schema_version", "campaign_id", "boundary_selection_sha256",
    "campaign_plan_sha256", "completed_at_utc", "termination",
    "planned_runs", "attempted_runs", "clean_runs",
    "detected_incomplete_runs", "unqualified_runs", "stopping_run_id", "runs",
}
_RUN_FIELDS = {
    "ordinal", "run_id", "relative_path", "trace_disposition",
    "run_outcome_sha256", "calibration_validation_sha256",
}


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ProcessSensorBoundaryOutcomeDecodeError(
            "completed_at_utc must be canonical UTC text"
        )
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ProcessSensorBoundaryOutcomeDecodeError(
            "completed_at_utc is invalid"
        ) from exc
    if _timestamp(parsed) != value:
        raise ProcessSensorBoundaryOutcomeDecodeError(
            "completed_at_utc is not canonical"
        )
    return parsed


def _to_data(value: ProcessSensorCalibrationBoundaryOutcome) -> dict[str, Any]:
    if not isinstance(value, ProcessSensorCalibrationBoundaryOutcome):
        raise TypeError("value must be a ProcessSensorCalibrationBoundaryOutcome")
    return {
        "schema_version": value.schema_version,
        "campaign_id": value.campaign_id,
        "boundary_selection_sha256": value.boundary_selection_sha256,
        "campaign_plan_sha256": value.campaign_plan_sha256,
        "completed_at_utc": _timestamp(value.completed_at_utc),
        "termination": value.termination.value,
        "planned_runs": value.planned_runs,
        "attempted_runs": value.attempted_runs,
        "clean_runs": value.clean_runs,
        "detected_incomplete_runs": value.detected_incomplete_runs,
        "unqualified_runs": value.unqualified_runs,
        "stopping_run_id": value.stopping_run_id,
        "runs": [
            {
                "ordinal": item.ordinal,
                "run_id": item.run_id,
                "relative_path": item.relative_path,
                "trace_disposition": item.trace_disposition.value,
                "run_outcome_sha256": item.run_outcome_sha256,
                "calibration_validation_sha256": item.calibration_validation_sha256,
            }
            for item in value.runs
        ],
    }


def _from_data(value: object) -> ProcessSensorCalibrationBoundaryOutcome:
    if not isinstance(value, Mapping) or set(value) != _FIELDS:
        raise ProcessSensorBoundaryOutcomeDecodeError(
            "boundary outcome contains missing or unknown fields"
        )
    if value["schema_version"] != PROCESS_SENSOR_BOUNDARY_OUTCOME_SCHEMA_V01:
        raise ProcessSensorBoundaryOutcomeDecodeError(
            "unsupported boundary outcome schema"
        )
    if not isinstance(value["runs"], list):
        raise ProcessSensorBoundaryOutcomeDecodeError("runs must be an array")
    try:
        runs = []
        for item in value["runs"]:
            if not isinstance(item, Mapping) or set(item) != _RUN_FIELDS:
                raise ProcessSensorBoundaryOutcomeDecodeError(
                    "boundary run index contains missing or unknown fields"
                )
            runs.append(
                CalibrationCampaignRunIndexEntry(
                    ordinal=item["ordinal"],
                    run_id=item["run_id"],
                    relative_path=item["relative_path"],
                    trace_disposition=CalibrationTraceDisposition(
                        item["trace_disposition"]
                    ),
                    run_outcome_sha256=item["run_outcome_sha256"],
                    calibration_validation_sha256=item[
                        "calibration_validation_sha256"
                    ],
                )
            )
        return ProcessSensorCalibrationBoundaryOutcome(
            schema_version=value["schema_version"],
            campaign_id=value["campaign_id"],
            boundary_selection_sha256=value["boundary_selection_sha256"],
            campaign_plan_sha256=value["campaign_plan_sha256"],
            completed_at_utc=_parse_timestamp(value["completed_at_utc"]),
            termination=CalibrationBoundaryTermination(value["termination"]),
            planned_runs=value["planned_runs"],
            attempted_runs=value["attempted_runs"],
            clean_runs=value["clean_runs"],
            detected_incomplete_runs=value["detected_incomplete_runs"],
            unqualified_runs=value["unqualified_runs"],
            stopping_run_id=value["stopping_run_id"],
            runs=tuple(runs),
        )
    except ProcessSensorBoundaryOutcomeValidationError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise ProcessSensorBoundaryOutcomeDecodeError(
            f"boundary outcome violates its schema: {exc}"
        ) from exc


def write_boundary_outcome(
    path: Path, value: ProcessSensorCalibrationBoundaryOutcome
) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = (
        json.dumps(
            _to_data(value), allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        ) + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_boundary_outcome(path: Path) -> ProcessSensorCalibrationBoundaryOutcome:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessSensorBoundaryOutcomeDecodeError(
            f"invalid boundary outcome JSON in {path}"
        ) from exc
    return _from_data(value)
