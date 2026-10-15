"""Production-only workload readiness and release contract."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath

from .production_runtime_subject import ProductionRuntimeSubject
from .sensor_bundle import SensorChannel


PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01 = (
    "ambit.production-workload-barrier/v0.1"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class ProductionWorkloadBarrierValidationError(ValueError):
    """Raised when production readiness or release is incomplete."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionWorkloadBarrierValidationError(
            f"{field} must be SHA-256"
        )


def _run_id(value: object) -> None:
    if not isinstance(value, str) or _RUN_ID.fullmatch(value) is None:
        raise ProductionWorkloadBarrierValidationError("run_id is invalid")


def _utc(value: object) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise ProductionWorkloadBarrierValidationError(
            "created_at_utc must use UTC"
        )


def derive_command_argv_sha256(command_argv: tuple[str, ...]) -> str:
    """Hash a canonical argv array without shell interpretation."""

    _command_argv(command_argv)
    payload = (
        json.dumps(
            list(command_argv),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _command_argv(value: object) -> None:
    if (
        not isinstance(value, tuple)
        or not value
        or any(
            not isinstance(item, str)
            or "\x00" in item
            or not item.isascii()
            for item in value
        )
        or not value[0]
    ):
        raise ProductionWorkloadBarrierValidationError(
            "command_argv must be a non-empty safe tuple"
        )
    executable = PurePosixPath(value[0])
    if not executable.is_absolute() or executable.as_posix() != value[0]:
        raise ProductionWorkloadBarrierValidationError(
            "command_argv executable must be canonical and absolute"
        )


@dataclass(frozen=True)
class ProductionChannelPrecondition:
    """One channel-specific pre-release evidence digest."""

    channel: SensorChannel
    evidence_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.channel, SensorChannel):
            raise ProductionWorkloadBarrierValidationError("channel is invalid")
        _digest(self.evidence_sha256, "evidence_sha256")


@dataclass(frozen=True)
class ProductionWorkloadReady:
    """Worker identity published before any measured workload operation."""

    run_id: str
    nonce: str
    created_at_utc: datetime
    subject: ProductionRuntimeSubject
    sif_sha256: str
    command_argv_sha256: str
    schema_version: str = PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01:
            raise ProductionWorkloadBarrierValidationError("unsupported schema")
        _run_id(self.run_id)
        _digest(self.nonce, "nonce")
        _utc(self.created_at_utc)
        if not isinstance(self.subject, ProductionRuntimeSubject):
            raise ProductionWorkloadBarrierValidationError("subject is invalid")
        if self.subject.run_id != self.run_id:
            raise ProductionWorkloadBarrierValidationError(
                "subject run_id disagrees"
            )
        _digest(self.sif_sha256, "sif_sha256")
        _digest(self.command_argv_sha256, "command_argv_sha256")


@dataclass(frozen=True)
class ProductionWorkloadRelease:
    """Trusted release after all seven channel preconditions exist."""

    run_id: str
    nonce: str
    created_at_utc: datetime
    subject_sha256: str
    compatibility_epoch_id: str
    compatibility_manifest_sha256: str
    sif_sha256: str
    command_argv: tuple[str, ...]
    command_argv_sha256: str
    channel_preconditions: tuple[ProductionChannelPrecondition, ...]
    schema_version: str = PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01:
            raise ProductionWorkloadBarrierValidationError("unsupported schema")
        _run_id(self.run_id)
        _digest(self.nonce, "nonce")
        _utc(self.created_at_utc)
        _digest(self.subject_sha256, "subject_sha256")
        if (
            not isinstance(self.compatibility_epoch_id, str)
            or _EPOCH.fullmatch(self.compatibility_epoch_id) is None
        ):
            raise ProductionWorkloadBarrierValidationError(
                "compatibility_epoch_id is invalid"
            )
        _digest(
            self.compatibility_manifest_sha256,
            "compatibility_manifest_sha256",
        )
        _digest(self.sif_sha256, "sif_sha256")
        _command_argv(self.command_argv)
        _digest(self.command_argv_sha256, "command_argv_sha256")
        if self.command_argv_sha256 != derive_command_argv_sha256(
            self.command_argv
        ):
            raise ProductionWorkloadBarrierValidationError(
                "command_argv_sha256 disagrees with command_argv"
            )
        if (
            not isinstance(self.channel_preconditions, tuple)
            or any(
                not isinstance(item, ProductionChannelPrecondition)
                for item in self.channel_preconditions
            )
            or tuple(item.channel for item in self.channel_preconditions)
            != tuple(SensorChannel)
        ):
            raise ProductionWorkloadBarrierValidationError(
                "channel preconditions must contain every channel exactly once in frozen order"
            )
