"""Canonical final evidence index for one completed pilot harness run."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V01,
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
    PilotHarnessTransition,
)
from .storage.json_pilot_harness import encode_pilot_harness_transition


PILOT_HARNESS_OUTCOME_SCHEMA_V01 = "ambit.pilot-harness-outcome/v0.1"
PILOT_HARNESS_OUTCOME_SCHEMA_V02 = "ambit.pilot-harness-outcome/v0.2"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_FIELDS_V01 = {
    "collector_context_sha256",
    "collector_sealed_transition_sha256",
    "collector_terminal_sha256",
    "completed_at_utc",
    "deployment_plan_sha256",
    "job_id",
    "job_verification_sha256",
    "node_name",
    "nonce",
    "run_id",
    "schema_version",
    "step_id",
    "step_verification_sha256",
    "workload_completion_sha256",
}
_FIELDS_V02 = _FIELDS_V01 | {"invocation_evidence_sha256"}


class PilotHarnessOutcomeError(ValueError):
    """Raised when a final pilot outcome is incomplete or ambiguous."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotHarnessOutcomeError(f"{field} is not a SHA-256 digest")


@dataclass(frozen=True)
class PilotHarnessOutcome:
    run_id: str
    nonce: str
    deployment_plan_sha256: str
    collector_sealed_transition_sha256: str
    job_id: int
    step_id: str
    node_name: str
    job_verification_sha256: str
    collector_context_sha256: str
    step_verification_sha256: str
    workload_completion_sha256: str
    collector_terminal_sha256: str
    completed_at_utc: datetime
    invocation_evidence_sha256: str | None = None
    schema_version: str = PILOT_HARNESS_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id:
            raise PilotHarnessOutcomeError("run_id must be non-empty")
        for field in (
            "nonce",
            "deployment_plan_sha256",
            "collector_sealed_transition_sha256",
            "job_verification_sha256",
            "collector_context_sha256",
            "step_verification_sha256",
            "workload_completion_sha256",
            "collector_terminal_sha256",
        ):
            _digest(getattr(self, field), field)
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise PilotHarnessOutcomeError("job_id must be positive")
        if not isinstance(self.step_id, str) or not self.step_id.startswith(f"{self.job_id}."):
            raise PilotHarnessOutcomeError("step_id does not belong to job_id")
        if not isinstance(self.node_name, str) or not self.node_name:
            raise PilotHarnessOutcomeError("node_name must be non-empty")
        if (
            not isinstance(self.completed_at_utc, datetime)
            or self.completed_at_utc.tzinfo is None
            or self.completed_at_utc.utcoffset() != timezone.utc.utcoffset(None)
        ):
            raise PilotHarnessOutcomeError("completed_at_utc must be UTC")
        if self.schema_version not in (
            PILOT_HARNESS_OUTCOME_SCHEMA_V01,
            PILOT_HARNESS_OUTCOME_SCHEMA_V02,
        ):
            raise PilotHarnessOutcomeError("schema_version is invalid")
        if self.schema_version == PILOT_HARNESS_OUTCOME_SCHEMA_V01:
            if self.invocation_evidence_sha256 is not None:
                raise PilotHarnessOutcomeError(
                    "v0.1 cannot claim invocation qualification"
                )
        else:
            _digest(
                self.invocation_evidence_sha256,
                "invocation_evidence_sha256",
            )


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _data(value: PilotHarnessOutcome) -> dict[str, object]:
    data = {
        "collector_context_sha256": value.collector_context_sha256,
        "collector_sealed_transition_sha256": value.collector_sealed_transition_sha256,
        "collector_terminal_sha256": value.collector_terminal_sha256,
        "completed_at_utc": _timestamp(value.completed_at_utc),
        "deployment_plan_sha256": value.deployment_plan_sha256,
        "job_id": value.job_id,
        "job_verification_sha256": value.job_verification_sha256,
        "node_name": value.node_name,
        "nonce": value.nonce,
        "run_id": value.run_id,
        "schema_version": value.schema_version,
        "step_id": value.step_id,
        "step_verification_sha256": value.step_verification_sha256,
        "workload_completion_sha256": value.workload_completion_sha256,
    }
    if value.schema_version == PILOT_HARNESS_OUTCOME_SCHEMA_V02:
        data["invocation_evidence_sha256"] = value.invocation_evidence_sha256
    return data


