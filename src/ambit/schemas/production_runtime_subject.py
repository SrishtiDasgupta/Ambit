"""Strong production identity for one measured runtime subject."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath


PRODUCTION_RUNTIME_SUBJECT_SCHEMA_V01 = "ambit.production-runtime-subject/v0.1"

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_LIFETIME_IDENTITY = re.compile(r"^process-lifetime-sha256:[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class ProductionRuntimeSubjectValidationError(ValueError):
    """Raised when a runtime subject is weak, unsafe, or inconsistent."""


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ProductionRuntimeSubjectValidationError(f"{field} must be positive")


def _text(value: object, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or "\x00" in value
    ):
        raise ProductionRuntimeSubjectValidationError(
            f"{field} must be non-empty canonical text"
        )


def _absolute_path(value: object, field: str, *, allow_root: bool) -> None:
    if not isinstance(value, str):
        raise ProductionRuntimeSubjectValidationError(
            f"{field} must be canonical and absolute"
        )
    path = PurePosixPath(value)
    if (
        not path.is_absolute()
        or (not allow_root and value == "/")
        or value != path.as_posix()
        or ".." in path.parts
    ):
        raise ProductionRuntimeSubjectValidationError(
            f"{field} must be canonical and absolute"
        )


def derive_process_lifetime_identity(
    *, boot_id: str, tgid: int, process_start_ticks: int
) -> str:
    """Derive the stable identity of one Linux process lifetime."""

    try:
        parsed = uuid.UUID(boot_id)
    except (TypeError, ValueError) as exc:
        raise ProductionRuntimeSubjectValidationError(
            "boot_id must be a canonical UUID"
        ) from exc
    if str(parsed) != boot_id:
        raise ProductionRuntimeSubjectValidationError(
            "boot_id must be a canonical UUID"
        )
    _positive(tgid, "tgid")
    _positive(process_start_ticks, "process_start_ticks")
    material = f"{boot_id}\0{tgid}\0{process_start_ticks}".encode("ascii")
    return f"process-lifetime-sha256:{hashlib.sha256(material).hexdigest()}"


@dataclass(frozen=True)
class ProductionRuntimeSubject:
    """One process lifetime bound to its scheduler and kernel scope."""

    run_id: str
    cluster_name: str
    job_id: int
    step_id: str
    node_name: str
    boot_id: str
    pid: int
    tgid: int
    process_start_ticks: int
    cgroup_path: str
    cgroup_id: int
    executable_sha256: str
    process_lifetime_identity: str
    schema_version: str = PRODUCTION_RUNTIME_SUBJECT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_RUNTIME_SUBJECT_SCHEMA_V01:
            raise ProductionRuntimeSubjectValidationError("unsupported schema")
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionRuntimeSubjectValidationError("run_id is invalid")
        for field in ("cluster_name", "step_id", "node_name"):
            _text(getattr(self, field), field)
        _positive(self.job_id, "job_id")
        if not self.step_id.startswith(f"{self.job_id}."):
            raise ProductionRuntimeSubjectValidationError(
                "step_id must belong to job_id"
            )
        try:
            parsed_boot_id = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise ProductionRuntimeSubjectValidationError(
                "boot_id must be a canonical UUID"
            ) from exc
        if str(parsed_boot_id) != self.boot_id:
            raise ProductionRuntimeSubjectValidationError(
                "boot_id must be a canonical UUID"
            )
        for field in ("pid", "tgid", "process_start_ticks", "cgroup_id"):
            _positive(getattr(self, field), field)
        _absolute_path(self.cgroup_path, "cgroup_path", allow_root=False)
        if (
            not isinstance(self.executable_sha256, str)
            or _DIGEST.fullmatch(self.executable_sha256) is None
        ):
            raise ProductionRuntimeSubjectValidationError(
                "executable_sha256 must be SHA-256"
            )
        if (
            not isinstance(self.process_lifetime_identity, str)
            or _LIFETIME_IDENTITY.fullmatch(self.process_lifetime_identity) is None
        ):
            raise ProductionRuntimeSubjectValidationError(
                "process_lifetime_identity is invalid"
            )
        expected = derive_process_lifetime_identity(
            boot_id=self.boot_id,
            tgid=self.tgid,
            process_start_ticks=self.process_start_ticks,
        )
        if self.process_lifetime_identity != expected:
            raise ProductionRuntimeSubjectValidationError(
                "process_lifetime_identity disagrees with lifetime facts"
            )
