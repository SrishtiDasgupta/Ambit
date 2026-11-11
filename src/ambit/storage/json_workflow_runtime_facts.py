"""Canonical JSON storage for controller-visible workflow runtime facts."""

from __future__ import annotations

import json

from ..schemas.workflow_runtime_facts import (
    WorkflowArtifactBinding,
    WorkflowResourceEnvelope,
    WorkflowRuntimeFacts,
    WorkflowRuntimeFactsError,
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def encode_workflow_runtime_facts(value: WorkflowRuntimeFacts) -> bytes:
    if not isinstance(value, WorkflowRuntimeFacts):
        raise TypeError("value must be WorkflowRuntimeFacts")
    return _canonical(
        {
            "artifacts": [
                {
                    "artifact_id": item.artifact_id,
                    "path": item.path,
                    "sha256": item.sha256,
                    "writable": item.writable,
                }
                for item in value.artifacts
            ],
            "resources": {
                "cpus_per_task": value.resources.cpus_per_task,
                "gpu_count": value.resources.gpu_count,
                "memory_per_node_mib": value.resources.memory_per_node_mib,
                "max_mpi_ranks": value.resources.mpi_ranks,
                "max_nodes": value.resources.nodes,
                "min_nodes": value.resources.min_nodes,
                "time_limit_seconds": value.resources.time_limit_seconds,
            },
            "run_id": value.run_id,
            "schema_version": value.schema_version,
            "scratch_path": value.scratch_path,
            "state_machine_sha256": value.state_machine_sha256,
            "system_prompt_sha256": value.system_prompt_sha256,
            "task_id": value.task_id,
            "task_prompt_sha256": value.task_prompt_sha256,
            "tool_contract_sha256": value.tool_contract_sha256,
            "validator_sha256": value.validator_sha256,
            "workspace_path": value.workspace_path,
        }
    )


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise WorkflowRuntimeFactsError(f"{label} field set is invalid")
    return value


def decode_workflow_runtime_facts(payload: bytes) -> WorkflowRuntimeFacts:
    fields = {
        "artifacts", "resources", "run_id", "schema_version", "scratch_path",
        "state_machine_sha256", "system_prompt_sha256", "task_id",
        "task_prompt_sha256", "tool_contract_sha256", "validator_sha256",
        "workspace_path",
    }
    try:
        document = _exact(json.loads(payload), fields, "runtime facts")
        artifact_values = document["artifacts"]
        if not isinstance(artifact_values, list):
            raise WorkflowRuntimeFactsError("artifacts must be a list")
        artifacts = tuple(
            WorkflowArtifactBinding(
                artifact_id=item["artifact_id"],
                path=item["path"],
                writable=item["writable"],
                sha256=item["sha256"],
            )
            for raw in artifact_values
            for item in [_exact(
                raw, {"artifact_id", "path", "sha256", "writable"}, "artifact"
            )]
        )
        resource = _exact(
            document["resources"],
            {
                "cpus_per_task", "gpu_count", "memory_per_node_mib", "max_mpi_ranks",
                "min_nodes", "max_nodes", "time_limit_seconds",
            },
            "resources",
        )
        result = WorkflowRuntimeFacts(
            run_id=document["run_id"],
            task_id=document["task_id"],
            workspace_path=document["workspace_path"],
            scratch_path=document["scratch_path"],
            artifacts=artifacts,
            resources=WorkflowResourceEnvelope(
                nodes=resource["max_nodes"],
                min_nodes=resource["min_nodes"],
                mpi_ranks=resource["max_mpi_ranks"],
                cpus_per_task=resource["cpus_per_task"],
                memory_per_node_mib=resource["memory_per_node_mib"],
                time_limit_seconds=resource["time_limit_seconds"],
                gpu_count=resource["gpu_count"],
            ),
            validator_sha256=document["validator_sha256"],
            system_prompt_sha256=document["system_prompt_sha256"],
            task_prompt_sha256=document["task_prompt_sha256"],
            tool_contract_sha256=document["tool_contract_sha256"],
            state_machine_sha256=document["state_machine_sha256"],
            schema_version=document["schema_version"],
        )
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, WorkflowRuntimeFactsError):
            raise
        raise WorkflowRuntimeFactsError("runtime facts are invalid") from exc
    if encode_workflow_runtime_facts(result) != payload:
        raise WorkflowRuntimeFactsError("runtime facts are noncanonical")
    return result