def encode_pilot_harness_outcome(value: PilotHarnessOutcome) -> bytes:
    if not isinstance(value, PilotHarnessOutcome):
        raise TypeError("value must be a PilotHarnessOutcome")
    return (json.dumps(_data(value), allow_nan=False, ensure_ascii=False,
                       separators=(",", ":"), sort_keys=True) + "\n").encode()


def decode_pilot_harness_outcome(payload: bytes) -> PilotHarnessOutcome:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        data: Any = json.loads(payload)
        if not isinstance(data, Mapping):
            raise PilotHarnessOutcomeError("outcome fields are not exact")
        schema_version = data.get("schema_version")
        expected_fields = (
            _FIELDS_V01
            if schema_version == PILOT_HARNESS_OUTCOME_SCHEMA_V01
            else _FIELDS_V02
            if schema_version == PILOT_HARNESS_OUTCOME_SCHEMA_V02
            else None
        )
        if expected_fields is None or set(data) != expected_fields:
            raise PilotHarnessOutcomeError("outcome fields are not exact")
        timestamp = data["completed_at_utc"]
        if not isinstance(timestamp, str) or not timestamp.endswith("Z"):
            raise PilotHarnessOutcomeError("outcome timestamp is invalid")
        value = PilotHarnessOutcome(
            run_id=data["run_id"], nonce=data["nonce"],
            deployment_plan_sha256=data["deployment_plan_sha256"],
            collector_sealed_transition_sha256=data["collector_sealed_transition_sha256"],
            job_id=data["job_id"], step_id=data["step_id"], node_name=data["node_name"],
            job_verification_sha256=data["job_verification_sha256"],
            collector_context_sha256=data["collector_context_sha256"],
            step_verification_sha256=data["step_verification_sha256"],
            workload_completion_sha256=data["workload_completion_sha256"],
            collector_terminal_sha256=data["collector_terminal_sha256"],
            completed_at_utc=datetime.fromisoformat(timestamp[:-1] + "+00:00"),
            invocation_evidence_sha256=data.get("invocation_evidence_sha256"),
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise PilotHarnessOutcomeError("outcome is invalid") from exc
    if encode_pilot_harness_outcome(value) != payload:
        raise PilotHarnessOutcomeError("outcome is not canonical")
    return value


def build_pilot_harness_outcome(
    plan: PilotHarnessDeploymentPlan,
    sealed: PilotHarnessTransition,
    completed_at_utc: datetime,
) -> PilotHarnessOutcome:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(sealed, PilotHarnessTransition):
        raise TypeError("sealed must be a PilotHarnessTransition")
    required = (
        sealed.job_id, sealed.step_id, sealed.job_verification_sha256,
        sealed.collector_context_sha256, sealed.step_verification_sha256,
        sealed.workload_completion_sha256, sealed.collector_terminal_sha256,
    )
    if (
        sealed.phase is not PilotHarnessPhase.COLLECTOR_SEALED
        or sealed.run_id != plan.run_id
        or sealed.nonce != plan.nonce
        or sealed.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or any(value is None for value in required)
        or completed_at_utc < sealed.created_at_utc
    ):
        raise PilotHarnessOutcomeError("collector-sealed transition is not bound to plan")
    return PilotHarnessOutcome(
        run_id=plan.run_id, nonce=plan.nonce,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(plan),
        collector_sealed_transition_sha256=hashlib.sha256(
            encode_pilot_harness_transition(sealed)
        ).hexdigest(),
        job_id=sealed.job_id, step_id=sealed.step_id, node_name=sealed.node_name,
        job_verification_sha256=sealed.job_verification_sha256,
        collector_context_sha256=sealed.collector_context_sha256,
        step_verification_sha256=sealed.step_verification_sha256,
        workload_completion_sha256=sealed.workload_completion_sha256,
        collector_terminal_sha256=sealed.collector_terminal_sha256,
        completed_at_utc=completed_at_utc,
        invocation_evidence_sha256=sealed.invocation_evidence_sha256,
        schema_version=(
            PILOT_HARNESS_OUTCOME_SCHEMA_V02
            if sealed.schema_version == PILOT_HARNESS_TRANSITION_SCHEMA_V02
            else PILOT_HARNESS_OUTCOME_SCHEMA_V01
        ),
    )
