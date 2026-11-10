"""Canonical write-once JSON for task/process projection reports."""

from __future__ import annotations

import base64
import json
import os
import tempfile
from pathlib import Path

from ..host_process_scope import decode_scope_role
from ..pilot_task_ancestry_normalizer import TaskClassification
from ..pilot_task_process_projection import (
    HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01,
    PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02,
    PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03,
    ExecutableVertexDisposition,
    PilotTaskProcessProjection,
    ProjectedProcessSpawn,
    ProjectedVerifiedProcessParentLink,
    ProjectedProcessVertex,
    ProjectedTaskExecObservation,
    ProjectedTaskFork,
    ProjectedTaskProcessMembership,
    ProjectedTaskVertex,
    ProjectionScopeClassificationStatus,
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
    ProjectionObservationStatus,
)


class PilotTaskProcessProjectionDecodeError(ValueError):
    """Raised when projection JSON is invalid or noncanonical."""


def _data(value: PilotTaskProcessProjection) -> dict[str, object]:
    result: dict[str, object] = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "boot_id": value.boot_id,
        "source_task_ancestry_sha256": value.source_task_ancestry_sha256,
        "strong_process_candidates": list(value.strong_process_candidates),
        "task_vertices": [{
            "task_vertex_id": x.task_vertex_id, "source_task_id": x.source_task_id,
            "pid": x.pid, "tgid": x.tgid, "classification": x.classification.value,
            "identity_status": x.identity_status.value,
            "scope_classification_status": x.scope_classification_status.value,
            "reason": x.reason,
            "first_sequence": x.first_sequence, "last_sequence": x.last_sequence,
            "scope_roles": [r.value for r in x.scope_roles],
        } for x in value.task_vertices],
        "process_vertices": [{
            "process_vertex_id": x.process_vertex_id,
            "source_process_id": x.source_process_id, "tgid": x.tgid,
            "identity_status": x.identity_status.value,
            "scope_classification_status": x.scope_classification_status.value,
            "reason": x.reason,
            "scope_roles": [r.value for r in x.scope_roles],
        } for x in value.process_vertices],
        "memberships": [{
            "task_vertex_id": x.task_vertex_id,
            "process_vertex_id": x.process_vertex_id,
            "observation_status": x.observation_status.value,
            "endpoint_binding_status": x.endpoint_binding_status.value,
            "reason": x.reason,
        } for x in value.memberships],
        "task_forks": [{
            "source_sequence": x.source_sequence, "parent_pid": x.parent_pid,
            "child_pid": x.child_pid,
            "parent_task_vertex_id": x.parent_task_vertex_id,
            "child_task_vertex_id": x.child_task_vertex_id,
            "observation_status": x.observation_status.value,
            "endpoint_binding_status": x.endpoint_binding_status.value,
            "reason": x.reason,
        } for x in value.task_forks],
        "process_spawns": [{
            "source_sequence": x.source_sequence, "parent_tgid": x.parent_tgid,
            "child_tgid": x.child_tgid,
            "parent_process_vertex_id": x.parent_process_vertex_id,
            "child_process_vertex_id": x.child_process_vertex_id,
            "observation_status": x.observation_status.value,
            "endpoint_binding_status": x.endpoint_binding_status.value,
            "reason": x.reason,
        } for x in value.process_spawns],
        "exec_observations": [{
            "source_sequence": x.source_sequence,
            "calling_task_pid": x.calling_task_pid,
            "resulting_pid": x.resulting_pid,
            "task_vertex_id": x.task_vertex_id,
            "process_vertex_id": x.process_vertex_id,
            "observed_filename_base64": base64.b64encode(x.observed_filename).decode("ascii"),
            "filename_truncated": x.filename_truncated,
            "executable_path": x.executable_path,
            "observation_status": x.observation_status.value,
            "endpoint_binding_status": x.endpoint_binding_status.value,
            "executable_vertex_id": x.executable_vertex_id,
            "executable_vertex_disposition": x.executable_vertex_disposition.value,
            "reason": x.reason, "scope_role": x.scope_role.value,
        } for x in value.exec_observations],
    }
    if value.schema_version in {PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03, HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01}:
        result["verified_parent_links"] = [{
            "parent_tgid": x.parent_tgid,
            "child_tgid": x.child_tgid,
            "parent_process_vertex_id": x.parent_process_vertex_id,
            "child_process_vertex_id": x.child_process_vertex_id,
            "relation_role": x.relation_role,
            "observation_status": x.observation_status.value,
            "endpoint_binding_status": x.endpoint_binding_status.value,
            "reason": x.reason,
        } for x in value.verified_parent_links]
    return result


def encode_pilot_task_process_projection(value: PilotTaskProcessProjection) -> bytes:
    if not isinstance(value, PilotTaskProcessProjection):
        raise TypeError("value must be PilotTaskProcessProjection")
    return (json.dumps(_data(value), allow_nan=False, ensure_ascii=False,
                       sort_keys=True, separators=(",", ":")) + "\n").encode()


