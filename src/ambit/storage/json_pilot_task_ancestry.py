"""Canonical write-once JSON for pilot task ancestry."""

from __future__ import annotations

import base64
import json
import os
import tempfile
from pathlib import Path

from ..host_process_scope import decode_scope_role
from ..pilot_task_ancestry_normalizer import (
    HOST_TASK_ANCESTRY_SCHEMA_V01,
    PILOT_TASK_ANCESTRY_SCHEMA_V01,
    PILOT_TASK_ANCESTRY_SCHEMA_V02,
    ExecutableObservation,
    LinuxProcessObservation,
    LinuxTaskObservation,
    NormalizedVerifiedProcessParentLink,
    PilotTaskAncestryNormalization,
    ProcessIdentityKind,
    TaskClassification,
)


class PilotTaskAncestryDecodeError(ValueError):
    pass


def _data(value: PilotTaskAncestryNormalization) -> dict[str, object]:
    result: dict[str, object] = {
        "schema_version": value.schema_version, "run_id": value.run_id,
        "boot_id": value.boot_id, "sensor_instance_id": value.sensor_instance_id,
        "process_stream_sha256": value.process_stream_sha256,
        "graph_process_candidates": list(value.graph_process_candidates),
        "tasks": [{
            "task_id": x.task_id, "pid": x.pid, "tgid": x.tgid,
            "classification": x.classification.value, "process_id": x.process_id,
            "birth_sequence": x.birth_sequence, "parent_pid": x.parent_pid,
            "first_sequence": x.first_sequence, "last_sequence": x.last_sequence,
            "scope_roles": [r.value for r in x.scope_roles],
        } for x in value.tasks],
        "processes": [{
            "process_id": x.process_id, "tgid": x.tgid,
            "identity_kind": x.identity_kind.value,
            "canonical_identity": x.canonical_identity,
            "parent_process_id": x.parent_process_id,
            "member_task_ids": list(x.member_task_ids),
            "scope_roles": [r.value for r in x.scope_roles],
            "executions": [{
                "source_sequence": e.source_sequence,
                "calling_task_pid": e.calling_task_pid,
                "resulting_pid": e.resulting_pid,
                "observed_filename_base64": base64.b64encode(e.observed_filename).decode("ascii"),
                "filename_truncated": e.filename_truncated,
                "executable_path": e.executable_path,
                "scope_role": e.scope_role.value,
            } for e in x.executions],
        } for x in value.processes],
    }
    if value.schema_version in {PILOT_TASK_ANCESTRY_SCHEMA_V02, HOST_TASK_ANCESTRY_SCHEMA_V01}:
        result["verified_parent_links"] = [{
            "child_process_id": x.child_process_id,
            "parent_process_id": x.parent_process_id,
            "child_tgid": x.child_tgid,
            "parent_tgid": x.parent_tgid,
            "relation_role": x.relation_role,
        } for x in value.verified_parent_links]
    return result


def encode_pilot_task_ancestry(value: PilotTaskAncestryNormalization) -> bytes:
    if not isinstance(value, PilotTaskAncestryNormalization):
        raise TypeError("value must be PilotTaskAncestryNormalization")
    return (json.dumps(_data(value), allow_nan=False, ensure_ascii=False,
                       sort_keys=True, separators=(",", ":")) + "\n").encode()


