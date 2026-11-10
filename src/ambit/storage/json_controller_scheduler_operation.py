"""Canonical JSON codec for controller scheduler operation evidence."""

from __future__ import annotations

import json

from ..schemas.controller_scheduler_operation import (
    CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02,
    ControllerSchedulerOperation,
    ControllerSchedulerOperationError,
    ControllerSchedulerOperationKind,
    ControllerSchedulerOperationOutcome,
)
from ..schemas.operation_records import DecisionSourceType


_FIELDS = {
    "schema_version",
    "run_id",
    "operation_id",
    "source_sequence",
    "source_host",
    "boot_id",
    "clock_domain_id",
    "controller_pid",
    "controller_process_start_ticks",
    "controller_observed_identity",
    "gateway_pid",
    "gateway_process_start_ticks",
    "gateway_observed_identity",
    "decision_source_type",
    "decision_source_identity",
    "operation",
    "scheduler_cluster",
    "target_job_id",
    "command_path",
    "command_sha256",
    "argv",
    "started_monotonic_ns",
    "finished_monotonic_ns",
    "outcome",
    "exit_code",
    "stdout_size_bytes",
    "stdout_sha256",
    "stderr_size_bytes",
    "stderr_sha256",
    "claimed_submitted_job_id",
}


def _document(value: ControllerSchedulerOperation) -> dict[str, object]:
    if not isinstance(value, ControllerSchedulerOperation):
        raise ControllerSchedulerOperationError(
            "value must be a controller scheduler operation"
        )
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "operation_id": value.operation_id,
        "source_sequence": value.source_sequence,
        "source_host": value.source_host,
        "boot_id": value.boot_id,
        "clock_domain_id": value.clock_domain_id,
        "controller_pid": value.controller_pid,
        "controller_process_start_ticks": value.controller_process_start_ticks,
        "controller_observed_identity": value.controller_observed_identity,
        "gateway_pid": value.gateway_pid,
        "gateway_process_start_ticks": value.gateway_process_start_ticks,
        "gateway_observed_identity": value.gateway_observed_identity,
        "decision_source_type": value.decision_source_type.value,
        "decision_source_identity": value.decision_source_identity,
        "operation": value.operation.value,
        "scheduler_cluster": value.scheduler_cluster,
        "target_job_id": value.target_job_id,
        "command_path": value.command_path,
        "command_sha256": value.command_sha256,
        "argv": list(value.argv),
        "started_monotonic_ns": value.started_monotonic_ns,
        "finished_monotonic_ns": value.finished_monotonic_ns,
        "outcome": value.outcome.value,
        "exit_code": value.exit_code,
        "stdout_size_bytes": value.stdout_size_bytes,
        "stdout_sha256": value.stdout_sha256,
        "stderr_size_bytes": value.stderr_size_bytes,
        "stderr_sha256": value.stderr_sha256,
        "claimed_submitted_job_id": value.claimed_submitted_job_id,
    }
    if value.schema_version == CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02:
        document["clock_source"] = value.clock_source
    return document


def encode_controller_scheduler_operation(
    value: ControllerSchedulerOperation,
) -> bytes:
    return (
        json.dumps(
            _document(value),
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_controller_scheduler_operation(
    payload: bytes,
) -> ControllerSchedulerOperation:
    try:
        document = json.loads(payload)
        if not isinstance(document, dict):
            raise ControllerSchedulerOperationError("controller scheduler operation fields are invalid")
        expected = _FIELDS | (
            {"clock_source"}
            if document.get("schema_version") == CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02
            else set()
        )
        if set(document) != expected:
            raise ControllerSchedulerOperationError(
                "controller scheduler operation fields are invalid"
            )
        value = ControllerSchedulerOperation(
            schema_version=document["schema_version"],
            clock_source=document.get("clock_source"),
            run_id=document["run_id"],
            operation_id=document["operation_id"],
            source_sequence=document["source_sequence"],
            source_host=document["source_host"],
            boot_id=document["boot_id"],
            clock_domain_id=document["clock_domain_id"],
            controller_pid=document["controller_pid"],
            controller_process_start_ticks=document[
                "controller_process_start_ticks"
            ],
            controller_observed_identity=document[
                "controller_observed_identity"
            ],
            gateway_pid=document["gateway_pid"],
            gateway_process_start_ticks=document[
                "gateway_process_start_ticks"
            ],
            gateway_observed_identity=document[
                "gateway_observed_identity"
            ],
            decision_source_type=DecisionSourceType(
                document["decision_source_type"]
            ),
            decision_source_identity=document["decision_source_identity"],
            operation=ControllerSchedulerOperationKind(document["operation"]),
            scheduler_cluster=document["scheduler_cluster"],
            target_job_id=document["target_job_id"],
            command_path=document["command_path"],
            command_sha256=document["command_sha256"],
            argv=tuple(document["argv"]),
            started_monotonic_ns=document["started_monotonic_ns"],
            finished_monotonic_ns=document["finished_monotonic_ns"],
            outcome=ControllerSchedulerOperationOutcome(document["outcome"]),
            exit_code=document["exit_code"],
            stdout_size_bytes=document["stdout_size_bytes"],
            stdout_sha256=document["stdout_sha256"],
            stderr_size_bytes=document["stderr_size_bytes"],
            stderr_sha256=document["stderr_sha256"],
            claimed_submitted_job_id=document["claimed_submitted_job_id"],
        )
    except ControllerSchedulerOperationError:
        raise
    except (TypeError, ValueError, KeyError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ControllerSchedulerOperationError(
            "controller scheduler operation is invalid"
        ) from exc
    if encode_controller_scheduler_operation(value) != payload:
        raise ControllerSchedulerOperationError(
            "controller scheduler operation is noncanonical"
        )
    return value
