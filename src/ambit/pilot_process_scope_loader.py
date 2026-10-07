"""Strict loader from a sealed pilot evidence tree to scope normalization."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .pilot_harness_outcome import decode_pilot_harness_outcome
from .pilot_process_scope_normalizer import (
    PilotProcessScopeEvidence,
    PilotProcessScopeNormalization,
    normalize_pilot_process_scope,
)
from .schemas.process_sensor_records import ProcessSensorContext
from .storage.json_pilot_process_scope_normalization import (
    write_pilot_process_scope_normalization,
)
from .storage.jsonl_process_sensor_records import read_process_sensor_stream


class PilotProcessScopeLoaderError(RuntimeError):
    """Raised when sealed evidence is missing, changed, or inconsistent."""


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


def _json(path: Path) -> Mapping[str, Any]:
    payload = _read(path)
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotProcessScopeLoaderError(f"invalid JSON evidence: {path}") from exc
    if not isinstance(value, Mapping) or _canonical(value) != payload:
        raise PilotProcessScopeLoaderError(f"noncanonical JSON evidence: {path}")
    return value


def _digest(path: Path) -> str:
    return hashlib.sha256(_read(path, allow_empty=True)).hexdigest()


def _verify_manifest(
    directory: Path, manifest_name: str, expected_digest: str,
    *, expected_schema: str, required: tuple[str, ...], run_id: str,
) -> Mapping[str, Any]:
    path = directory / manifest_name
    if _digest(path) != expected_digest:
        raise PilotProcessScopeLoaderError(f"manifest digest mismatch: {path}")
    value = _json(path)
    if value.get("schema_version") != expected_schema or value.get("run_id") != run_id:
        raise PilotProcessScopeLoaderError(f"manifest identity mismatch: {path}")
    files = value.get("files")
    if not isinstance(files, list):
        raise PilotProcessScopeLoaderError(f"manifest files are invalid: {path}")
    seen: set[str] = set()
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
    if not set(required).issubset(seen):
        raise PilotProcessScopeLoaderError(f"manifest lacks required evidence: {path}")
    return value


def _require_mapping(value: object, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PilotProcessScopeLoaderError(f"{name} is invalid")
    return value


def load_and_normalize_pilot_process_scope(
    evidence_root: Path, output_path: Path,
) -> PilotProcessScopeNormalization:
    """Verify a sealed completed run, derive identities, and publish normalization."""

    root = Path(evidence_root)
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise PilotProcessScopeLoaderError("evidence root is missing") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise PilotProcessScopeLoaderError("evidence root is unsafe")
    try:
        outcome = decode_pilot_harness_outcome(_read(root / "run-outcome.json"))
    except (TypeError, ValueError) as exc:
        raise PilotProcessScopeLoaderError("run outcome is invalid") from exc
    if root.name != outcome.run_id:
        raise PilotProcessScopeLoaderError("evidence directory does not match run_id")

    job_dir = root / "job-verification"
    step_dir = root / "step-verification"
    terminal_dir = root / "collector-terminal"
    _verify_manifest(job_dir, "job-verification-manifest.json",
        outcome.job_verification_sha256,
        expected_schema="ambit.pilot-harness-job-verification-manifest/v0.1",
        required=("job-verification.json",), run_id=outcome.run_id)
    _verify_manifest(step_dir, "step-verification-manifest.json",
        outcome.step_verification_sha256,
        expected_schema="ambit.pilot-harness-step-verification-manifest/v0.1",
        required=("step-verification.json",), run_id=outcome.run_id)
    _verify_manifest(terminal_dir, "manifest.json", outcome.collector_terminal_sha256,
        expected_schema="ambit.pilot-harness-collector-terminal-manifest/v0.1",
        required=("process.jsonl", "terminal-result.json"), run_id=outcome.run_id)

    job = _json(job_dir / "job-verification.json")
    step = _json(step_dir / "step-verification.json")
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
    terminal = _json(terminal_dir / "terminal-result.json")
    stream_sha256 = _digest(stream_path)
    if (terminal.get("disposition") != "sealed" or terminal.get("failures") != []
            or terminal.get("collector_returncode") != 0
            or terminal.get("process_stream_sha256") != stream_sha256
            or terminal.get("process_stream_size_bytes") != stream_path.stat().st_size):
        raise PilotProcessScopeLoaderError("collector terminal evidence is not sealed")
    try:
        records = read_process_sensor_stream(stream_path)
    except (OSError, ValueError) as exc:
        raise PilotProcessScopeLoaderError("process stream is invalid") from exc
    context = records[0]
    if not isinstance(context, ProcessSensorContext):
        raise PilotProcessScopeLoaderError("process stream lacks context")
    prefix = "/sys/fs/cgroup"
    if not context.target_cgroup_path.startswith(prefix + "/"):
        raise PilotProcessScopeLoaderError("collector target is not under cgroup2 root")
    evidence = PilotProcessScopeEvidence(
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
    result = normalize_pilot_process_scope(evidence, records)
    if terminal.get("event_count") != result.event_count:
        raise PilotProcessScopeLoaderError("terminal event count disagrees")
    write_pilot_process_scope_normalization(Path(output_path), result)
    return result
