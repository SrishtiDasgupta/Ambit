"""Bounded authenticated transfer of exact node-local capture evidence."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from .production_native_apptainer_observation import (
    ProductionNativeApptainerObservationError,
    decode_production_native_apptainer_invocation,
)
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmTaskForkObservation,
)
from .storage.json_production_distributed_capture import (
    ProductionDistributedCaptureDecodeError,
    decode_production_distributed_capture_record,
    decode_production_distributed_capture_plan,
)
from .storage.json_production_distributed_slurm_launch import (
    ProductionDistributedSlurmLaunchDecodeError,
    decode_production_distributed_slurm_launch_record,
)
from .storage.json_production_runtime_subject import (
    ProductionRuntimeSubjectDecodeError,
    decode_production_runtime_subject,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_MAX_FILE_BYTES = 512 * 1024 * 1024
_SCHEMA_V01 = "ambit.production-native-node-evidence-transfer/v0.1"
_SCHEMA = "ambit.production-native-node-evidence-transfer/v0.2"
_EXECUTABLE_AUTHORITY_FILES = (
    "handoff.jsonl",
    "handoff.stderr",
    "runtime-provenance.json",
    "successful-exec.jsonl",
    "successful-exec.stderr",
)


class ProductionNativeEvidenceTransferError(RuntimeError):
    """Raised when node evidence is incomplete, changed, or misbound."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _stable(path: Path, trusted_uid: int, *, allow_empty: bool = True) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != trusted_uid
            or before.st_size > _MAX_FILE_BYTES
            or (not allow_empty and before.st_size < 1)
            or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeEvidenceTransferError(
            "node evidence is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNativeEvidenceTransferError(
            "node evidence changed while read"
        )
    return payload


def _executable_authority_sources(
    authority: object,
    *,
    run_id: str,
    trusted_uid: int,
) -> list[tuple[str, Path]]:
    if (
        not isinstance(authority, dict)
        or set(authority)
        != {
            "collector_exit_codes",
            "handoff_observations",
            "manifest_sha256",
            "output_directory",
            "successful_exec_observations",
        }
        or authority["collector_exit_codes"] != [0, 0]
        or any(
            isinstance(authority[name], bool)
            or not isinstance(authority[name], int)
            or authority[name] < 0
            for name in ("handoff_observations", "successful_exec_observations")
        )
    ):
        raise ProductionNativeEvidenceTransferError(
            "executable authority observation is invalid"
        )
    authority_root = Path(str(authority["output_directory"]))
    manifest_path = authority_root / "manifest.json"
    manifest_payload = _stable(manifest_path, trusted_uid, allow_empty=False)
    if hashlib.sha256(manifest_payload).hexdigest() != authority["manifest_sha256"]:
        raise ProductionNativeEvidenceTransferError(
            "executable authority manifest digest disagrees"
        )
    manifest = _document(manifest_payload, "executable authority manifest")
    files = manifest.get("files")
    if (
        manifest.get("schema_version")
        != "ambit.trusted-executable-authority-capture/v0.1"
        or manifest.get("run_id") != run_id
        or not isinstance(files, list)
        or [item.get("name") for item in files if isinstance(item, dict)]
        != list(_EXECUTABLE_AUTHORITY_FILES)
        or any(
            not isinstance(item, dict)
            or set(item) != {"name", "sha256", "size_bytes"}
            or _DIGEST.fullmatch(str(item.get("sha256", ""))) is None
            or isinstance(item.get("size_bytes"), bool)
            or not isinstance(item.get("size_bytes"), int)
            or item["size_bytes"] < 0
            for item in files
        )
    ):
        raise ProductionNativeEvidenceTransferError(
            "executable authority manifest is invalid"
        )
    result = [("executable-authority/manifest.json", manifest_path)]
    for binding in files:
        name = binding["name"]
        source = authority_root / name
        payload = _stable(source, trusted_uid, allow_empty=True)
        if (
            len(payload) != binding["size_bytes"]
            or hashlib.sha256(payload).hexdigest() != binding["sha256"]
        ):
            raise ProductionNativeEvidenceTransferError(
                "executable authority file digest disagrees"
            )
        result.append((f"executable-authority/{name}", source))
    return result


