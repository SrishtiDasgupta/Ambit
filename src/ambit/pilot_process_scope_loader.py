"""Strict loader from a sealed pilot evidence tree to scope normalization."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .pilot_harness_outcome import PilotHarnessOutcome, decode_pilot_harness_outcome
from .pilot_process_scope_normalizer import (
    PilotProcessScopeEvidence,
    PilotProcessScopeNormalization,
    normalize_pilot_process_scope,
)
from .schemas.process_sensor_records import (
    ProcessLifecycleEvent,
    ProcessSensorContext,
)
from .storage.json_pilot_process_scope_normalization import (
    write_pilot_process_scope_normalization,
)
from .pilot_task_ancestry_normalizer import VerifiedProcessAnchor
from .pilot_task_ancestry_normalizer import VerifiedProcessParentLink
from .pilot_parent_identity_linux import (
    PilotParentIdentityCapture,
    PilotParentIdentityLinuxError,
    PilotParentProcessObservation,
    validate_parent_identity_capture,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    decode_process_sensor_record_line,
    validate_process_sensor_stream,
)


class PilotProcessScopeLoaderError(RuntimeError):
    """Raised when sealed evidence is missing, changed, or inconsistent."""


@dataclass(frozen=True)
class VerifiedPilotProcessEvidence:
    """One immutable in-memory view of a fully verified pilot evidence tree."""

    outcome: PilotHarnessOutcome
    run_outcome_sha256: str
    boot_id: str
    records: tuple[ProcessSensorRecord, ...]
    scope_evidence: PilotProcessScopeEvidence
    verified_anchors: tuple[VerifiedProcessAnchor, ...]
    verified_parent_links: tuple[VerifiedProcessParentLink, ...]
    submit_time: int | None = None


def _canonical(value: object) -> bytes:
    return (json.dumps(value, allow_nan=False, ensure_ascii=False,
                       sort_keys=True, separators=(",", ":")) + "\n").encode()


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("not regular")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(64 * 1024 * 1024 + 1)
            after = os.fstat(stream.fileno())
        if ((before.st_dev, before.st_ino, before.st_size) !=
                (after.st_dev, after.st_ino, after.st_size)):
            raise OSError("changed")
        if len(payload) != before.st_size or (not payload and not allow_empty):
            raise OSError("invalid size")
        return payload
    except OSError as exc:
        raise PilotProcessScopeLoaderError(f"unsafe or missing evidence: {path}") from exc


def _json_payload(payload: bytes, path: Path) -> Mapping[str, Any]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotProcessScopeLoaderError(f"invalid JSON evidence: {path}") from exc
    if not isinstance(value, Mapping) or _canonical(value) != payload:
        raise PilotProcessScopeLoaderError(f"noncanonical JSON evidence: {path}")
    return value


def _verify_manifest(
    directory: Path, manifest_name: str, expected_digest: str,
    *, expected_schema: str | tuple[str, ...], required: tuple[str, ...], run_id: str,
) -> tuple[Mapping[str, Any], Mapping[str, bytes]]:
    path = directory / manifest_name
    manifest_payload = _read(path)
    if hashlib.sha256(manifest_payload).hexdigest() != expected_digest:
        raise PilotProcessScopeLoaderError(f"manifest digest mismatch: {path}")
    value = _json_payload(manifest_payload, path)
    accepted_schemas = (
        (expected_schema,) if isinstance(expected_schema, str) else expected_schema
    )
    if value.get("schema_version") not in accepted_schemas or value.get("run_id") != run_id:
        raise PilotProcessScopeLoaderError(f"manifest identity mismatch: {path}")
    files = value.get("files")
    if not isinstance(files, list):
        raise PilotProcessScopeLoaderError(f"manifest files are invalid: {path}")
    seen: set[str] = set()
    members: dict[str, bytes] = {}
    for item in files:
        if not isinstance(item, Mapping) or set(item) != {"name", "sha256", "size_bytes"}:
            raise PilotProcessScopeLoaderError(f"manifest entry is invalid: {path}")
        name = item["name"]
        if (not isinstance(name, str) or not name or PurePosixPath(name).name != name
                or name in seen):
            raise PilotProcessScopeLoaderError(f"manifest filename is invalid: {path}")
        seen.add(name)
        member = directory / name
        payload = _read(member, allow_empty=True)
        if len(payload) != item["size_bytes"] or hashlib.sha256(payload).hexdigest() != item["sha256"]:
            raise PilotProcessScopeLoaderError(f"manifest member mismatch: {member}")
        members[name] = payload
    if not set(required).issubset(seen):
        raise PilotProcessScopeLoaderError(f"manifest lacks required evidence: {path}")
    return value, members


def _require_mapping(value: object, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PilotProcessScopeLoaderError(f"{name} is invalid")
    return value


_PARENT_FILES = (
    "parent-status.txt",
    "parent-stat-before.txt",
    "parent-cgroup.txt",
    "parent-executable-target.bin",
    "parent-stat-after.txt",
)


def _verified_parent(
    *,
    record: Mapping[str, Any],
    process: Mapping[str, Any],
    members: Mapping[str, bytes],
    job_id: int,
    role: str,
) -> tuple[VerifiedProcessAnchor, VerifiedProcessParentLink]:
    try:
        parent = _require_mapping(record.get("parent_process"), "parent process")
        if set(parent) != {
            "child_pid", "child_start_ticks", "parent_cgroup_id",
            "parent_cgroup_path", "parent_executable_target_hex",
            "parent_parent_pid", "parent_pid", "parent_start_ticks",
            "parent_user_ids",
        }:
            raise ValueError("parent fields")
        required = (*_PARENT_FILES, "process-stat-before.txt")
        if not set(required).issubset(members):
            raise ValueError("parent raw evidence")
        observation = PilotParentProcessObservation(
            parent["child_pid"], parent["child_start_ticks"],
            parent["parent_pid"], parent["parent_parent_pid"],
            parent["parent_start_ticks"], tuple(parent["parent_user_ids"]),
            parent["parent_cgroup_path"], parent["parent_cgroup_id"],
            bytes.fromhex(parent["parent_executable_target_hex"]),
        )
        capture = PilotParentIdentityCapture(
            observation,
            members["parent-status.txt"],
            members["parent-stat-before.txt"],
            members["parent-cgroup.txt"],
            members["parent-executable-target.bin"],
            members["parent-stat-after.txt"],
        )
        validate_parent_identity_capture(
            capture,
            child_pid=process["pid"],
            child_stat=members["process-stat-before.txt"],
            child_cgroup_path=process["cgroup_path"],
            job_id=job_id,
        )
        if (
            observation.child_pid != process["pid"]
            or observation.child_start_ticks != process["process_start_ticks"]
        ):
            raise ValueError("parent child identity")
    except (
        KeyError,
        TypeError,
        ValueError,
        PilotParentIdentityLinuxError,
        PilotProcessScopeLoaderError,
    ) as exc:
        raise PilotProcessScopeLoaderError(
            f"{role} parent evidence is invalid"
        ) from exc
    return (
        VerifiedProcessAnchor(
            observation.parent_pid,
            observation.parent_start_ticks,
            observation.parent_cgroup_id,
            role,
        ),
        VerifiedProcessParentLink(
            observation.child_pid, observation.parent_pid, role
        ),
    )


def load_verified_pilot_process_evidence(
    evidence_root: Path,
) -> VerifiedPilotProcessEvidence:
    """Verify a sealed completed run and return one bound in-memory view."""
    root = Path(evidence_root)
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise PilotProcessScopeLoaderError("evidence root is missing") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise PilotProcessScopeLoaderError("evidence root is unsafe")
    try:
        outcome_payload = _read(root / "run-outcome.json")
        outcome = decode_pilot_harness_outcome(outcome_payload)
    except (TypeError, ValueError) as exc:
        raise PilotProcessScopeLoaderError("run outcome is invalid") from exc
    if root.name != outcome.run_id:
        raise PilotProcessScopeLoaderError("evidence directory does not match run_id")

    job_dir = root / "job-verification"
    step_dir = root / "step-verification"
    terminal_dir = root / "collector-terminal"
    terminal_digest = outcome.collector_terminal_sha256
    terminal_set_path = root / "collector-terminal-set.json"
    if terminal_set_path.exists() or terminal_set_path.is_symlink():
        terminal_set_payload = _read(terminal_set_path)
        if hashlib.sha256(terminal_set_payload).hexdigest() != terminal_digest:
            raise PilotProcessScopeLoaderError(
                "dual collector terminal digest mismatch"
            )
        terminal_set = _json_payload(terminal_set_payload, terminal_set_path)
        if (
            set(terminal_set) != {
                "deployment_plan_sha256",
                "filesystem_terminal_sha256",
                "process_terminal_sha256",
                "run_id",
                "schema_version",
            }
            or terminal_set.get("schema_version")
            != "ambit.pilot-harness-dual-collector-terminal/v0.1"
            or terminal_set.get("run_id") != outcome.run_id
            or terminal_set.get("deployment_plan_sha256")
            != outcome.deployment_plan_sha256
        ):
            raise PilotProcessScopeLoaderError(
                "dual collector terminal identity mismatch"
            )
        terminal_digest = terminal_set["process_terminal_sha256"]
        _verify_manifest(
            root / "filesystem-collector",
            "terminal-manifest.json",
            terminal_set["filesystem_terminal_sha256"],
            expected_schema=(
                "ambit.pilot-filesystem-collector-terminal-manifest/v0.1"
            ),
            required=("filesystem.jsonl", "terminal-result.json"),
            run_id=outcome.run_id,
        )
    job_manifest, job_members = _verify_manifest(job_dir, "job-verification-manifest.json",
        outcome.job_verification_sha256,
        expected_schema=(
            "ambit.pilot-harness-job-verification-manifest/v0.1",
            "ambit.pilot-harness-job-verification-manifest/v0.2",
        ),
        required=("job-verification.json",), run_id=outcome.run_id)
    step_manifest, step_members = _verify_manifest(step_dir, "step-verification-manifest.json",
        outcome.step_verification_sha256,
        expected_schema=(
            "ambit.pilot-harness-step-verification-manifest/v0.1",
            "ambit.pilot-harness-step-verification-manifest/v0.2",
        ),
        required=("step-verification.json",), run_id=outcome.run_id)
    _, terminal_members = _verify_manifest(
        terminal_dir, "manifest.json", terminal_digest,
        expected_schema="ambit.pilot-harness-collector-terminal-manifest/v0.1",
        required=("process.jsonl", "terminal-result.json"), run_id=outcome.run_id)

    job = _json_payload(
        job_members["job-verification.json"], job_dir / "job-verification.json"
    )
    step = _json_payload(
        step_members["step-verification.json"], step_dir / "step-verification.json"
    )
    job_process = _require_mapping(job.get("process"), "job process")
    step_process = _require_mapping(step.get("process"), "step process")
    job_result = _require_mapping(job.get("result"), "job result")
    step_result = _require_mapping(step.get("result"), "step result")
    job_scheduler = _require_mapping(job.get("scheduler"), "job scheduler")
    step_scheduler = _require_mapping(step.get("scheduler"), "step scheduler")
    identities = (
        job.get("run_id") == step.get("run_id") == outcome.run_id,
        job.get("local_node_name") == step.get("local_node_name") == outcome.node_name,
        job.get("local_boot_id") == step.get("local_boot_id"),
        job_result.get("disposition") == "job-verified",
        step_result.get("disposition") == "step-verified",
        job_result.get("job_id") == step_result.get("job_id") == outcome.job_id,
        step_result.get("step_id") == outcome.step_id,
        job_scheduler.get("cluster_name") == step_scheduler.get("cluster_name"),
        job_scheduler.get("job_id") == step_scheduler.get("job_id") == outcome.job_id,
        step_scheduler.get("step_id") == outcome.step_id,
    )
    if not all(identities):
        raise PilotProcessScopeLoaderError("verified job and step identities disagree")

    stream_path = terminal_dir / "process.jsonl"
    stream_payload = terminal_members["process.jsonl"]
    terminal = _json_payload(
        terminal_members["terminal-result.json"], terminal_dir / "terminal-result.json"
    )
    stream_sha256 = hashlib.sha256(stream_payload).hexdigest()
    if (terminal.get("disposition") != "sealed" or terminal.get("failures") != []
            or terminal.get("collector_returncode") != 0
            or terminal.get("process_stream_sha256") != stream_sha256
            or terminal.get("process_stream_size_bytes") != len(stream_payload)):
        raise PilotProcessScopeLoaderError("collector terminal evidence is not sealed")
    try:
        decoded = []
        for line_number, line in enumerate(stream_payload.splitlines(), 1):
            if not line.strip():
                raise ValueError(f"blank line {line_number}")
            decoded.append(decode_process_sensor_record_line(line))
        records = validate_process_sensor_stream(decoded)
    except ValueError as exc:
        raise PilotProcessScopeLoaderError("process stream is invalid") from exc
    context = records[0]
    if not isinstance(context, ProcessSensorContext):
        raise PilotProcessScopeLoaderError("process stream lacks context")
    observed_event_count = sum(
        isinstance(item, ProcessLifecycleEvent) for item in records
    )
    if terminal.get("event_count") != observed_event_count:
        raise PilotProcessScopeLoaderError("terminal event count disagrees")
    prefix = "/sys/fs/cgroup"
    if not context.target_cgroup_path.startswith(prefix + "/"):
        raise PilotProcessScopeLoaderError("collector target is not under cgroup2 root")
    scope_evidence = PilotProcessScopeEvidence(
        run_id=outcome.run_id, cluster_name=job_scheduler["cluster_name"],
        node_name=outcome.node_name, boot_id=job["local_boot_id"],
        job_id=outcome.job_id, step_id=outcome.step_id,
        job_root_cgroup_id=context.target_cgroup_id,
        job_root_cgroup_path=context.target_cgroup_path[len(prefix):],
        job_batch_cgroup_id=job_process["cgroup_id"],
        job_batch_cgroup_path=job_process["cgroup_path"],
        workload_step_cgroup_id=step_process["cgroup_id"],
        workload_step_cgroup_path=step_process["cgroup_path"],
        process_stream_sha256=stream_sha256,
        job_verification_sha256=outcome.job_verification_sha256,
        step_verification_sha256=outcome.step_verification_sha256,
    )
    anchors = [
        VerifiedProcessAnchor(
            job_process["pid"], job_process["process_start_ticks"],
            job_process["cgroup_id"], "verified-batch",
        ),
        VerifiedProcessAnchor(
            step_process["pid"], step_process["process_start_ticks"],
            step_process["cgroup_id"], "verified-workload-step",
        ),
    ]
    parent_links: list[VerifiedProcessParentLink] = []
    version_pairs = (
        (job, job_manifest, job_members, job_process, "verified-batch-parent"),
        (step, step_manifest, step_members, step_process, "verified-workload-step-parent"),
    )
    for record, manifest_value, members, process, role in version_pairs:
        record_v02 = str(record.get("schema_version", "")).endswith("/v0.2")
        manifest_v02 = str(manifest_value.get("schema_version", "")).endswith("/v0.2")
        if record_v02 != manifest_v02:
            raise PilotProcessScopeLoaderError(
                "verification record and manifest versions disagree"
            )
        if record_v02:
            parent_anchor, parent_link = _verified_parent(
                record=record,
                process=process,
                members=members,
                job_id=outcome.job_id,
                role=role,
            )
            anchors.append(parent_anchor)
            parent_links.append(parent_link)
        elif record.get("parent_process") is not None:
            raise PilotProcessScopeLoaderError(
                "legacy verification record contains parent evidence"
            )
    submit_time = None
    if "scontrol.stdout.json" in job_members:
        raw = json.loads(job_members["scontrol.stdout.json"])
        for record in raw.get("jobs", []):
            if (record.get("cluster"),record.get("job_id")) != (job_scheduler["cluster_name"],outcome.job_id):
                continue
            field = record.get("submit_time")
            if isinstance(field, dict) and field.get("set") is True and field.get("infinite") is False:
                field = field.get("number")
            if type(field) is int and field > 0:
                if submit_time is not None:
                    raise PilotProcessScopeLoaderError("Repeated scheduler job identity")
                submit_time = field
    return VerifiedPilotProcessEvidence(
        outcome=outcome,
        run_outcome_sha256=hashlib.sha256(outcome_payload).hexdigest(),
        boot_id=job["local_boot_id"],
        records=records,
        scope_evidence=scope_evidence,
        verified_anchors=tuple(anchors),
        verified_parent_links=tuple(parent_links),
        submit_time=submit_time,
    )


def load_and_normalize_pilot_process_scope(
    evidence_root: Path, output_path: Path,
) -> PilotProcessScopeNormalization:
    """Verify a sealed completed run, derive scope, and publish normalization."""

    verified = load_verified_pilot_process_evidence(evidence_root)
    result = normalize_pilot_process_scope(
        verified.scope_evidence, verified.records
    )
    write_pilot_process_scope_normalization(Path(output_path), result)
    return result
