"""Canonical write-once JSON for the fixed AMBIT sensor bundle."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.run_artifacts import VersionedReference
from ..schemas.sensor_bundle import (
    SensorApplicability,
    SensorBundleOutcome,
    SensorBundlePlan,
    SensorBundleQualification,
    SensorBundleValidationError,
    SensorChannel,
    SensorChannelOutcome,
    SensorChannelPlan,
    SensorCollectionMode,
    SensorTerminalDisposition,
)


class SensorBundleDecodeError(ValueError):
    """Raised when sensor-bundle JSON is invalid or noncanonical."""


SENSOR_CHANNEL_OUTCOME_DOCUMENT_SCHEMA_V01 = (
    "ambit.sensor-channel-outcome-document/v0.1"
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("time")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("time")
    return parsed


def _reference(value: VersionedReference) -> dict[str, object]:
    return {"identifier": value.identifier, "version": value.version}


def _parse_reference(value: object) -> VersionedReference:
    item = _exact(value, {"identifier", "version"})
    return VersionedReference(item["identifier"], item["version"])


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def encode_sensor_bundle_plan(value: SensorBundlePlan) -> bytes:
    if not isinstance(value, SensorBundlePlan):
        raise TypeError("value must be SensorBundlePlan")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "bundle": _reference(value.bundle),
            "created_at_utc": _time(value.created_at_utc),
            "channels": [
                {
                    "channel": item.channel.value,
                    "producer": _reference(item.producer),
                    "configuration_sha256": item.configuration_sha256,
                    "scope": _reference(item.scope),
                    "collection_mode": item.collection_mode.value,
                    "applicability": item.applicability.value,
                    "evidence_artifact_ids": list(item.evidence_artifact_ids),
                }
                for item in value.channels
            ],
        }
    )


def sensor_bundle_plan_sha256(value: SensorBundlePlan) -> str:
    return hashlib.sha256(encode_sensor_bundle_plan(value)).hexdigest()


def _channel_outcome_data(value: SensorChannelOutcome) -> dict[str, object]:
    return {
        "channel": value.channel.value,
        "disposition": value.disposition.value,
        "evidence_artifact_ids": list(value.evidence_artifact_ids),
        "observed_records": value.observed_records,
        "lost_records": value.lost_records,
        "reason_code": value.reason_code,
    }


def _parse_channel_outcome(value: object) -> SensorChannelOutcome:
    item = _exact(
        value,
        {
            "channel",
            "disposition",
            "evidence_artifact_ids",
            "observed_records",
            "lost_records",
            "reason_code",
        },
    )
    if not isinstance(item["evidence_artifact_ids"], list):
        raise ValueError("evidence artifact IDs")
    return SensorChannelOutcome(
        channel=SensorChannel(item["channel"]),
        disposition=SensorTerminalDisposition(item["disposition"]),
        evidence_artifact_ids=tuple(item["evidence_artifact_ids"]),
        observed_records=item["observed_records"],
        lost_records=item["lost_records"],
        reason_code=item["reason_code"],
    )


def encode_sensor_channel_outcome(value: SensorChannelOutcome) -> bytes:
    """Encode one independently materialized channel terminal outcome."""

    if not isinstance(value, SensorChannelOutcome):
        raise TypeError("value must be SensorChannelOutcome")
    return _canonical(
        {
            "schema_version": SENSOR_CHANNEL_OUTCOME_DOCUMENT_SCHEMA_V01,
            "outcome": _channel_outcome_data(value),
        }
    )


def decode_sensor_channel_outcome(payload: bytes) -> SensorChannelOutcome:
    """Decode one strict canonical channel terminal outcome document."""

    try:
        data = _exact(_decode(payload), {"schema_version", "outcome"})
        if data["schema_version"] != SENSOR_CHANNEL_OUTCOME_DOCUMENT_SCHEMA_V01:
            raise ValueError("schema")
        result = _parse_channel_outcome(data["outcome"])
    except (KeyError, TypeError, ValueError, SensorBundleValidationError) as exc:
        if isinstance(exc, SensorBundleDecodeError):
            raise
        raise SensorBundleDecodeError("sensor channel outcome is invalid") from exc
    if encode_sensor_channel_outcome(result) != payload:
        raise SensorBundleDecodeError("sensor channel outcome is noncanonical")
    return result


def encode_sensor_bundle_outcome(value: SensorBundleOutcome) -> bytes:
    if not isinstance(value, SensorBundleOutcome):
        raise TypeError("value must be SensorBundleOutcome")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "sensor_bundle_plan_sha256": value.sensor_bundle_plan_sha256,
            "finished_at_utc": _time(value.finished_at_utc),
            "channels": [
                _channel_outcome_data(item)
                for item in value.channels
            ],
        }
    )


def sensor_bundle_outcome_sha256(value: SensorBundleOutcome) -> str:
    return hashlib.sha256(encode_sensor_bundle_outcome(value)).hexdigest()


def encode_sensor_bundle_qualification(
    value: SensorBundleQualification,
) -> bytes:
    if not isinstance(value, SensorBundleQualification):
        raise TypeError("value must be SensorBundleQualification")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "sensor_bundle_plan_sha256": value.sensor_bundle_plan_sha256,
            "sensor_bundle_outcome_sha256": value.sensor_bundle_outcome_sha256,
            "qualified": value.qualified,
            "failure_codes": list(value.failure_codes),
        }
    )


def _decode(payload: bytes) -> object:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        return json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SensorBundleDecodeError("sensor-bundle JSON is invalid") from exc


def decode_sensor_bundle_plan(payload: bytes) -> SensorBundlePlan:
    try:
        data = _exact(
            _decode(payload),
            {"schema_version", "bundle", "created_at_utc", "channels"},
        )
        channels_raw = data["channels"]
        if not isinstance(channels_raw, list):
            raise ValueError("channels")
        channels = tuple(
            SensorChannelPlan(
                channel=SensorChannel(item["channel"]),
                producer=_parse_reference(item["producer"]),
                configuration_sha256=item["configuration_sha256"],
                scope=_parse_reference(item["scope"]),
                collection_mode=SensorCollectionMode(item["collection_mode"]),
                applicability=SensorApplicability(item["applicability"]),
                evidence_artifact_ids=tuple(item["evidence_artifact_ids"]),
            )
            for raw in channels_raw
            for item in [
                _exact(
                    raw,
                    {
                        "channel",
                        "producer",
                        "configuration_sha256",
                        "scope",
                        "collection_mode",
                        "applicability",
                        "evidence_artifact_ids",
                    },
                )
            ]
        )
        result = SensorBundlePlan(
            bundle=_parse_reference(data["bundle"]),
            created_at_utc=_parse_time(data["created_at_utc"]),
            channels=channels,
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, SensorBundleValidationError) as exc:
        if isinstance(exc, SensorBundleDecodeError):
            raise
        raise SensorBundleDecodeError("sensor-bundle plan is invalid") from exc
    if encode_sensor_bundle_plan(result) != payload:
        raise SensorBundleDecodeError("sensor-bundle plan is noncanonical")
    return result


def decode_sensor_bundle_outcome(payload: bytes) -> SensorBundleOutcome:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "run_id",
                "sensor_bundle_plan_sha256",
                "finished_at_utc",
                "channels",
            },
        )
        channels_raw = data["channels"]
        if not isinstance(channels_raw, list):
            raise ValueError("channels")
        channels = tuple(_parse_channel_outcome(raw) for raw in channels_raw)
        result = SensorBundleOutcome(
            run_id=data["run_id"],
            sensor_bundle_plan_sha256=data["sensor_bundle_plan_sha256"],
            finished_at_utc=_parse_time(data["finished_at_utc"]),
            channels=channels,
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, SensorBundleValidationError) as exc:
        if isinstance(exc, SensorBundleDecodeError):
            raise
        raise SensorBundleDecodeError("sensor-bundle outcome is invalid") from exc
    if encode_sensor_bundle_outcome(result) != payload:
        raise SensorBundleDecodeError("sensor-bundle outcome is noncanonical")
    return result


def decode_sensor_bundle_qualification(payload: bytes) -> SensorBundleQualification:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "run_id",
                "sensor_bundle_plan_sha256",
                "sensor_bundle_outcome_sha256",
                "qualified",
                "failure_codes",
            },
        )
        result = SensorBundleQualification(
            run_id=data["run_id"],
            sensor_bundle_plan_sha256=data["sensor_bundle_plan_sha256"],
            sensor_bundle_outcome_sha256=data["sensor_bundle_outcome_sha256"],
            qualified=data["qualified"],
            failure_codes=tuple(data["failure_codes"]),
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, SensorBundleValidationError) as exc:
        if isinstance(exc, SensorBundleDecodeError):
            raise
        raise SensorBundleDecodeError("sensor-bundle qualification is invalid") from exc
    if encode_sensor_bundle_qualification(result) != payload:
        raise SensorBundleDecodeError("sensor-bundle qualification is noncanonical")
    return result


def _write_once(path: Path, payload: bytes) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _read_regular(path: Path) -> bytes:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise SensorBundleDecodeError("sensor-bundle artifact must be a regular file")
    try:
        return source.read_bytes()
    except OSError as exc:
        raise SensorBundleDecodeError("cannot read sensor-bundle artifact") from exc


def write_sensor_bundle_plan(path: Path, value: SensorBundlePlan) -> None:
    _write_once(path, encode_sensor_bundle_plan(value))


def read_sensor_bundle_plan(path: Path) -> SensorBundlePlan:
    return decode_sensor_bundle_plan(_read_regular(path))


def write_sensor_bundle_outcome(path: Path, value: SensorBundleOutcome) -> None:
    _write_once(path, encode_sensor_bundle_outcome(value))


def read_sensor_bundle_outcome(path: Path) -> SensorBundleOutcome:
    return decode_sensor_bundle_outcome(_read_regular(path))


def write_sensor_bundle_qualification(
    path: Path,
    value: SensorBundleQualification,
) -> None:
    _write_once(path, encode_sensor_bundle_qualification(value))


def read_sensor_bundle_qualification(path: Path) -> SensorBundleQualification:
    return decode_sensor_bundle_qualification(_read_regular(path))