def _document(payload: bytes, label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeEvidenceTransferError(f"{label} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ProductionNativeEvidenceTransferError(f"{label} is noncanonical")
    return value


def _write_once(path: Path, payload: bytes, mode: int = 0o400) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        mode,
    )
    try:
        os.fchmod(descriptor, mode)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _relative(value: object) -> str:
    if not isinstance(value, str):
        raise ProductionNativeEvidenceTransferError("evidence path is invalid")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        raise ProductionNativeEvidenceTransferError("evidence path is invalid")
    if not path.parts or any(_NAME.fullmatch(part) is None for part in path.parts):
        raise ProductionNativeEvidenceTransferError("evidence path is invalid")
    return value


@dataclass(frozen=True)
class ProductionNativeNodeEvidenceBundle:
    """A canonical transfer manifest and its immutable local source paths."""

    manifest: bytes
    sources: tuple[tuple[str, Path], ...]
    trusted_uid: int


def _binding(relative: str, source: Path, trusted_uid: int) -> dict[str, object]:
    payload = _stable(source, trusted_uid)
    return {
        "path": _relative(relative),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
    }


def build_production_native_node_evidence_bundle(
    *,
    terminal_path: Path,
    seal_root: Path,
    step_number: int,
    trusted_uid: int = 0,
) -> ProductionNativeNodeEvidenceBundle:
    """Discover sealed streams plus the complete root-owned local task identities."""

    terminal_payload = _stable(terminal_path, trusted_uid, allow_empty=False)
    try:
        terminal = decode_production_distributed_capture_record(terminal_payload)
    except ProductionDistributedCaptureDecodeError as exc:
        raise ProductionNativeEvidenceTransferError(
            "node terminal is invalid"
        ) from exc
    if (
        not isinstance(terminal, ProductionNodeCaptureTerminal)
        or isinstance(step_number, bool)
        or not isinstance(step_number, int)
        or step_number < 0
    ):
        raise ProductionNativeEvidenceTransferError("node terminal is invalid")
    step_root = terminal_path.parent
    plan_path = step_root / "plan.json"
    registration_path = step_root / f"capture-ready.{terminal.node_name}.json"
    plan_payload = _stable(plan_path, trusted_uid, allow_empty=False)
    registration_payload = _stable(
        registration_path, trusted_uid, allow_empty=False
    )
    try:
        plan = decode_production_distributed_capture_plan(plan_payload)
        registration = decode_production_distributed_capture_record(
            registration_payload
        )
    except ProductionDistributedCaptureDecodeError as exc:
        raise ProductionNativeEvidenceTransferError(
            "node capture identity is invalid"
        ) from exc
    if (
        not isinstance(plan, ProductionDistributedCapturePlan)
        or not isinstance(registration, ProductionNodeCaptureReady)
        or plan.run_id != terminal.run_id
        or plan.job_id != terminal.job_id
        or registration.run_id != terminal.run_id
        or registration.job_id != terminal.job_id
        or registration.node_name != terminal.node_name
    ):
        raise ProductionNativeEvidenceTransferError(
            "node capture identity disagrees"
        )
    evidence_path = seal_root / "node-evidence-manifest.json"
    outcome_path = seal_root / "node-sensor-outcome.json"
    evidence_payload = _stable(evidence_path, trusted_uid, allow_empty=False)
    outcome_payload = _stable(outcome_path, trusted_uid, allow_empty=False)
    if (
        hashlib.sha256(evidence_payload).hexdigest()
        != terminal.evidence_manifest_sha256
        or hashlib.sha256(outcome_payload).hexdigest()
        != terminal.sensor_bundle_outcome_sha256
    ):
        raise ProductionNativeEvidenceTransferError(
            "node terminal disagrees with sealed evidence"
        )
    evidence = _document(evidence_payload, "node evidence manifest")
    if (
        evidence.get("schema_version")
        not in {
            "ambit.production-distributed-node-evidence/v0.1",
            "ambit.production-distributed-node-evidence/v0.2",
            "ambit.production-distributed-node-evidence/v0.3",
            "ambit.production-distributed-node-evidence/v0.4",
            "ambit.production-distributed-node-evidence/v0.5",
        }
        or
        evidence.get("run_id") != terminal.run_id
        or evidence.get("job_id") != terminal.job_id
        or evidence.get("node_name") != terminal.node_name
        or not isinstance(evidence.get("event_streams"), list)
        or not isinstance(evidence.get("channel_preconditions"), list)
    ):
        raise ProductionNativeEvidenceTransferError(
            "node evidence manifest identity disagrees"
        )
    sources: list[tuple[str, Path]] = [
        ("plan.json", plan_path),
        ("registration.json", registration_path),
        ("terminal.json", terminal_path),
        ("seal/node-evidence-manifest.json", evidence_path),
        ("seal/node-sensor-outcome.json", outcome_path),
    ]
    subject_root = step_root / "subjects"
    fork_root = step_root / "forks"
    try:
        subject_metadata = subject_root.lstat()
        fork_metadata = fork_root.lstat()
    except OSError as exc:
        raise ProductionNativeEvidenceTransferError(
            "task identity evidence is incomplete"
        ) from exc
    if any(
        stat.S_ISLNK(item.st_mode)
        or not stat.S_ISDIR(item.st_mode)
        or item.st_uid != trusted_uid
        for item in (subject_metadata, fork_metadata)
    ):
        raise ProductionNativeEvidenceTransferError(
            "task identity evidence is incomplete"
        )
    task_pattern = re.compile(
        rf"^{re.escape(terminal.node_name)}[.]([0-9]+)[.]json$"
    )
    subject_candidates = tuple(
        path
        for path in subject_root.iterdir()
        if path.name.startswith(f"{terminal.node_name}.")
    )
    fork_candidates = tuple(
        path
        for path in fork_root.iterdir()
        if path.name.startswith(f"{terminal.node_name}.")
    )
    subject_matches = tuple(
        (path, task_pattern.fullmatch(path.name)) for path in subject_candidates
    )
    fork_matches = tuple(
        (path, task_pattern.fullmatch(path.name)) for path in fork_candidates
    )
    if any(
        match is None
        or match.group(1) != str(int(match.group(1)))
        for _path, match in subject_matches + fork_matches
    ):
        raise ProductionNativeEvidenceTransferError(
            "task identity evidence is incomplete"
        )
    subject_paths = {
        int(match.group(1)): path
        for path, match in subject_matches
        if match is not None
    }
    fork_paths = {
        int(match.group(1)): path
        for path, match in fork_matches
        if match is not None
    }
    local_task_ids = tuple(sorted(subject_paths))
    if (
        not local_task_ids
        or len(subject_paths) != len(subject_candidates)
        or len(fork_paths) != len(fork_candidates)
        or local_task_ids != tuple(range(len(local_task_ids)))
        or set(subject_paths) != set(fork_paths)
    ):
        raise ProductionNativeEvidenceTransferError(
            "task identity evidence is incomplete"
        )
    expected_step_id = f"{terminal.job_id}.{step_number}"
    task_pids: dict[int, int] = {}
    for local_task_id in local_task_ids:
        subject_payload = _stable(
            subject_paths[local_task_id], trusted_uid, allow_empty=False
        )
        fork_payload = _stable(
            fork_paths[local_task_id], trusted_uid, allow_empty=False
        )
        try:
            subject = decode_production_runtime_subject(subject_payload)
            fork = decode_production_distributed_slurm_launch_record(fork_payload)
        except (
            ProductionRuntimeSubjectDecodeError,
            ProductionDistributedSlurmLaunchDecodeError,
        ) as exc:
            raise ProductionNativeEvidenceTransferError(
                "task identity evidence is invalid"
            ) from exc
        lifetime_sha256 = hashlib.sha256(
            subject.process_lifetime_identity.encode("ascii")
        ).hexdigest()
        if (
            not isinstance(fork, ProductionSlurmTaskForkObservation)
            or subject.run_id != terminal.run_id
            or subject.cluster_name != plan.cluster_name
            or subject.job_id != terminal.job_id
            or subject.step_id != expected_step_id
            or subject.node_name != terminal.node_name
            or fork.run_id != subject.run_id
            or fork.job_id != subject.job_id
            or fork.step_id != subject.step_id
            or fork.node_name != subject.node_name
            or fork.local_task_id != local_task_id
            or fork.task_pid != subject.pid
            or fork.boot_id != subject.boot_id
            or fork.process_start_ticks != subject.process_start_ticks
            or fork.step_cgroup_path != subject.cgroup_path
            or fork.step_cgroup_id != subject.cgroup_id
            or fork.process_lifetime_identity_sha256 != lifetime_sha256
        ):
            raise ProductionNativeEvidenceTransferError(
                "task identity evidence disagrees"
            )
        task_pids[local_task_id] = subject.pid
        sources.extend(
            (
                (
                    f"subjects/{terminal.node_name}.{local_task_id}.json",
                    subject_paths[local_task_id],
                ),
                (
                    f"forks/{terminal.node_name}.{local_task_id}.json",
                    fork_paths[local_task_id],
                ),
            )
        )
    for item in evidence["channel_preconditions"]:
        if not isinstance(item, dict):
            raise ProductionNativeEvidenceTransferError(
                "channel precondition binding is invalid"
            )
        channel = item.get("channel")
        path = Path(item.get("path", ""))
        if not isinstance(channel, str) or _NAME.fullmatch(channel) is None:
            raise ProductionNativeEvidenceTransferError(
                "channel precondition binding is invalid"
            )
        payload = _stable(path, trusted_uid, allow_empty=False)
        if hashlib.sha256(payload).hexdigest() != item.get("sha256"):
            raise ProductionNativeEvidenceTransferError(
                "channel precondition digest disagrees"
            )
        sources.append((f"preconditions/{channel}.json", path))
    if evidence["schema_version"].endswith(("/v0.3", "/v0.4", "/v0.5")):
        observations = evidence.get("snapshot_observations")
        if (
            not isinstance(observations, list)
            or [
                item.get("channel")
                for item in observations
                if isinstance(item, dict)
            ]
            != ["credential-context", "device-accelerator"]
        ):
            raise ProductionNativeEvidenceTransferError(
                "snapshot observation coverage is incomplete"
            )
        for item in observations:
            if not isinstance(item, dict):
                raise ProductionNativeEvidenceTransferError(
                    "snapshot observation binding is invalid"
                )
            channel = item["channel"]
            package = Path(item.get("package_directory", ""))
            manifest_path = package / "SHA256SUMS"
            manifest_payload = _stable(
                manifest_path, trusted_uid, allow_empty=False
            )
            if hashlib.sha256(manifest_payload).hexdigest() != item.get(
                "manifest_sha256"
            ):
                raise ProductionNativeEvidenceTransferError(
                    "snapshot observation manifest disagrees"
                )
            try:
                entries = tuple(package.iterdir())
            except OSError as exc:
                raise ProductionNativeEvidenceTransferError(
                    "snapshot observation package is unavailable"
                ) from exc
            payloads = {}
            for path in entries:
                if path.name == "SHA256SUMS":
                    continue
                if _NAME.fullmatch(path.name) is None:
                    raise ProductionNativeEvidenceTransferError(
                        "snapshot observation file name is invalid"
                    )
                payloads[path.name] = _stable(
                    path, trusted_uid, allow_empty=True
                )
            expected_manifest = "".join(
                f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
                for name in sorted(payloads)
            ).encode("ascii")
            if not payloads or manifest_payload != expected_manifest:
                raise ProductionNativeEvidenceTransferError(
                    "snapshot observation package is invalid"
                )
            sources.append((f"snapshots/{channel}/SHA256SUMS", manifest_path))
            sources.extend(
                (f"snapshots/{channel}/{name}", package / name)
                for name in sorted(payloads)
            )
    if evidence["schema_version"].endswith(("/v0.4", "/v0.5")):
        observations = evidence.get("invocation_observations")
        if (
            not isinstance(observations, list)
            or len(observations) != len(local_task_ids)
        ):
            raise ProductionNativeEvidenceTransferError(
                "invocation observation coverage is incomplete"
            )
        for local_task_id, item in zip(local_task_ids, observations):
            if (
                not isinstance(item, dict)
                or item.get("local_task_id") != local_task_id
                or item.get("task_pid") != task_pids[local_task_id]
                or _DIGEST.fullmatch(str(item.get("sha256", ""))) is None
            ):
                raise ProductionNativeEvidenceTransferError(
                    "invocation observation binding is invalid"
                )
            path = Path(str(item.get("path", "")))
            payload = _stable(path, trusted_uid, allow_empty=False)
            if hashlib.sha256(payload).hexdigest() != item["sha256"]:
                raise ProductionNativeEvidenceTransferError(
                    "invocation observation digest disagrees"
                )
            try:
                observation = decode_production_native_apptainer_invocation(
                    payload
                )
            except ProductionNativeApptainerObservationError as exc:
                raise ProductionNativeEvidenceTransferError(
                    "invocation observation is invalid"
                ) from exc
            if (
                observation.run_id != terminal.run_id
                or observation.job_id != terminal.job_id
                or observation.step_number != step_number
                or observation.node_name != terminal.node_name
                or observation.local_task_id != local_task_id
                or observation.task_pid != task_pids[local_task_id]
                or observation.global_task_id != item.get("global_task_id")
                or observation.apptainer_sha256
                != item.get("apptainer_sha256")
                or observation.image_sha256 != item.get("image_sha256")
                or observation.workload_argv_sha256
                != item.get("workload_argv_sha256")
            ):
                raise ProductionNativeEvidenceTransferError(
                    "invocation observation identity disagrees"
                )
            sources.append(
                (
                    f"invocations/{terminal.node_name}.{local_task_id}.json",
                    path,
                )
            )
    stream_channels = [
        item.get("channel") if isinstance(item, dict) else None
        for item in evidence["event_streams"]
    ]
    if not evidence["schema_version"].endswith("/v0.1"):
        network_ids = [
            item.get("local_task_id")
            for item in evidence["event_streams"][2:]
            if isinstance(item, dict)
        ]
        if (
            stream_channels[:2] != ["process-lifecycle", "filesystem"]
            or stream_channels[2:] != ["network-service"] * len(local_task_ids)
            or network_ids != list(local_task_ids)
        ):
            raise ProductionNativeEvidenceTransferError(
                "event stream rank coverage is incomplete"
            )
    for item in evidence["event_streams"]:
        if not isinstance(item, dict):
            raise ProductionNativeEvidenceTransferError(
                "event stream binding is invalid"
            )
        channel = item.get("channel")
        output = Path(item.get("output_directory", ""))
        if not isinstance(channel, str) or _NAME.fullmatch(channel) is None:
            raise ProductionNativeEvidenceTransferError(
                "event stream channel is invalid"
            )
        manifest_path = output / "manifest.json"
        manifest_payload = _stable(manifest_path, trusted_uid, allow_empty=False)
        if hashlib.sha256(manifest_payload).hexdigest() != item.get("manifest_sha256"):
            raise ProductionNativeEvidenceTransferError(
                "event stream manifest digest disagrees"
            )
        stream = _document(manifest_payload, "event stream manifest")
        files = stream.get("files")
        if stream.get("run_id") != terminal.run_id or not isinstance(files, list):
            raise ProductionNativeEvidenceTransferError(
                "event stream manifest identity disagrees"
            )
        local_task_id = item.get("local_task_id")
        if not evidence["schema_version"].endswith("/v0.1"):
            if channel == "network-service":
                if (
                    isinstance(local_task_id, bool)
                    or not isinstance(local_task_id, int)
                    or local_task_id not in local_task_ids
                ):
                    raise ProductionNativeEvidenceTransferError(
                        "network stream rank binding is invalid"
                    )
                stream_root = f"streams/{channel}/rank-{local_task_id}"
            elif local_task_id is not None:
                raise ProductionNativeEvidenceTransferError(
                    "non-network stream has a rank binding"
                )
            else:
                stream_root = f"streams/{channel}"
        else:
            if local_task_id is not None:
                raise ProductionNativeEvidenceTransferError(
                    "legacy stream has a rank binding"
                )
            stream_root = f"streams/{channel}"
        sources.append((f"{stream_root}/manifest.json", manifest_path))
        for binding in files:
            if not isinstance(binding, dict):
                raise ProductionNativeEvidenceTransferError(
                    "event stream file binding is invalid"
                )
            name = binding.get("name")
            if not isinstance(name, str) or _NAME.fullmatch(name) is None:
                raise ProductionNativeEvidenceTransferError(
                    "event stream file name is invalid"
                )
            source = output / name
            payload = _stable(source, trusted_uid)
            if (
                len(payload) != binding.get("size_bytes")
                or hashlib.sha256(payload).hexdigest() != binding.get("sha256")
            ):
                raise ProductionNativeEvidenceTransferError(
                    "event stream file digest disagrees"
                )
            sources.append((f"{stream_root}/{name}", source))
    if evidence["schema_version"].endswith("/v0.5"):
        authority = evidence.get("executable_authority_observation")
        if authority is None:
            failure_codes = evidence.get("failure_codes")
            if (
                terminal.qualified
                or not isinstance(failure_codes, list)
                or not any(
                    isinstance(code, str)
                    and code.startswith("executable-authority-")
                    for code in failure_codes
                )
            ):
                raise ProductionNativeEvidenceTransferError(
                    "executable authority observation is missing"
                )
        else:
            sources.extend(
                _executable_authority_sources(
                    authority,
                    run_id=terminal.run_id,
                    trusted_uid=trusted_uid,
                )
            )
    names = tuple(item[0] for item in sources)
    if len(set(names)) != len(names):
        raise ProductionNativeEvidenceTransferError("evidence path is duplicated")
    files = tuple(
        _binding(relative, source, trusted_uid) for relative, source in sources
    )
    manifest = _canonical({
        "schema_version": _SCHEMA,
        "run_id": terminal.run_id,
        "job_id": terminal.job_id,
        "step_number": step_number,
        "node_name": terminal.node_name,
        "files": list(files),
    })
    return ProductionNativeNodeEvidenceBundle(manifest, tuple(sources), trusted_uid)


def _manifest(payload: bytes) -> dict[str, object]:
    value = _document(payload, "transfer manifest")
    files = value.get("files")
    if (
        value.get("schema_version") not in {_SCHEMA_V01, _SCHEMA}
        or not isinstance(value.get("run_id"), str)
        or isinstance(value.get("job_id"), bool)
        or not isinstance(value.get("job_id"), int)
        or value["job_id"] < 1
        or isinstance(value.get("step_number"), bool)
        or not isinstance(value.get("step_number"), int)
        or value["step_number"] < 0
        or not isinstance(value.get("node_name"), str)
        or _NAME.fullmatch(value["node_name"]) is None
        or not isinstance(files, list)
        or not files
    ):
        raise ProductionNativeEvidenceTransferError("transfer manifest is invalid")
    names = []
    for item in files:
        if (
            not isinstance(item, dict)
            or set(item) != {"path", "sha256", "size_bytes"}
            or _DIGEST.fullmatch(item.get("sha256", "")) is None
            or isinstance(item.get("size_bytes"), bool)
            or not isinstance(item.get("size_bytes"), int)
            or not 0 <= item["size_bytes"] <= _MAX_FILE_BYTES
        ):
            raise ProductionNativeEvidenceTransferError("transfer file is invalid")
        names.append(_relative(item["path"]))
    if len(set(names)) != len(names):
        raise ProductionNativeEvidenceTransferError("transfer file is duplicated")
    return value


class ProductionNativeEvidenceTransferStore:
    """Atomically receive node packages below the coordinator evidence root."""

    def __init__(self, *, root: Path, trusted_uid: int = 0) -> None:
        metadata = root.lstat()
        if (
            not root.is_absolute()
            or ".." in root.parts
            or stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != trusted_uid
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ProductionNativeEvidenceTransferError("transfer root is unsafe")
        self.root = root
        self.trusted_uid = trusted_uid
        self._lock = threading.Lock()

    def _paths(self, manifest: dict[str, object]) -> tuple[Path, Path]:
        parent = (
            self.root
            / f"job_{manifest['job_id']}"
            / f"step_{manifest['step_number']}"
            / "node-packages"
        )
        final = parent / str(manifest["node_name"])
        return final.with_name(final.name + ".partial"), final

    def _request_manifest(
        self, request: dict[str, object]
    ) -> tuple[bytes, dict[str, object], Path]:
        required = {
            "run_id", "job_id", "step_number", "node_name", "manifest_sha256"
        }
        if (
            not required.issubset(request)
            or not isinstance(request["run_id"], str)
            or isinstance(request["job_id"], bool)
            or not isinstance(request["job_id"], int)
            or request["job_id"] < 1
            or isinstance(request["step_number"], bool)
            or not isinstance(request["step_number"], int)
            or request["step_number"] < 0
            or not isinstance(request["node_name"], str)
            or _NAME.fullmatch(request["node_name"]) is None
            or not isinstance(request["manifest_sha256"], str)
            or _DIGEST.fullmatch(request["manifest_sha256"]) is None
        ):
            raise ProductionNativeEvidenceTransferError("transfer identity is invalid")
        partial, _final = self._paths(
            {
                "job_id": request["job_id"],
                "step_number": request["step_number"],
                "node_name": request["node_name"],
            }
        )
        try:
            manifest_payload = _stable(
                partial / "transfer-manifest.json",
                self.trusted_uid,
                allow_empty=False,
            )
        except ProductionNativeEvidenceTransferError:
            raise ProductionNativeEvidenceTransferError(
                "transfer is not active"
            ) from None
        manifest = _manifest(manifest_payload)
        if (
            manifest["run_id"] != request["run_id"]
            or hashlib.sha256(manifest_payload).hexdigest()
            != request["manifest_sha256"]
        ):
            raise ProductionNativeEvidenceTransferError("transfer is not active")
        return manifest_payload, manifest, partial

    def accept(self, payload: bytes, expected_node: str | None = None) -> bytes:
        request = _document(payload, "transfer request")
        action = request.get("action")
        with self._lock:
            if action == "begin" and set(request) == {"action", "manifest"}:
                manifest_payload = _canonical(request["manifest"])
                manifest = _manifest(manifest_payload)
                if expected_node is not None and manifest["node_name"] != expected_node:
                    raise ProductionNativeEvidenceTransferError(
                        "transfer node disagrees with authenticated peer"
                    )
                partial, final = self._paths(manifest)
                if final.exists():
                    retained = _stable(
                        final / "transfer-manifest.json",
                        self.trusted_uid,
                        allow_empty=False,
                    )
                    if retained != manifest_payload:
                        raise ProductionNativeEvidenceTransferError(
                            "transfer identity was already used"
                        )
                    self.verify(manifest_payload)
                    return _canonical({
                        "disposition": "committed", "verification": "pass"
                    })
                if partial.exists():
                    retained = _stable(
                        partial / "transfer-manifest.json",
                        self.trusted_uid,
                        allow_empty=False,
                    )
                    if retained != manifest_payload:
                        raise ProductionNativeEvidenceTransferError(
                            "transfer identity was already used"
                        )
                    return _canonical({
                        "disposition": "ready", "verification": "pass"
                    })
                partial.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                partial.mkdir(mode=0o700)
                for item in manifest["files"]:
                    target = partial / str(item["path"])
                    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    descriptor = os.open(
                        target,
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                        0o600,
                    )
                    os.close(descriptor)
                _write_once(partial / "transfer-manifest.json", manifest_payload)
                _write_once(
                    partial / "transfer-start.json",
                    _canonical({
                        "manifest_sha256": hashlib.sha256(
                            manifest_payload
                        ).hexdigest(),
                        "started_at_utc": datetime.now(timezone.utc).isoformat(
                            timespec="microseconds"
                        ).replace("+00:00", "Z"),
                        "started_monotonic_ns": time.monotonic_ns(),
                    }),
                )
                return _canonical({"disposition": "ready", "verification": "pass"})
            try:
                manifest_payload, manifest, partial = self._request_manifest(request)
            except (FileNotFoundError, OSError):
                raise ProductionNativeEvidenceTransferError(
                    "transfer is not active"
                ) from None
            if expected_node is not None and manifest["node_name"] != expected_node:
                raise ProductionNativeEvidenceTransferError(
                    "transfer node disagrees with authenticated peer"
                )
            files = {item["path"]: item for item in manifest["files"]}
            if action == "chunk" and set(request) == {
                "action", "data_base64", "job_id", "manifest_sha256",
                "node_name", "offset", "path", "run_id", "step_number"
            }:
                relative = _relative(request["path"])
                item = files.get(relative)
                if item is None:
                    raise ProductionNativeEvidenceTransferError("chunk path is unbound")
                try:
                    data = base64.b64decode(request["data_base64"], validate=True)
                except (TypeError, ValueError) as exc:
                    raise ProductionNativeEvidenceTransferError("chunk is invalid") from exc
                target = partial / relative
                offset = request["offset"]
                size = target.stat().st_size if target.exists() else 0
                if (
                    isinstance(offset, bool)
                    or not isinstance(offset, int)
                    or not data
                    or offset + len(data) > item["size_bytes"]
                ):
                    raise ProductionNativeEvidenceTransferError("chunk offset is invalid")
                if offset < size:
                    retained = _stable(target, self.trusted_uid)
                    if retained[offset:offset + len(data)] != data:
                        raise ProductionNativeEvidenceTransferError(
                            "replayed chunk disagrees"
                        )
                    return _canonical({
                        "disposition": "retained", "verification": "pass"
                    })
                if offset != size:
                    raise ProductionNativeEvidenceTransferError(
                        "chunk offset is invalid"
                    )
                descriptor = os.open(
                    target,
                    os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                )
                try:
                    os.write(descriptor, data)
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                return _canonical({"disposition": "retained", "verification": "pass"})
            if action == "commit" and set(request) == {
                "action", "job_id", "manifest_sha256", "node_name", "run_id",
                "step_number",
            }:
                for relative, item in files.items():
                    source = partial / relative
                    data = _stable(source, self.trusted_uid)
                    if (
                        len(data) != item["size_bytes"]
                        or hashlib.sha256(data).hexdigest() != item["sha256"]
                    ):
                        raise ProductionNativeEvidenceTransferError(
                            "transferred evidence digest disagrees"
                        )
                    os.chmod(source, 0o400)
                start_payload = _stable(
                    partial / "transfer-start.json",
                    self.trusted_uid,
                    allow_empty=False,
                )
                start = _document(start_payload, "transfer start")
                completed_monotonic_ns = time.monotonic_ns()
                started_monotonic_ns = start.get("started_monotonic_ns")
                if (
                    set(start)
                    != {
                        "manifest_sha256",
                        "started_at_utc",
                        "started_monotonic_ns",
                    }
                    or start.get("manifest_sha256") != request["manifest_sha256"]
                    or isinstance(started_monotonic_ns, bool)
                    or not isinstance(started_monotonic_ns, int)
                    or completed_monotonic_ns < started_monotonic_ns
                ):
                    raise ProductionNativeEvidenceTransferError(
                        "transfer timing boundary is invalid"
                    )
                _write_once(
                    partial / "transfer-receipt.json",
                    _canonical({
                        "schema_version": (
                            "ambit.production-native-node-evidence-"
                            "transfer-receipt/v0.1"
                        ),
                        "run_id": manifest["run_id"],
                        "job_id": manifest["job_id"],
                        "step_number": manifest["step_number"],
                        "node_name": manifest["node_name"],
                        "manifest_sha256": request["manifest_sha256"],
                        "started_at_utc": start["started_at_utc"],
                        "completed_at_utc": datetime.now(
                            timezone.utc
                        ).isoformat(timespec="microseconds").replace(
                            "+00:00", "Z"
                        ),
                        "transfer_duration_ns": (
                            completed_monotonic_ns - started_monotonic_ns
                        ),
                        "file_count": len(files),
                        "total_bytes": sum(
                            item["size_bytes"] for item in files.values()
                        ),
                    }),
                )
                final = partial.with_name(partial.name.removesuffix(".partial"))
                partial.rename(final)
                return _canonical({"disposition": "committed", "verification": "pass"})
        raise ProductionNativeEvidenceTransferError("transfer request is invalid")

    def verify(self, manifest_payload: bytes) -> Path:
        manifest = _manifest(manifest_payload)
        _partial, final = self._paths(manifest)
        retained = _stable(
            final / "transfer-manifest.json", self.trusted_uid, allow_empty=False
        )
        if retained != manifest_payload:
            raise ProductionNativeEvidenceTransferError("retained manifest disagrees")
        for item in manifest["files"]:
            payload = _stable(final / str(item["path"]), self.trusted_uid)
            if (
                len(payload) != item["size_bytes"]
                or hashlib.sha256(payload).hexdigest() != item["sha256"]
            ):
                raise ProductionNativeEvidenceTransferError("retained evidence disagrees")
        receipt_payload = _stable(
            final / "transfer-receipt.json", self.trusted_uid, allow_empty=False
        )
        receipt = _document(receipt_payload, "transfer receipt")
        expected_receipt_fields = {
            "schema_version", "run_id", "job_id", "step_number", "node_name",
            "manifest_sha256", "started_at_utc", "completed_at_utc",
            "transfer_duration_ns", "file_count", "total_bytes",
        }
        duration = receipt.get("transfer_duration_ns")
        if (
            set(receipt) != expected_receipt_fields
            or receipt.get("schema_version")
            != "ambit.production-native-node-evidence-transfer-receipt/v0.1"
            or receipt.get("run_id") != manifest["run_id"]
            or receipt.get("job_id") != manifest["job_id"]
            or receipt.get("step_number") != manifest["step_number"]
            or receipt.get("node_name") != manifest["node_name"]
            or receipt.get("manifest_sha256")
            != hashlib.sha256(manifest_payload).hexdigest()
            or receipt.get("file_count") != len(manifest["files"])
            or receipt.get("total_bytes")
            != sum(item["size_bytes"] for item in manifest["files"])
            or isinstance(duration, bool)
            or not isinstance(duration, int)
            or duration < 0
        ):
            raise ProductionNativeEvidenceTransferError(
                "transfer receipt disagrees"
            )
        return final

    def verify_terminal(
        self, *, terminal: dict[str, object], step_number: int
    ) -> Path:
        """Require a committed package containing the exact canonical terminal."""

        if (
            not isinstance(terminal, dict)
            or isinstance(step_number, bool)
            or not isinstance(step_number, int)
            or step_number < 0
        ):
            raise ProductionNativeEvidenceTransferError(
                "terminal transfer identity is invalid"
            )
        run_id = terminal.get("run_id")
        job_id = terminal.get("job_id")
        node_name = terminal.get("node_name")
        if (
            not isinstance(run_id, str)
            or isinstance(job_id, bool)
            or not isinstance(job_id, int)
            or job_id < 1
            or not isinstance(node_name, str)
            or _NAME.fullmatch(node_name) is None
        ):
            raise ProductionNativeEvidenceTransferError(
                "terminal transfer identity is invalid"
            )
        _partial, final = self._paths({
            "job_id": job_id,
            "step_number": step_number,
            "node_name": node_name,
        })
        try:
            manifest_payload = _stable(
                final / "transfer-manifest.json",
                self.trusted_uid,
                allow_empty=False,
            )
        except ProductionNativeEvidenceTransferError:
            raise ProductionNativeEvidenceTransferError(
                "terminal evidence package is not committed"
            ) from None
        manifest = _manifest(manifest_payload)
        if (
            manifest["run_id"] != run_id
            or manifest["job_id"] != job_id
            or manifest["step_number"] != step_number
            or manifest["node_name"] != node_name
        ):
            raise ProductionNativeEvidenceTransferError(
                "terminal evidence package identity disagrees"
            )
        self.verify(manifest_payload)
        if _stable(
            final / "terminal.json", self.trusted_uid, allow_empty=False
        ) != _canonical(terminal):
            raise ProductionNativeEvidenceTransferError(
                "committed terminal disagrees"
            )
        return final

    def allocation_metrics(
        self,
        *,
        run_id: str,
        job_id: int,
        step_number: int,
        expected_nodes: tuple[str, ...],
    ) -> dict[str, object]:
        """Replay every node package and aggregate same-clock transfer metrics."""

        if (
            not isinstance(run_id, str)
            or not run_id
            or isinstance(job_id, bool)
            or not isinstance(job_id, int)
            or job_id < 1
            or isinstance(step_number, bool)
            or not isinstance(step_number, int)
            or step_number < 0
            or not isinstance(expected_nodes, tuple)
            or expected_nodes != tuple(sorted(set(expected_nodes)))
            or len(expected_nodes) < 2
            or any(
                not isinstance(node, str) or _NAME.fullmatch(node) is None
                for node in expected_nodes
            )
        ):
            raise ProductionNativeEvidenceTransferError(
                "allocation transfer identity is invalid"
            )
        receipts = []
        for node_name in expected_nodes:
            _partial, final = self._paths({
                "job_id": job_id,
                "step_number": step_number,
                "node_name": node_name,
            })
            manifest_payload = _stable(
                final / "transfer-manifest.json",
                self.trusted_uid,
                allow_empty=False,
            )
            manifest = _manifest(manifest_payload)
            if manifest["run_id"] != run_id:
                raise ProductionNativeEvidenceTransferError(
                    "allocation node package identity disagrees"
                )
            self.verify(manifest_payload)
            receipts.append(
                _document(
                    _stable(
                        final / "transfer-receipt.json",
                        self.trusted_uid,
                        allow_empty=False,
                    ),
                    "transfer receipt",
                )
            )
        return {
            "node_count": len(receipts),
            "file_count": sum(item["file_count"] for item in receipts),
            "total_bytes": sum(item["total_bytes"] for item in receipts),
            "max_transfer_duration_ns": max(
                item["transfer_duration_ns"] for item in receipts
            ),
            "node_transfers": [
                {
                    "node_name": item["node_name"],
                    "file_count": item["file_count"],
                    "total_bytes": item["total_bytes"],
                    "transfer_duration_ns": item["transfer_duration_ns"],
                }
                for item in receipts
            ],
        }


Sender = Callable[[bytes], bytes]


def transfer_production_native_node_evidence_bundle(
    *,
    bundle: ProductionNativeNodeEvidenceBundle,
    send: Sender,
    chunk_bytes: int = 32 * 1024,
) -> None:
    """Send one bounded manifest-first stream and require atomic commit."""

    if (
        not isinstance(bundle, ProductionNativeNodeEvidenceBundle)
        or not callable(send)
        or isinstance(chunk_bytes, bool)
        or not isinstance(chunk_bytes, int)
        or not 1 <= chunk_bytes <= 32 * 1024
    ):
        raise ProductionNativeEvidenceTransferError("transfer inputs are invalid")
    manifest = _manifest(bundle.manifest)
    response = send(_canonical({"action": "begin", "manifest": manifest}))
    begin_disposition = _document(response, "transfer response").get(
        "disposition"
    )
    if begin_disposition == "committed":
        return
    if begin_disposition != "ready":
        raise ProductionNativeEvidenceTransferError("transfer was not admitted")
    digest = hashlib.sha256(bundle.manifest).hexdigest()
    identity = {
        "job_id": manifest["job_id"],
        "manifest_sha256": digest,
        "node_name": manifest["node_name"],
        "run_id": manifest["run_id"],
        "step_number": manifest["step_number"],
    }
    expected = {item["path"]: item for item in manifest["files"]}
    if set(expected) != {item[0] for item in bundle.sources}:
        raise ProductionNativeEvidenceTransferError("bundle sources disagree")
    for relative, source in bundle.sources:
        payload = _stable(source, bundle.trusted_uid)
        item = expected[relative]
        if hashlib.sha256(payload).hexdigest() != item["sha256"]:
            raise ProductionNativeEvidenceTransferError("source changed after manifest")
        for offset in range(0, len(payload), chunk_bytes):
            response = send(_canonical({
                "action": "chunk",
                "data_base64": base64.b64encode(payload[offset:offset + chunk_bytes]).decode("ascii"),
                **identity,
                "offset": offset,
                "path": relative,
            }))
            if _document(response, "transfer response").get("disposition") != "retained":
                raise ProductionNativeEvidenceTransferError("chunk was not retained")
        if not payload:
            target = expected[relative]
            if target["size_bytes"] != 0:
                raise ProductionNativeEvidenceTransferError("empty source disagrees")
    response = send(_canonical({"action": "commit", **identity}))
    if _document(response, "transfer response").get("disposition") != "committed":
        raise ProductionNativeEvidenceTransferError("transfer was not committed")
