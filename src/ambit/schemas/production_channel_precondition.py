"""Canonical evidence receipt for one production release precondition."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath

from .sensor_bundle import SensorChannel


PRODUCTION_CHANNEL_PRECONDITION_SCHEMA_V01 = (
    "ambit.production-channel-precondition/v0.1"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_ARTIFACT_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")


class ProductionChannelPreconditionValidationError(ValueError):
    """Raised when a release precondition is incomplete or ambiguous."""


class ProductionChannelPreconditionKind(str, enum.Enum):
    EVENT_STREAM_READY = "event-stream-ready"
    SNAPSHOT_OBSERVED = "snapshot-observed"
    SCHEDULER_STEP_OBSERVED = "scheduler-step-observed"
    INVOCATION_OBSERVED = "invocation-observed"
    APPLICABILITY_OBSERVED = "applicability-observed"


PRODUCTION_CHANNEL_PRECONDITION_KIND_BY_CHANNEL = {
    SensorChannel.PROCESS_LIFECYCLE: (
        ProductionChannelPreconditionKind.EVENT_STREAM_READY
    ),
    SensorChannel.FILESYSTEM: ProductionChannelPreconditionKind.EVENT_STREAM_READY,
    SensorChannel.NETWORK_SERVICE: (
        ProductionChannelPreconditionKind.EVENT_STREAM_READY
    ),
    SensorChannel.CREDENTIAL_CONTEXT: (
        ProductionChannelPreconditionKind.SNAPSHOT_OBSERVED
    ),
    SensorChannel.SLURM: (
        ProductionChannelPreconditionKind.SCHEDULER_STEP_OBSERVED
    ),
    SensorChannel.APPTAINER: (
        ProductionChannelPreconditionKind.INVOCATION_OBSERVED
    ),
    SensorChannel.DEVICE_ACCELERATOR: (
        ProductionChannelPreconditionKind.APPLICABILITY_OBSERVED
    ),
}


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionChannelPreconditionValidationError(
            f"{field} must be SHA-256"
        )


@dataclass(frozen=True)
class ProductionChannelPreconditionArtifact:
    """One immutable live artifact inspected before release."""

    artifact_id: str
    relative_path: str
    size_bytes: int
    sha256: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.artifact_id, str)
            or _ARTIFACT_ID.fullmatch(self.artifact_id) is None
        ):
            raise ProductionChannelPreconditionValidationError(
                "artifact_id is invalid"
            )
        if not isinstance(self.relative_path, str):
            raise ProductionChannelPreconditionValidationError(
                "relative_path must be canonical"
            )
        path = PurePosixPath(self.relative_path)
        if (
            not self.relative_path
            or path.is_absolute()
            or ".." in path.parts
            or path.as_posix() != self.relative_path
        ):
            raise ProductionChannelPreconditionValidationError(
                "relative_path must be canonical"
            )
        if (
            isinstance(self.size_bytes, bool)
            or not isinstance(self.size_bytes, int)
            or self.size_bytes < 0
        ):
            raise ProductionChannelPreconditionValidationError(
                "size_bytes must be non-negative"
            )
        _digest(self.sha256, "sha256")


@dataclass(frozen=True)
class ProductionChannelPreconditionReceipt:
    """Verified live precondition bound to one admitted runtime subject."""

    run_id: str
    created_at_utc: datetime
    channel: SensorChannel
    kind: ProductionChannelPreconditionKind
    subject_sha256: str
    compatibility_epoch_id: str
    compatibility_manifest_sha256: str
    channel_implementation_sha256: str
    channel_configuration_sha256: str
    qualification_evidence_sha256: str
    verifier_implementation_sha256: str
    artifacts: tuple[ProductionChannelPreconditionArtifact, ...]
    schema_version: str = PRODUCTION_CHANNEL_PRECONDITION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_CHANNEL_PRECONDITION_SCHEMA_V01:
            raise ProductionChannelPreconditionValidationError(
                "unsupported schema"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionChannelPreconditionValidationError("run_id is invalid")
        if (
            not isinstance(self.created_at_utc, datetime)
            or self.created_at_utc.tzinfo is None
            or self.created_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.created_at_utc)
        ):
            raise ProductionChannelPreconditionValidationError(
                "created_at_utc must use UTC"
            )
        if not isinstance(self.channel, SensorChannel):
            raise ProductionChannelPreconditionValidationError("channel is invalid")
        if (
            not isinstance(self.kind, ProductionChannelPreconditionKind)
            or PRODUCTION_CHANNEL_PRECONDITION_KIND_BY_CHANNEL.get(self.channel)
            is not self.kind
        ):
            raise ProductionChannelPreconditionValidationError(
                "kind disagrees with channel"
            )
        _digest(self.subject_sha256, "subject_sha256")
        if (
            not isinstance(self.compatibility_epoch_id, str)
            or _EPOCH.fullmatch(self.compatibility_epoch_id) is None
        ):
            raise ProductionChannelPreconditionValidationError(
                "compatibility_epoch_id is invalid"
            )
        for field in (
            "compatibility_manifest_sha256",
            "channel_implementation_sha256",
            "channel_configuration_sha256",
            "qualification_evidence_sha256",
            "verifier_implementation_sha256",
        ):
            _digest(getattr(self, field), field)
        if (
            not isinstance(self.artifacts, tuple)
            or not self.artifacts
            or any(
                not isinstance(item, ProductionChannelPreconditionArtifact)
                for item in self.artifacts
            )
        ):
            raise ProductionChannelPreconditionValidationError(
                "artifacts must be non-empty artifact records"
            )
        artifact_ids = tuple(item.artifact_id for item in self.artifacts)
        paths = tuple(item.relative_path for item in self.artifacts)
        if len(set(artifact_ids)) != len(artifact_ids) or len(set(paths)) != len(paths):
            raise ProductionChannelPreconditionValidationError(
                "artifact IDs and paths must be unique"
            )
        object.__setattr__(
            self,
            "artifacts",
            tuple(sorted(self.artifacts, key=lambda item: item.artifact_id)),
        )
