"""Canonical JSON codec for pilot harness transition records."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Mapping

from ..schemas.pilot_harness import (
    PILOT_HARNESS_TRANSITION_SCHEMA_V01,
    PILOT_HARNESS_TRANSITION_SCHEMA_V02,
    PilotHarnessPhase,
    PilotHarnessTransition,
    PilotHarnessTransitionValidationError,
)


class PilotHarnessTransitionDecodeError(ValueError):
    """Raised when bytes are not one canonical harness transition."""


_FIELDS_V01 = {
    "boot_id",
    "collector_context_sha256",
    "collector_terminal_sha256",
    "created_at_utc",
    "failure_code",
    "failure_evidence_sha256",
    "harness_pid",
    "job_id",
    "job_verification_sha256",
    "node_name",
    "nonce",
    "phase",
    "plan_sha256",
    "previous_record_sha256",
    "process_start_ticks",
    "publication_fs_uid",
    "run_id",
    "run_outcome_sha256",
    "schema_version",
    "sequence_number",
    "step_id",
    "step_verification_sha256",
    "verified_job_uid",
    "workload_completion_sha256",
}
_FIELDS_V02 = _FIELDS_V01 | {"invocation_evidence_sha256"}


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _data(value: PilotHarnessTransition) -> dict[str, object]:
    data = {
        "boot_id": value.boot_id,
        "collector_context_sha256": value.collector_context_sha256,
        "collector_terminal_sha256": value.collector_terminal_sha256,
        "created_at_utc": _timestamp(value.created_at_utc),
        "failure_code": value.failure_code,
        "failure_evidence_sha256": value.failure_evidence_sha256,
        "harness_pid": value.harness_pid,
        "job_id": value.job_id,
        "job_verification_sha256": value.job_verification_sha256,
        "node_name": value.node_name,
        "nonce": value.nonce,
        "phase": value.phase.value,
        "plan_sha256": value.plan_sha256,
        "previous_record_sha256": value.previous_record_sha256,
        "process_start_ticks": value.process_start_ticks,
        "publication_fs_uid": value.publication_fs_uid,
        "run_id": value.run_id,
        "run_outcome_sha256": value.run_outcome_sha256,
        "schema_version": value.schema_version,
        "sequence_number": value.sequence_number,
        "step_id": value.step_id,
        "step_verification_sha256": value.step_verification_sha256,
        "verified_job_uid": value.verified_job_uid,
        "workload_completion_sha256": value.workload_completion_sha256,
    }
    if value.schema_version == PILOT_HARNESS_TRANSITION_SCHEMA_V02:
        data["invocation_evidence_sha256"] = value.invocation_evidence_sha256
    return data


def encode_pilot_harness_transition(value: PilotHarnessTransition) -> bytes:
    if not isinstance(value, PilotHarnessTransition):
        raise TypeError("value must be a PilotHarnessTransition")
    return (
        json.dumps(
            _data(value),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _timestamp_value(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise PilotHarnessTransitionDecodeError("timestamp is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise PilotHarnessTransitionDecodeError("timestamp is invalid") from exc
    if _timestamp(parsed) != value:
        raise PilotHarnessTransitionDecodeError("timestamp is not canonical")
    return parsed


def decode_pilot_harness_transition(payload: bytes) -> PilotHarnessTransition:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        item: Any = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessTransitionDecodeError("transition JSON is invalid") from exc
    if not isinstance(item, Mapping):
        raise PilotHarnessTransitionDecodeError("transition fields are not exact")
    schema_version = item.get("schema_version")
    expected_fields = (
        _FIELDS_V01
        if schema_version == PILOT_HARNESS_TRANSITION_SCHEMA_V01
        else _FIELDS_V02
        if schema_version == PILOT_HARNESS_TRANSITION_SCHEMA_V02
        else None
    )
    if expected_fields is None or set(item) != expected_fields:
        raise PilotHarnessTransitionDecodeError("transition fields are not exact")
    try:
        record = PilotHarnessTransition(
            run_id=item["run_id"],
            run_outcome_sha256=item["run_outcome_sha256"],
            nonce=item["nonce"],
            plan_sha256=item["plan_sha256"],
            sequence_number=item["sequence_number"],
            phase=PilotHarnessPhase(item["phase"]),
            created_at_utc=_timestamp_value(item["created_at_utc"]),
            node_name=item["node_name"],
            boot_id=item["boot_id"],
            harness_pid=item["harness_pid"],
            process_start_ticks=item["process_start_ticks"],
            previous_record_sha256=item["previous_record_sha256"],
            job_id=item["job_id"],
            job_verification_sha256=item["job_verification_sha256"],
            step_id=item["step_id"],
            step_verification_sha256=item["step_verification_sha256"],
            invocation_evidence_sha256=item.get("invocation_evidence_sha256"),
            workload_completion_sha256=item["workload_completion_sha256"],
            verified_job_uid=item["verified_job_uid"],
            publication_fs_uid=item["publication_fs_uid"],
            collector_context_sha256=item["collector_context_sha256"],
            collector_terminal_sha256=item["collector_terminal_sha256"],
            failure_code=item["failure_code"],
            failure_evidence_sha256=item["failure_evidence_sha256"],
            schema_version=item["schema_version"],
        )
    except (PilotHarnessTransitionValidationError, TypeError, ValueError) as exc:
        raise PilotHarnessTransitionDecodeError("transition is invalid") from exc
    if encode_pilot_harness_transition(record) != payload:
        raise PilotHarnessTransitionDecodeError("transition JSON is not canonical")
    return record
