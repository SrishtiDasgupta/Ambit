"""Immutable declaration of the one Apptainer invocation a pilot may release."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

from .pilot_apptainer_invocation import hash_command_argv


PILOT_APPTAINER_INVOCATION_PLAN_SCHEMA_V01 = (
    "ambit.pilot-apptainer-invocation-plan/v0.1"
)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class PilotApptainerInvocationPlanError(ValueError):
    """Raised when a declared invocation is incomplete or ambiguous."""


@dataclass(frozen=True)
class PilotApptainerInvocationPlan:
    run_id: str
    nonce: str
    invocation_ordinal: int
    sif_sha256: str
    witness_sha256: str
    worker_argv: tuple[str, ...]
    schema_version: str = PILOT_APPTAINER_INVOCATION_PLAN_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not _RUN_ID.fullmatch(self.run_id):
            raise PilotApptainerInvocationPlanError("run_id is invalid")
        for field in ("nonce", "sif_sha256", "witness_sha256"):
            value = getattr(self, field)
            if not isinstance(value, str) or not _DIGEST.fullmatch(value):
                raise PilotApptainerInvocationPlanError(f"{field} is invalid")
        if (
            isinstance(self.invocation_ordinal, bool)
            or not isinstance(self.invocation_ordinal, int)
            or self.invocation_ordinal < 1
        ):
            raise PilotApptainerInvocationPlanError(
                "invocation_ordinal must be positive"
            )
        try:
            hash_command_argv(self.worker_argv)
        except (TypeError, ValueError) as exc:
            raise PilotApptainerInvocationPlanError("worker_argv is invalid") from exc
        if not self.worker_argv[0].startswith("/"):
            raise PilotApptainerInvocationPlanError(
                "worker executable must be an absolute path"
            )
        if self.schema_version != PILOT_APPTAINER_INVOCATION_PLAN_SCHEMA_V01:
            raise PilotApptainerInvocationPlanError("schema_version is invalid")

    @property
    def command_argv_sha256(self) -> str:
        return hash_command_argv(self.worker_argv)


def encode_pilot_apptainer_invocation_plan(
    value: PilotApptainerInvocationPlan,
) -> bytes:
    if not isinstance(value, PilotApptainerInvocationPlan):
        raise TypeError("value must be a PilotApptainerInvocationPlan")
    data = {
        "command_argv_sha256": value.command_argv_sha256,
        "invocation_ordinal": value.invocation_ordinal,
        "nonce": value.nonce,
        "run_id": value.run_id,
        "schema_version": value.schema_version,
        "sif_sha256": value.sif_sha256,
        "witness_sha256": value.witness_sha256,
        "worker_argv": list(value.worker_argv),
    }
    return (
        json.dumps(
            data,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def pilot_apptainer_invocation_plan_sha256(
    value: PilotApptainerInvocationPlan,
) -> str:
    return hashlib.sha256(encode_pilot_apptainer_invocation_plan(value)).hexdigest()
