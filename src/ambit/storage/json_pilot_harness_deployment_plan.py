"""Canonical JSON codec for pilot harness deployment plans."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    PilotHarnessDeploymentPlanValidationError,
    pilot_harness_deployment_plan_bytes,
)


class PilotHarnessDeploymentPlanDecodeError(ValueError):
    """Raised when bytes are not one exact canonical deployment plan."""


_FIELDS = {
    "artifacts",
    "batch_plan_path",
    "batch_plan_sha256",
    "cluster_name",
    "coordination_root",
    "eligible_nodes",
    "evidence_root",
    "expected_submitter_uid",
    "job_ready_timeout_seconds",
    "nonce",
    "poll_interval_milliseconds",
    "run_id",
    "schema_version",
    "workflow_timeout_seconds",
}
_ARTIFACT_FIELDS = {"mode", "path", "role", "sha256"}


def encode_pilot_harness_deployment_plan(
    value: PilotHarnessDeploymentPlan,
) -> bytes:
    return pilot_harness_deployment_plan_bytes(value)


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotHarnessDeploymentPlanDecodeError(
            f"{name} contains missing or unknown fields"
        )
    return value


def decode_pilot_harness_deployment_plan(
    payload: bytes,
) -> PilotHarnessDeploymentPlan:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        decoded: Any = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessDeploymentPlanDecodeError(
            "deployment-plan JSON is invalid"
        ) from exc
    item = _exact(decoded, _FIELDS, "deployment plan")
    artifact_items = item["artifacts"]
    if not isinstance(artifact_items, list):
        raise PilotHarnessDeploymentPlanDecodeError("artifacts must be a list")
    try:
        artifacts = tuple(
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole(
                    _exact(entry, _ARTIFACT_FIELDS, "artifact")["role"]
                ),
                path=Path(entry["path"]),
                sha256=entry["sha256"],
                mode=entry["mode"],
            )
            for entry in artifact_items
        )
        eligible_nodes = item["eligible_nodes"]
        if not isinstance(eligible_nodes, list):
            raise PilotHarnessDeploymentPlanDecodeError(
                "eligible_nodes must be a list"
            )
        result = PilotHarnessDeploymentPlan(
            run_id=item["run_id"],
            nonce=item["nonce"],
            cluster_name=item["cluster_name"],
            expected_submitter_uid=item["expected_submitter_uid"],
            batch_plan_path=Path(item["batch_plan_path"]),
            batch_plan_sha256=item["batch_plan_sha256"],
            coordination_root=Path(item["coordination_root"]),
            evidence_root=Path(item["evidence_root"]),
            eligible_nodes=tuple(eligible_nodes),
            artifacts=artifacts,
            poll_interval_milliseconds=item["poll_interval_milliseconds"],
            job_ready_timeout_seconds=item["job_ready_timeout_seconds"],
            workflow_timeout_seconds=item["workflow_timeout_seconds"],
            schema_version=item["schema_version"],
        )
    except PilotHarnessDeploymentPlanDecodeError:
        raise
    except (PilotHarnessDeploymentPlanValidationError, TypeError, ValueError) as exc:
        raise PilotHarnessDeploymentPlanDecodeError(
            "deployment plan is invalid"
        ) from exc
    if encode_pilot_harness_deployment_plan(result) != payload:
        raise PilotHarnessDeploymentPlanDecodeError(
            "deployment-plan JSON is not canonical"
        )
    return result
