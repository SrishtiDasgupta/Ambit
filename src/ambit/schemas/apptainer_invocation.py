"""Pilot-independent canonical Apptainer invocation observation."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from pathlib import PurePosixPath


APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01 = (
    "ambit.apptainer-invocation-observation/v0.1"
)
APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02 = (
    "ambit.apptainer-invocation-observation/v0.2"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_INVOCATION = re.compile(r"^apptainer-invocation-sha256:[0-9a-f]{64}$")
_PROCESS = re.compile(
    r"^linux-process:[^:]+:[1-9][0-9]*:(?:start:[1-9][0-9]*|fork:[1-9][0-9]*)$"
)
_SOURCE_EVIDENCE_SCHEMAS_V01 = {
    "ambit.pilot-harness-invocation-evidence/v0.1",
}
_SOURCE_EVIDENCE_SCHEMAS_V02 = _SOURCE_EVIDENCE_SCHEMAS_V01 | {
    "ambit.production-apptainer-capture-manifest/v0.1",
    "ambit.production-native-apptainer-invocation/v0.1",
}
_SOURCE_PROJECTION_SCHEMAS = {
    "ambit.pilot-task-process-projection/v0.2",
    "ambit.pilot-task-process-projection/v0.3",
}


class ApptainerInvocationObservationError(ValueError):
    """Raised when a production invocation observation is malformed."""


class ApptainerProcessIdentityStrength(str, enum.Enum):
    VERIFIED_START = "verified-start"
    OBSERVED_BIRTH = "observed-birth"


class ApptainerWorkerBindingKind(str, enum.Enum):
    WITNESS_WORKER_EXEC_CONFIRMED = "witness-worker-exec-confirmed"
    SNAPSHOT_FORK_WORKER_EXEC_CORROBORATED = (
        "snapshot-to-fork-worker-exec-corroborated"
    )


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ApptainerInvocationObservationError(
            f"{field} must be non-empty canonical text"
        )
    return value


def _positive(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ApptainerInvocationObservationError(f"{field} must be positive")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ApptainerInvocationObservationError(
            f"{field} must be a lowercase SHA-256 digest"
        )
    return value


@dataclass(frozen=True)
class ApptainerInvocationObservation:
    run_id: str
    cluster_name: str
    job_id: int
    step_id: str
    node_name: str
    invocation_ordinal: int
    invocation_identity: str
    sif_sha256: str
    command_argv_sha256: str
    witness_process_identity: str
    worker_process_identity: str
    worker_task_identity: str
    worker_exec_sequence: int
    worker_executable_path: str
    process_identity_strength: ApptainerProcessIdentityStrength
    worker_binding: ApptainerWorkerBindingKind
    source_invocation_manifest_sha256: str
    source_process_projection_sha256: str
    source_evidence_schema: str
    source_process_projection_schema: str
    schema_version: str = APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version not in {
            APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01,
            APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
        }:
            raise ApptainerInvocationObservationError("unsupported schema")
        for field in (
            "run_id",
            "cluster_name",
            "step_id",
            "node_name",
            "worker_task_identity",
        ):
            _text(getattr(self, field), field)
        _positive(self.job_id, "job_id")
        _positive(self.invocation_ordinal, "invocation_ordinal")
        _positive(self.worker_exec_sequence, "worker_exec_sequence")
        if not self.step_id.startswith(f"{self.job_id}."):
            raise ApptainerInvocationObservationError(
                "step_id does not belong to job_id"
            )
        if not _INVOCATION.fullmatch(self.invocation_identity):
            raise ApptainerInvocationObservationError(
                "invocation_identity is invalid"
            )
        for field in (
            "sif_sha256",
            "command_argv_sha256",
            "source_invocation_manifest_sha256",
            "source_process_projection_sha256",
        ):
            _digest(getattr(self, field), field)
        for field in ("witness_process_identity", "worker_process_identity"):
            if not _PROCESS.fullmatch(getattr(self, field)):
                raise ApptainerInvocationObservationError(
                    f"{field} is not a strong Linux process identity"
                )
        path = PurePosixPath(self.worker_executable_path)
        if (
            not path.is_absolute()
            or path.as_posix() != self.worker_executable_path
            or ".." in path.parts
        ):
            raise ApptainerInvocationObservationError(
                "worker_executable_path must be canonical and absolute"
            )
        if not isinstance(
            self.process_identity_strength, ApptainerProcessIdentityStrength
        ):
            raise ApptainerInvocationObservationError(
                "process_identity_strength is invalid"
            )
        if not isinstance(self.worker_binding, ApptainerWorkerBindingKind):
            raise ApptainerInvocationObservationError("worker_binding is invalid")
        if (
            self.process_identity_strength
            is ApptainerProcessIdentityStrength.VERIFIED_START
            and (
                self.witness_process_identity != self.worker_process_identity
                or self.worker_binding
                is not ApptainerWorkerBindingKind.WITNESS_WORKER_EXEC_CONFIRMED
            )
        ):
            raise ApptainerInvocationObservationError(
                "verified-start worker binding is inconsistent"
            )
        if (
            self.process_identity_strength
            is ApptainerProcessIdentityStrength.OBSERVED_BIRTH
            and self.worker_binding
            is not ApptainerWorkerBindingKind.SNAPSHOT_FORK_WORKER_EXEC_CORROBORATED
        ):
            raise ApptainerInvocationObservationError(
                "observed-birth worker binding is inconsistent"
            )
        admitted_source_schemas = (
            _SOURCE_EVIDENCE_SCHEMAS_V01
            if self.schema_version == APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01
            else _SOURCE_EVIDENCE_SCHEMAS_V02
        )
        if self.source_evidence_schema not in admitted_source_schemas:
            raise ApptainerInvocationObservationError(
                "source_evidence_schema is not admitted"
            )
        if self.source_process_projection_schema not in _SOURCE_PROJECTION_SCHEMAS:
            raise ApptainerInvocationObservationError(
                "source_process_projection_schema is not admitted"
            )
