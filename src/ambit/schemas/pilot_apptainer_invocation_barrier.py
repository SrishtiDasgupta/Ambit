"""Frozen rendezvous records for one qualified Apptainer invocation."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


PILOT_APPTAINER_INVOCATION_BARRIER_SCHEMA_V01 = (
    "ambit.pilot-apptainer-invocation-barrier/v0.1"
)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_INVOCATION_ID = re.compile(r"^apptainer-invocation-sha256:[0-9a-f]{64}$")


class PilotApptainerInvocationBarrierError(ValueError):
    """Raised when an invocation rendezvous record is malformed."""


class ApptainerInvocationBarrierRecordType(str, enum.Enum):
    READY = "invocation-ready"
    RELEASE = "invocation-release"


@dataclass(frozen=True)
class ApptainerInvocationBarrierRecord:
    record_type: ApptainerInvocationBarrierRecordType
    run_id: str
    nonce: str
    invocation_ordinal: int
    sif_sha256: str
    command_argv_sha256: str
    invocation_identity: str | None = None
    schema_version: str = PILOT_APPTAINER_INVOCATION_BARRIER_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.record_type, ApptainerInvocationBarrierRecordType):
            raise PilotApptainerInvocationBarrierError("record_type is invalid")
        if not isinstance(self.run_id, str) or not _RUN_ID.fullmatch(self.run_id):
            raise PilotApptainerInvocationBarrierError("run_id is invalid")
        if not isinstance(self.nonce, str) or not _DIGEST.fullmatch(self.nonce):
            raise PilotApptainerInvocationBarrierError("nonce is invalid")
        if (
            isinstance(self.invocation_ordinal, bool)
            or not isinstance(self.invocation_ordinal, int)
            or self.invocation_ordinal < 1
        ):
            raise PilotApptainerInvocationBarrierError(
                "invocation_ordinal must be positive"
            )
        for field in ("sif_sha256", "command_argv_sha256"):
            value = getattr(self, field)
            if not isinstance(value, str) or not _DIGEST.fullmatch(value):
                raise PilotApptainerInvocationBarrierError(f"{field} is invalid")
        if self.schema_version != PILOT_APPTAINER_INVOCATION_BARRIER_SCHEMA_V01:
            raise PilotApptainerInvocationBarrierError("schema_version is invalid")
        if self.record_type is ApptainerInvocationBarrierRecordType.READY:
            if self.invocation_identity is not None:
                raise PilotApptainerInvocationBarrierError(
                    "ready record cannot claim invocation identity"
                )
        elif (
            not isinstance(self.invocation_identity, str)
            or not _INVOCATION_ID.fullmatch(self.invocation_identity)
        ):
            raise PilotApptainerInvocationBarrierError(
                "release requires a qualified invocation identity"
            )