def decode_pilot_task_ancestry(payload: bytes) -> PilotTaskAncestryNormalization:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        d = json.loads(payload)
        if not isinstance(d, dict) or d.get("schema_version") not in (
            PILOT_TASK_ANCESTRY_SCHEMA_V01,
            PILOT_TASK_ANCESTRY_SCHEMA_V02,
            HOST_TASK_ANCESTRY_SCHEMA_V01,
        ):
            raise ValueError("schema")
        expected = {
            "schema_version", "run_id", "boot_id", "sensor_instance_id",
            "process_stream_sha256", "tasks", "processes", "graph_process_candidates",
        }
        if d["schema_version"] in {PILOT_TASK_ANCESTRY_SCHEMA_V02, HOST_TASK_ANCESTRY_SCHEMA_V01}:
            expected.add("verified_parent_links")
        if set(d) != expected:
            raise ValueError("fields")
        tasks = tuple(LinuxTaskObservation(
            x["task_id"], x["pid"], x["tgid"], TaskClassification(x["classification"]),
            x["process_id"], x["birth_sequence"], x["parent_pid"],
            x["first_sequence"], x["last_sequence"],
            tuple(decode_scope_role(r, host_schema=d["schema_version"] == HOST_TASK_ANCESTRY_SCHEMA_V01) for r in x["scope_roles"]),
        ) for x in d["tasks"] if isinstance(x, dict) and set(x) == {
            "task_id", "pid", "tgid", "classification", "process_id",
            "birth_sequence", "parent_pid", "first_sequence", "last_sequence", "scope_roles",
        })
        if len(tasks) != len(d["tasks"]): raise ValueError("task fields")
        processes = []
        for x in d["processes"]:
            if not isinstance(x, dict) or set(x) != {
                "process_id", "tgid", "identity_kind", "canonical_identity",
                "parent_process_id", "member_task_ids", "executions", "scope_roles",
            }: raise ValueError("process fields")
            executions = []
            for e in x["executions"]:
                if not isinstance(e, dict) or set(e) != {
                    "source_sequence", "calling_task_pid", "resulting_pid",
                    "observed_filename_base64", "filename_truncated", "executable_path", "scope_role",
                }: raise ValueError("exec fields")
                raw = base64.b64decode(e["observed_filename_base64"], validate=True)
                executions.append(ExecutableObservation(
                    e["source_sequence"], e["calling_task_pid"], e["resulting_pid"],
                    raw, e["filename_truncated"], e["executable_path"],
                    decode_scope_role(e["scope_role"], host_schema=d["schema_version"] == HOST_TASK_ANCESTRY_SCHEMA_V01),
                ))
            processes.append(LinuxProcessObservation(
                x["process_id"], x["tgid"], ProcessIdentityKind(x["identity_kind"]),
                x["canonical_identity"], x["parent_process_id"],
                tuple(x["member_task_ids"]), tuple(executions),
                tuple(decode_scope_role(r, host_schema=d["schema_version"] == HOST_TASK_ANCESTRY_SCHEMA_V01) for r in x["scope_roles"]),
            ))
        links = tuple(
            NormalizedVerifiedProcessParentLink(
                x["child_process_id"], x["parent_process_id"],
                x["child_tgid"], x["parent_tgid"], x["relation_role"],
            )
            for raw in d.get("verified_parent_links", [])
            for x in [raw if isinstance(raw, dict) and set(raw) == {
                "child_process_id", "parent_process_id", "child_tgid",
                "parent_tgid", "relation_role",
            } else (_ for _ in ()).throw(ValueError("parent link fields"))]
        )
        value = PilotTaskAncestryNormalization(
            d["run_id"], d["boot_id"], d["sensor_instance_id"],
            d["process_stream_sha256"], tasks, tuple(processes),
            tuple(d["graph_process_candidates"]), links, d["schema_version"],
        )
    except Exception as exc:
        if isinstance(exc, TypeError): raise
        raise PilotTaskAncestryDecodeError("task ancestry is invalid") from exc
    if encode_pilot_task_ancestry(value) != payload:
        raise PilotTaskAncestryDecodeError("task ancestry is not canonical")
    return value


def write_pilot_task_ancestry(path: Path, value: PilotTaskAncestryNormalization) -> None:
    destination = Path(path)
    if not destination.parent.is_dir(): raise FileNotFoundError(destination.parent)
    descriptor, name = tempfile.mkstemp(dir=destination.parent,
        prefix=f".{destination.name}.", suffix=".partial")
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_pilot_task_ancestry(value)); stream.flush(); os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_pilot_task_ancestry(path: Path) -> PilotTaskAncestryNormalization:
    try: payload = Path(path).read_bytes()
    except OSError as exc: raise PilotTaskAncestryDecodeError("cannot read task ancestry") from exc
    return decode_pilot_task_ancestry(payload)
