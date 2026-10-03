"""Canonical immutable JSON for process-sensor calibration campaign plans."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from src.ambit.schemas.process_sensor_calibration_campaign import (
    PROCESS_SENSOR_CALIBRATION_CAMPAIGN_PLAN_SCHEMA_V01,
    CalibrationCampaignEntry,
    ProcessSensorCalibrationCampaignPlan,
    ProcessSensorCalibrationCampaignValidationError,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_from_data,
    calibration_cell_to_data,
)


class ProcessSensorCalibrationCampaignDecodeError(
    ProcessSensorCalibrationCampaignValidationError
):
    """Raised when campaign JSON is not an exact supported document."""


def _exact_fields(
    value: Mapping[str, Any], expected: set[str], context: str
) -> None:
    if set(value) != expected:
        raise ProcessSensorCalibrationCampaignDecodeError(
            f"{context} must contain exactly: {', '.join(sorted(expected))}"
        )


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ProcessSensorCalibrationCampaignDecodeError(
            "created_at_utc must be canonical UTC text"
        )
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ProcessSensorCalibrationCampaignDecodeError(
            "created_at_utc is invalid"
        ) from exc
    if _timestamp(parsed) != value:
        raise ProcessSensorCalibrationCampaignDecodeError(
            "created_at_utc is not canonically encoded"
        )
    return parsed


def _to_data(value: ProcessSensorCalibrationCampaignPlan) -> dict[str, Any]:
    if not isinstance(value, ProcessSensorCalibrationCampaignPlan):
        raise TypeError("value must be a ProcessSensorCalibrationCampaignPlan")
    return {
        "schema_version": value.schema_version,
        "campaign_id": value.campaign_id,
        "created_at_utc": _timestamp(value.created_at_utc),
        "entries": [
            {
                "ordinal": entry.ordinal,
                "run_id": entry.run_id,
                "experimental_repeat": entry.experimental_repeat,
                "cell": calibration_cell_to_data(entry.cell),
            }
            for entry in value.entries
        ],
    }


def _from_data(value: Any) -> ProcessSensorCalibrationCampaignPlan:
    if not isinstance(value, dict):
        raise ProcessSensorCalibrationCampaignDecodeError(
            "campaign plan root must be an object"
        )
    _exact_fields(
        value,
        {"schema_version", "campaign_id", "created_at_utc", "entries"},
        "campaign plan",
    )
    if value["schema_version"] != PROCESS_SENSOR_CALIBRATION_CAMPAIGN_PLAN_SCHEMA_V01:
        raise ProcessSensorCalibrationCampaignDecodeError(
            f"unsupported schema_version: {value['schema_version']!r}"
        )
    raw_entries = value["entries"]
    if not isinstance(raw_entries, list):
        raise ProcessSensorCalibrationCampaignDecodeError(
            "entries must be an array"
        )
    entries: list[CalibrationCampaignEntry] = []
    try:
        for raw_entry in raw_entries:
            if not isinstance(raw_entry, dict):
                raise ProcessSensorCalibrationCampaignDecodeError(
                    "campaign entry must be an object"
                )
            _exact_fields(
                raw_entry,
                {"ordinal", "run_id", "experimental_repeat", "cell"},
                "campaign entry",
            )
            entries.append(
                CalibrationCampaignEntry(
                    ordinal=raw_entry["ordinal"],
                    run_id=raw_entry["run_id"],
                    experimental_repeat=raw_entry["experimental_repeat"],
                    cell=calibration_cell_from_data(raw_entry["cell"]),
                )
            )
        return ProcessSensorCalibrationCampaignPlan(
            schema_version=value["schema_version"],
            campaign_id=value["campaign_id"],
            created_at_utc=_parse_timestamp(value["created_at_utc"]),
            entries=tuple(entries),
        )
    except ProcessSensorCalibrationCampaignValidationError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise ProcessSensorCalibrationCampaignDecodeError(
            f"campaign plan violates its schema: {exc}"
        ) from exc


def _canonical_bytes(value: ProcessSensorCalibrationCampaignPlan) -> bytes:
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


def calibration_campaign_plan_sha256(
    value: ProcessSensorCalibrationCampaignPlan,
) -> str:
    """Return the digest of the exact canonical plan bytes."""

    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def write_calibration_campaign_plan(
    path: Path, value: ProcessSensorCalibrationCampaignPlan
) -> None:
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


def read_calibration_campaign_plan(
    path: Path,
) -> ProcessSensorCalibrationCampaignPlan:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ProcessSensorCalibrationCampaignDecodeError(
            f"invalid campaign JSON in {path}"
        ) from exc
    return _from_data(value)
