"""Canonical JSON codec for scheduler gateway recovery records."""

from __future__ import annotations

import json

from ..schemas.controller_scheduler_operation_recovery import (
    ControllerSchedulerOperationRecovery,
    ControllerSchedulerOperationRecoveryDisposition,
    ControllerSchedulerOperationRecoveryError,
    ControllerSchedulerOperationRecoveryPhase,
)


_FIELDS = {
    "schema_version",
    "run_id",
    "operation_id",
    "source_sequence",
    "source_partial_manifest_sha256",
    "source_file_names",
    "phase",
    "disposition",
    "recovered_operation_record_id",
    "command_completion_confirmed",
    "original_publication_completed",
}


def encode_controller_scheduler_operation_recovery(
    value: ControllerSchedulerOperationRecovery,
) -> bytes:
    if not isinstance(value, ControllerSchedulerOperationRecovery):
        raise ControllerSchedulerOperationRecoveryError(
            "value must be a controller scheduler recovery"
        )
    return (
        json.dumps(
            {
                "schema_version": value.schema_version,
                "run_id": value.run_id,
                "operation_id": value.operation_id,
                "source_sequence": value.source_sequence,
                "source_partial_manifest_sha256": (
                    value.source_partial_manifest_sha256
                ),
                "source_file_names": list(value.source_file_names),
                "phase": value.phase.value,
                "disposition": value.disposition.value,
                "recovered_operation_record_id": (
                    value.recovered_operation_record_id
                ),
                "command_completion_confirmed": (
                    value.command_completion_confirmed
                ),
                "original_publication_completed": (
                    value.original_publication_completed
                ),
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_controller_scheduler_operation_recovery(
    payload: bytes,
) -> ControllerSchedulerOperationRecovery:
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _FIELDS:
            raise ControllerSchedulerOperationRecoveryError(
                "recovery fields are invalid"
            )
        value = ControllerSchedulerOperationRecovery(
            schema_version=document["schema_version"],
            run_id=document["run_id"],
            operation_id=document["operation_id"],
            source_sequence=document["source_sequence"],
            source_partial_manifest_sha256=document[
                "source_partial_manifest_sha256"
            ],
            source_file_names=tuple(document["source_file_names"]),
            phase=ControllerSchedulerOperationRecoveryPhase(document["phase"]),
            disposition=ControllerSchedulerOperationRecoveryDisposition(
                document["disposition"]
            ),
            recovered_operation_record_id=document[
                "recovered_operation_record_id"
            ],
            command_completion_confirmed=document[
                "command_completion_confirmed"
            ],
            original_publication_completed=document[
                "original_publication_completed"
            ],
        )
    except ControllerSchedulerOperationRecoveryError:
        raise
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ControllerSchedulerOperationRecoveryError(
            "recovery record is invalid"
        ) from exc
    if encode_controller_scheduler_operation_recovery(value) != payload:
        raise ControllerSchedulerOperationRecoveryError(
            "recovery record is noncanonical"
        )
    return value