def _exact(value, fields: set[str]):
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def decode_pilot_task_process_projection(payload: bytes) -> PilotTaskProcessProjection:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        d = json.loads(payload)
        if not isinstance(d, dict) or d.get("schema_version") not in (
            PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02,
            PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03,
            HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01,
        ):
            raise ValueError("schema")
        expected = {
            "schema_version", "run_id", "boot_id", "source_task_ancestry_sha256",
            "task_vertices", "process_vertices", "memberships", "task_forks",
            "process_spawns", "exec_observations", "strong_process_candidates",
        }
        if d["schema_version"] in {PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V03, HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01}:
            expected.add("verified_parent_links")
        d = _exact(d, expected)
        tasks = tuple(ProjectedTaskVertex(
            x["task_vertex_id"], x["source_task_id"], x["pid"], x["tgid"],
            TaskClassification(x["classification"]),
            ProjectionIdentityStatus(x["identity_status"]),
            ProjectionScopeClassificationStatus(x["scope_classification_status"]),
            x["reason"],
            x["first_sequence"], x["last_sequence"],
            tuple(decode_scope_role(r, host_schema=d["schema_version"] == HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01) for r in x["scope_roles"]),
        ) for raw in d["task_vertices"] for x in [_exact(raw, {
            "task_vertex_id", "source_task_id", "pid", "tgid", "classification",
            "identity_status", "scope_classification_status", "reason", "first_sequence",
            "last_sequence", "scope_roles",
        })])
        processes = tuple(ProjectedProcessVertex(
            x["process_vertex_id"], x["source_process_id"], x["tgid"],
            ProjectionIdentityStatus(x["identity_status"]),
            ProjectionScopeClassificationStatus(x["scope_classification_status"]),
            x["reason"],
            tuple(decode_scope_role(r, host_schema=d["schema_version"] == HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01) for r in x["scope_roles"]),
        ) for raw in d["process_vertices"] for x in [_exact(raw, {
            "process_vertex_id", "source_process_id", "tgid", "identity_status",
            "scope_classification_status", "reason", "scope_roles",
        })])
        memberships = tuple(ProjectedTaskProcessMembership(
            x["task_vertex_id"], x["process_vertex_id"],
            ProjectionObservationStatus(x["observation_status"]),
            ProjectionEndpointBindingStatus(x["endpoint_binding_status"]),
            x["reason"],
        ) for raw in d["memberships"] for x in [_exact(raw, {
            "task_vertex_id", "process_vertex_id", "observation_status",
            "endpoint_binding_status", "reason",
        })])
        forks = tuple(ProjectedTaskFork(
            x["source_sequence"], x["parent_pid"], x["child_pid"],
            x["parent_task_vertex_id"], x["child_task_vertex_id"],
            ProjectionObservationStatus(x["observation_status"]),
            ProjectionEndpointBindingStatus(x["endpoint_binding_status"]),
            x["reason"],
        ) for raw in d["task_forks"] for x in [_exact(raw, {
            "source_sequence", "parent_pid", "child_pid", "parent_task_vertex_id",
            "child_task_vertex_id", "observation_status",
            "endpoint_binding_status", "reason",
        })])
        spawns = tuple(ProjectedProcessSpawn(
            x["source_sequence"], x["parent_tgid"], x["child_tgid"],
            x["parent_process_vertex_id"], x["child_process_vertex_id"],
            ProjectionObservationStatus(x["observation_status"]),
            ProjectionEndpointBindingStatus(x["endpoint_binding_status"]),
            x["reason"],
        ) for raw in d["process_spawns"] for x in [_exact(raw, {
            "source_sequence", "parent_tgid", "child_tgid",
            "parent_process_vertex_id", "child_process_vertex_id",
            "observation_status", "endpoint_binding_status", "reason",
        })])
        parent_links = tuple(ProjectedVerifiedProcessParentLink(
            x["parent_tgid"], x["child_tgid"],
            x["parent_process_vertex_id"], x["child_process_vertex_id"],
            x["relation_role"],
            ProjectionObservationStatus(x["observation_status"]),
            ProjectionEndpointBindingStatus(x["endpoint_binding_status"]),
            x["reason"],
        ) for raw in d.get("verified_parent_links", []) for x in [_exact(raw, {
            "parent_tgid", "child_tgid", "parent_process_vertex_id",
            "child_process_vertex_id", "relation_role", "observation_status",
            "endpoint_binding_status", "reason",
        })])
        execs = tuple(ProjectedTaskExecObservation(
            x["source_sequence"], x["calling_task_pid"], x["resulting_pid"],
            x["task_vertex_id"], x["process_vertex_id"],
            base64.b64decode(x["observed_filename_base64"], validate=True),
            x["filename_truncated"], x["executable_path"],
            ProjectionObservationStatus(x["observation_status"]),
            ProjectionEndpointBindingStatus(x["endpoint_binding_status"]),
            x["executable_vertex_id"],
            ExecutableVertexDisposition(x["executable_vertex_disposition"]),
            x["reason"], decode_scope_role(x["scope_role"], host_schema=d["schema_version"] == HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01),
        ) for raw in d["exec_observations"] for x in [_exact(raw, {
            "source_sequence", "calling_task_pid", "resulting_pid", "task_vertex_id",
            "process_vertex_id", "observed_filename_base64", "filename_truncated",
            "executable_path", "observation_status", "endpoint_binding_status",
            "executable_vertex_id",
            "executable_vertex_disposition", "reason", "scope_role",
        })])
        value = PilotTaskProcessProjection(
            d["run_id"], d["boot_id"], d["source_task_ancestry_sha256"],
            tasks, processes, memberships, forks, spawns, parent_links, execs,
            tuple(d["strong_process_candidates"]), d["schema_version"],
        )
    except Exception as exc:
        raise PilotTaskProcessProjectionDecodeError("projection is invalid") from exc
    if encode_pilot_task_process_projection(value) != payload:
        raise PilotTaskProcessProjectionDecodeError("projection is not canonical")
    return value


def write_pilot_task_process_projection(
    path: Path, value: PilotTaskProcessProjection
) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_pilot_task_process_projection(value))
            stream.flush(); os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_pilot_task_process_projection(path: Path) -> PilotTaskProcessProjection:
    try:
        payload = Path(path).read_bytes()
    except OSError as exc:
        raise PilotTaskProcessProjectionDecodeError("cannot read projection") from exc
    return decode_pilot_task_process_projection(payload)
