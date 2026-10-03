"""Canonical immutable JSON for process-sensor screening outcomes."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from src.ambit.schemas.process_sensor_calibration import CalibrationTraceDisposition
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignRunIndexEntry,
)
from src.ambit.schemas.process_sensor_calibration_screening import (
    PROCESS_SENSOR_CALIBRATION_SCREENING_OUTCOME_SCHEMA_V01,
    CalibrationScreeningTermination,
    ProcessSensorCalibrationScreeningOutcome,
    ProcessSensorCalibrationScreeningValidationError,
)


class ProcessSensorCalibrationScreeningDecodeError(
    ProcessSensorCalibrationScreeningValidationError
):
    """Raised when screening JSON is not an exact supported document."""


_FIELDS = {
    "schema_version",
    "campaign_id",
    "campaign_plan_sha256",
    "completed_at_utc",
    "termination",
    "planned_runs",
    "attempted_runs",
    "clean_runs",
    "detected_incomplete_runs",
    "unqualified_runs",
    "stopping_run_id",
    "runs",
}
_RUN_FIELDS = {
    "ordinal",
    "run_id",
    "relative_path",
    "trace_disposition",
    "run_outcome_sha256",
    "calibration_validation_sha256",
}


def _exact_fields(value: Mapping[str, Any], expected: set[str], context: str) -> None:
    if set(value) != expected:
        raise ProcessSensorCalibrationScreeningDecodeError(
            f"{context} must contain exactly: {', '.join(sorted(expected))}"
        )


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ProcessSensorCalibrationScreeningDecodeError(
            "completed_at_utc must be canonical UTC text"
        )
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ProcessSensorCalibrationScreeningDecodeError(
            "completed_at_utc is invalid"
        ) from exc
    if _timestamp(parsed) != value:
        raise ProcessSensorCalibrationScreeningDecodeError(
            "completed_at_utc is not canonically encoded"
        )
    return parsed


def _to_data(value: ProcessSensorCalibrationScreeningOutcome) -> dict[str, Any]:
    if not isinstance(value, ProcessSensorCalibrationScreeningOutcome):
        raise TypeError("value must be a ProcessSensorCalibrationScreeningOutcome")
    return {
        "schema_version": value.schema_version,
        "campaign_id": value.campaign_id,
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
                "calibration_validation_sha256": (
                    item.calibration_validation_sha256
                ),
            }
            for item in value.runs
        ],
    }


def _from_data(value: Any) -> ProcessSensorCalibrationScreeningOutcome:
    if not isinstance(value, dict):
        raise ProcessSensorCalibrationScreeningDecodeError(
            "screening outcome root must be an object"
        )
    _exact_fields(value, _FIELDS, "screening outcome")
    if value["schema_version"] != PROCESS_SENSOR_CALIBRATION_SCREENING_OUTCOME_SCHEMA_V01:
        raise ProcessSensorCalibrationScreeningDecodeError(
            f"unsupported schema_version: {value['schema_version']!r}"
        )
    if not isinstance(value["runs"], list):
        raise ProcessSensorCalibrationScreeningDecodeError(
            "runs must be an array"
        )
    try:
        runs = []
        for item in value["runs"]:
            if not isinstance(item, dict):
                raise ProcessSensorCalibrationScreeningDecodeError(
                    "screening run index entry must be an object"
                )
            _exact_fields(item, _RUN_FIELDS, "screening run index entry")
            runs.append(
                CalibrationCampaignRunIndexEntry(
                    ordinal=item["ordinal"],
                    run_id=item["run_id"],
                    relative_path=item["relative_path"],
                    trace_disposition=CalibrationTraceDisposition(
                        item["trace_disposition"]
                    ),
                    run_outcome_sha256=item["run_outcome_sha256"],
                    calibration_validation_sha256=(
                        item["calibration_validation_sha256"]
                    ),
                )
            )
        return ProcessSensorCalibrationScreeningOutcome(
            schema_version=value["schema_version"],
            campaign_id=value["campaign_id"],
            campaign_plan_sha256=value["campaign_plan_sha256"],
            completed_at_utc=_parse_timestamp(value["completed_at_utc"]),
            termination=CalibrationScreeningTermination(value["termination"]),
            planned_runs=value["planned_runs"],
            attempted_runs=value["attempted_runs"],
            clean_runs=value["clean_runs"],
            detected_incomplete_runs=value["detected_incomplete_runs"],
            unqualified_runs=value["unqualified_runs"],
            stopping_run_id=value["stopping_run_id"],
            runs=tuple(runs),
        )
    except ProcessSensorCalibrationScreeningValidationError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise ProcessSensorCalibrationScreeningDecodeError(
            f"screening outcome violates its schema: {exc}"
        ) from exc


def write_calibration_screening_outcome(
    path: Path, value: ProcessSensorCalibrationScreeningOutcome
) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = (
        json.dumps(
            _to_data(value),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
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


def read_calibration_screening_outcome(
    path: Path,
) -> ProcessSensorCalibrationScreeningOutcome:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ProcessSensorCalibrationScreeningDecodeError(
            f"invalid screening outcome JSON in {path}"
        ) from exc
    return _from_data(value)
