"""Fixed multi-channel observation contract for comparable AMBIT runs."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .run_artifacts import VersionedReference


SENSOR_BUNDLE_PLAN_SCHEMA_V01 = "ambit.sensor-bundle-plan/v0.1"
SENSOR_BUNDLE_OUTCOME_SCHEMA_V01 = "ambit.sensor-bundle-outcome/v0.1"
SENSOR_BUNDLE_QUALIFICATION_SCHEMA_V01 = (
    "ambit.sensor-bundle-qualification/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class SensorBundleValidationError(ValueError):
    """Raised when a fixed sensor-bundle contract is incomplete or inconsistent."""


class SensorChannel(str, enum.Enum):
    PROCESS_LIFECYCLE = "process-lifecycle"
    FILESYSTEM = "filesystem"
    NETWORK_SERVICE = "network-service"
    CREDENTIAL_CONTEXT = "credential-context"
    SLURM = "slurm"
    APPTAINER = "apptainer"
    DEVICE_ACCELERATOR = "device-accelerator"


class SensorCollectionMode(str, enum.Enum):
    EVENT_STREAM = "event-stream"
    SNAPSHOT_SEQUENCE = "snapshot-sequence"


class SensorApplicability(str, enum.Enum):
    ALWAYS = "always"
    RESOURCE_CONDITIONAL = "resource-conditional"


class SensorTerminalDisposition(str, enum.Enum):
    COLLECTED = "collected"
    COLLECTED_EMPTY = "collected-empty"
    NOT_APPLICABLE = "not-applicable"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SensorBundleValidationError(f"{field} must be non-empty text")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise SensorBundleValidationError(f"{field} must be a lowercase SHA-256 digest")
    return value


def _utc(value: object, field: str) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise SensorBundleValidationError(f"{field} must use UTC")
    return value


def _artifact_ids(value: object) -> tuple[str, ...]:
    if (
        not isinstance(value, tuple)
        or not value
        or any(not isinstance(item, str) or not item.strip() for item in value)
        or len(value) != len(set(value))
    ):
        raise SensorBundleValidationError(
            "evidence artifact IDs must be non-empty and unique"
        )
    return value


def _optional_count(value: object, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SensorBundleValidationError(f"{field} must be non-negative or null")
    return value


@dataclass(frozen=True)
class SensorChannelPlan:
    channel: SensorChannel
    producer: VersionedReference
    configuration_sha256: str
    scope: VersionedReference
    collection_mode: SensorCollectionMode
    applicability: SensorApplicability
    evidence_artifact_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.channel, SensorChannel):
            raise SensorBundleValidationError("channel is invalid")
        if not isinstance(self.producer, VersionedReference):
            raise SensorBundleValidationError("producer is invalid")
        _digest(self.configuration_sha256, "configuration_sha256")
        if not isinstance(self.scope, VersionedReference):
            raise SensorBundleValidationError("scope is invalid")
        if not isinstance(self.collection_mode, SensorCollectionMode):
            raise SensorBundleValidationError("collection_mode is invalid")
        if not isinstance(self.applicability, SensorApplicability):
            raise SensorBundleValidationError("applicability is invalid")
        _artifact_ids(self.evidence_artifact_ids)
        object.__setattr__(
            self, "evidence_artifact_ids", tuple(sorted(self.evidence_artifact_ids))
        )


@dataclass(frozen=True)
class SensorBundlePlan:
    bundle: VersionedReference
    created_at_utc: datetime
    channels: tuple[SensorChannelPlan, ...]
    schema_version: str = SENSOR_BUNDLE_PLAN_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != SENSOR_BUNDLE_PLAN_SCHEMA_V01:
            raise SensorBundleValidationError("unsupported sensor-bundle plan schema")
        if not isinstance(self.bundle, VersionedReference):
            raise SensorBundleValidationError("bundle is invalid")
        if self.bundle != VersionedReference(
            "ambit-common-hpc-sensor-bundle", "0.1"
        ):
            raise SensorBundleValidationError("bundle identity is invalid for v0.1")
        _utc(self.created_at_utc, "created_at_utc")
        if not isinstance(self.channels, tuple) or not all(
            isinstance(item, SensorChannelPlan) for item in self.channels
        ):
            raise SensorBundleValidationError("channels are invalid")
        observed = [item.channel for item in self.channels]
        if len(observed) != len(SensorChannel) or set(observed) != set(SensorChannel):
            raise SensorBundleValidationError(
                "every fixed sensor channel must occur exactly once"
            )
        expected_applicability = {
            channel: (
                SensorApplicability.RESOURCE_CONDITIONAL
                if channel is SensorChannel.DEVICE_ACCELERATOR
                else SensorApplicability.ALWAYS
            )
            for channel in SensorChannel
        }
        if any(
            item.applicability is not expected_applicability[item.channel]
            for item in self.channels
        ):
            raise SensorBundleValidationError(
                "only device-accelerator may be resource-conditional in v0.1"
            )
        all_artifacts = [
            artifact
            for item in self.channels
            for artifact in item.evidence_artifact_ids
        ]
        if len(all_artifacts) != len(set(all_artifacts)):
            raise SensorBundleValidationError(
                "evidence artifact IDs must be unique across the bundle"
            )
        object.__setattr__(
            self, "channels", tuple(sorted(self.channels, key=lambda x: x.channel.value))
        )


@dataclass(frozen=True)
class SensorChannelOutcome:
    channel: SensorChannel
    disposition: SensorTerminalDisposition
    evidence_artifact_ids: tuple[str, ...]
    observed_records: int | None
    lost_records: int | None
    reason_code: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.channel, SensorChannel):
            raise SensorBundleValidationError("channel is invalid")
        if not isinstance(self.disposition, SensorTerminalDisposition):
            raise SensorBundleValidationError("terminal disposition is invalid")
        _artifact_ids(self.evidence_artifact_ids)
        _optional_count(self.observed_records, "observed_records")
        _optional_count(self.lost_records, "lost_records")
        if self.reason_code is not None:
            _text(self.reason_code, "reason_code")

        if self.disposition is SensorTerminalDisposition.COLLECTED:
            if self.observed_records is None or self.observed_records < 1:
                raise SensorBundleValidationError(
                    "collected channel requires positive observed records"
                )
            if self.lost_records is None:
                raise SensorBundleValidationError(
                    "collected channel requires an explicit loss count"
                )
            if self.lost_records != 0:
                raise SensorBundleValidationError(
                    "collected channel requires zero lost records"
                )
            if self.reason_code is not None:
                raise SensorBundleValidationError(
                    "collected channel forbids a reason code"
                )
        elif self.disposition is SensorTerminalDisposition.COLLECTED_EMPTY:
            if self.observed_records != 0:
                raise SensorBundleValidationError(
                    "collected-empty channel requires zero observed records"
                )
            if self.lost_records != 0:
                raise SensorBundleValidationError(
                    "collected-empty channel requires zero lost records"
                )
            if self.reason_code is not None:
                raise SensorBundleValidationError(
                    "collected-empty channel forbids a reason code"
                )
        elif self.disposition is SensorTerminalDisposition.NOT_APPLICABLE:
            if self.observed_records != 0:
                raise SensorBundleValidationError(
                    "not-applicable channel requires zero observed records"
                )
            if self.lost_records != 0:
                raise SensorBundleValidationError(
                    "not-applicable channel requires zero lost records"
                )
            if self.reason_code is None:
                raise SensorBundleValidationError(
                    "not-applicable channel requires a reason code"
                )
        else:
            if self.reason_code is None:
                raise SensorBundleValidationError(
                    "failed or unavailable channel requires a reason code"
                )
        object.__setattr__(
            self, "evidence_artifact_ids", tuple(sorted(self.evidence_artifact_ids))
        )


@dataclass(frozen=True)
class SensorBundleOutcome:
    run_id: str
    sensor_bundle_plan_sha256: str
    finished_at_utc: datetime
    channels: tuple[SensorChannelOutcome, ...]
    schema_version: str = SENSOR_BUNDLE_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != SENSOR_BUNDLE_OUTCOME_SCHEMA_V01:
            raise SensorBundleValidationError("unsupported sensor-bundle outcome schema")
        _text(self.run_id, "run_id")
        _digest(self.sensor_bundle_plan_sha256, "sensor_bundle_plan_sha256")
        _utc(self.finished_at_utc, "finished_at_utc")
        if not isinstance(self.channels, tuple) or not all(
            isinstance(item, SensorChannelOutcome) for item in self.channels
        ):
            raise SensorBundleValidationError("channel outcomes are invalid")
        observed = [item.channel for item in self.channels]
        if len(observed) != len(SensorChannel) or set(observed) != set(SensorChannel):
            raise SensorBundleValidationError(
                "every fixed sensor channel must terminate exactly once"
            )
        object.__setattr__(
            self, "channels", tuple(sorted(self.channels, key=lambda x: x.channel.value))
        )


@dataclass(frozen=True)
class SensorBundleQualification:
    run_id: str
    sensor_bundle_plan_sha256: str
    sensor_bundle_outcome_sha256: str
    qualified: bool
    failure_codes: tuple[str, ...]
    schema_version: str = SENSOR_BUNDLE_QUALIFICATION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != SENSOR_BUNDLE_QUALIFICATION_SCHEMA_V01:
            raise SensorBundleValidationError("unsupported qualification schema")
        _text(self.run_id, "run_id")
        _digest(self.sensor_bundle_plan_sha256, "sensor_bundle_plan_sha256")
        _digest(self.sensor_bundle_outcome_sha256, "sensor_bundle_outcome_sha256")
        if not isinstance(self.qualified, bool):
            raise SensorBundleValidationError("qualified must be bool")
        if (
            not isinstance(self.failure_codes, tuple)
            or any(not isinstance(item, str) or not item for item in self.failure_codes)
            or tuple(sorted(set(self.failure_codes))) != self.failure_codes
        ):
            raise SensorBundleValidationError(
                "failure codes must be unique and ordered"
            )
        if self.qualified == bool(self.failure_codes):
            raise SensorBundleValidationError(
                "qualification and failure codes disagree"
            )


def qualify_sensor_bundle_outcome(
    plan: SensorBundlePlan,
    plan_sha256: str,
    outcome: SensorBundleOutcome,
    outcome_sha256: str,
) -> SensorBundleQualification:
    """Require complete, predeclared coverage before a run may be analysed."""

    if not isinstance(plan, SensorBundlePlan):
        raise TypeError("plan must be SensorBundlePlan")
    if not isinstance(outcome, SensorBundleOutcome):
        raise TypeError("outcome must be SensorBundleOutcome")
    _digest(plan_sha256, "plan_sha256")
    _digest(outcome_sha256, "outcome_sha256")
    if outcome.sensor_bundle_plan_sha256 != plan_sha256:
        raise SensorBundleValidationError("outcome plan digest disagrees")
    planned = {item.channel: item for item in plan.channels}
    failures: list[str] = []
    for terminal in outcome.channels:
        declared = planned[terminal.channel]
        if terminal.evidence_artifact_ids != declared.evidence_artifact_ids:
            raise SensorBundleValidationError(
                f"{terminal.channel.value} evidence artifact accounting disagrees"
            )
        if terminal.disposition is SensorTerminalDisposition.NOT_APPLICABLE:
            if declared.applicability is SensorApplicability.ALWAYS:
                failures.append(
                    f"{terminal.channel.value}-not-applicable-for-always-channel"
                )
        elif terminal.disposition in (
            SensorTerminalDisposition.UNAVAILABLE,
            SensorTerminalDisposition.FAILED,
        ):
            failures.append(
                f"{terminal.channel.value}-{terminal.disposition.value}"
            )
    ordered = tuple(sorted(failures))
    return SensorBundleQualification(
        run_id=outcome.run_id,
        sensor_bundle_plan_sha256=plan_sha256,
        sensor_bundle_outcome_sha256=outcome_sha256,
        qualified=not ordered,
        failure_codes=ordered,
    )
