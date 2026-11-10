"""Canonical JSON codec for controller scheduler-operation bindings."""

from __future__ import annotations

import json

from ..schemas.controller_scheduler_operation_binding import (
    CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V01,
    CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V02,
    ControllerSchedulerOperationBinding,
    ControllerSchedulerOperationBindingError,
    ControllerSchedulerOperationBindingStatus,
)


_FIELDS = {
    "schema_version",
    "run_id",
    "source_operation_record_id",
    "bound_operation_record_id",
    "source_observation_sha256",
    "source_operation_sha256",
    "source_gateway_manifest_sha256",
    "source_controller_projection_sha256",
    "source_slurm_reconciliation_sha256",
    "source_slurm_reconciliation_report_sha256",
    "status",
    "controller_task_vertex_id",
    "controller_process_vertex_id",
    "scheduler_cluster_identity",
    "slurm_job_identity",
    "slurm_source_snapshot_ids",
    "reason",
}


def encode_controller_scheduler_operation_binding(
    value: ControllerSchedulerOperationBinding,
) -> bytes:
    if not isinstance(value, ControllerSchedulerOperationBinding):
        raise TypeError("value must be a controller scheduler-operation binding")
    clocks = (
        {} if value.schema_version == CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V01
        else {"source_host": value.source_host, "clock_domain_id": value.clock_domain_id,
              "clock_source": value.clock_source}
    )
    return (
        json.dumps(
            {
                **clocks,
                "schema_version": value.schema_version,
                "run_id": value.run_id,
                "source_operation_record_id": value.source_operation_record_id,
                "bound_operation_record_id": value.bound_operation_record_id,
                "source_observation_sha256": value.source_observation_sha256,
                "source_operation_sha256": value.source_operation_sha256,
                "source_gateway_manifest_sha256": (
                    value.source_gateway_manifest_sha256
                ),
                "source_controller_projection_sha256": (
                    value.source_controller_projection_sha256
                ),
                "source_slurm_reconciliation_sha256": (
                    value.source_slurm_reconciliation_sha256
                ),
                "source_slurm_reconciliation_report_sha256": (
                    value.source_slurm_reconciliation_report_sha256
                ),
                "status": value.status.value,
                "controller_task_vertex_id": value.controller_task_vertex_id,
                "controller_process_vertex_id": (
                    value.controller_process_vertex_id
                ),
                "scheduler_cluster_identity": value.scheduler_cluster_identity,
                "slurm_job_identity": value.slurm_job_identity,
                "slurm_source_snapshot_ids": list(
                    value.slurm_source_snapshot_ids
                ),
                "reason": value.reason,
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_controller_scheduler_operation_binding(
    payload: bytes,
) -> ControllerSchedulerOperationBinding:
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or set(document) != _FIELDS | (
                {"source_host", "clock_domain_id", "clock_source"}
                if document.get("schema_version") == CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V02
                else set()
            )
            or document["schema_version"] not in {
                CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V01, CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V02,
            }
            or not isinstance(document["slurm_source_snapshot_ids"], list)
        ):
            raise ControllerSchedulerOperationBindingError(
                "scheduler-operation binding fields are invalid"
            )
        value = ControllerSchedulerOperationBinding(
            schema_version=document["schema_version"],
            source_host=document.get("source_host"),
            clock_domain_id=document.get("clock_domain_id"),
            clock_source=document.get("clock_source"),
            run_id=document["run_id"],
            source_operation_record_id=document["source_operation_record_id"],
            bound_operation_record_id=document["bound_operation_record_id"],
            source_observation_sha256=document["source_observation_sha256"],
            source_operation_sha256=document["source_operation_sha256"],
            source_gateway_manifest_sha256=document[
                "source_gateway_manifest_sha256"
            ],
            source_controller_projection_sha256=document[
                "source_controller_projection_sha256"
            ],
            source_slurm_reconciliation_sha256=document[
                "source_slurm_reconciliation_sha256"
            ],
            source_slurm_reconciliation_report_sha256=document[
                "source_slurm_reconciliation_report_sha256"
            ],
            status=ControllerSchedulerOperationBindingStatus(document["status"]),
            controller_task_vertex_id=document["controller_task_vertex_id"],
            controller_process_vertex_id=document[
                "controller_process_vertex_id"
            ],
            scheduler_cluster_identity=document["scheduler_cluster_identity"],
            slurm_job_identity=document["slurm_job_identity"],
            slurm_source_snapshot_ids=tuple(
                document["slurm_source_snapshot_ids"]
            ),
            reason=document["reason"],
        )
    except ControllerSchedulerOperationBindingError:
        raise
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ControllerSchedulerOperationBindingError(
            "controller scheduler-operation binding is invalid"
        ) from exc
    if encode_controller_scheduler_operation_binding(value) != payload:
        raise ControllerSchedulerOperationBindingError(
            "controller scheduler-operation binding is noncanonical"
        )
    return value
