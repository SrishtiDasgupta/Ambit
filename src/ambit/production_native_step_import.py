"""Preserve and replay exact registered native step evidence for a frozen task."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath

from .production_native_evidence_transfer import (
    ProductionNativeEvidenceTransferError,
    ProductionNativeEvidenceTransferStore,
)
from .production_native_apptainer_observation import (
    ProductionNativeApptainerObservationError,
    decode_production_native_apptainer_invocation,
)
from .production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    ProductionNativeRunRegistryError,
    decode_production_native_run_binding,
    decode_production_native_run_plan,
    run_binding_matches_plan,
)
from .schemas.sensor_bundle import SensorChannel
from .schemas.production_distributed_slurm_launch import (
    ProductionSlurmTaskForkObservation,
)
from .schemas.task_authority import TaskAuthorityValidationError
from .storage.json_task_authority import decode_task_authority_contract
from .storage.json_production_distributed_slurm_launch import (
    ProductionDistributedSlurmLaunchDecodeError,
    decode_production_distributed_slurm_launch_record,
)
from .storage.json_production_runtime_subject import (
    ProductionRuntimeSubjectDecodeError,
    decode_production_runtime_subject,
)


SCHEMA_V01 = "ambit.lammps-native-evidence-import/v0.1"
STATUS_V01 = "native-evidence-imported-not-authority-measured"
SCHEMA_V02 = "ambit.lammps-native-evidence-import/v0.2"
STATUS_V02 = "native-evidence-imported-authority-preregistered-not-measured"
SCHEMA = "ambit.lammps-native-evidence-import/v0.3"
STATUS = "native-evidence-imported-rank-bound-not-measured"
SCHEMA_V04 = "ambit.lammps-native-evidence-import/v0.4"
STATUS_V04 = "native-evidence-imported-invocation-preregistered-not-measured"
SCHEMA_V05 = "ambit.lammps-native-evidence-import/v0.5"
STATUS_V05 = "native-evidence-imported-live-applicability-not-measured"
SCHEMA_V06 = "ambit.lammps-native-evidence-import/v0.6"
STATUS_V06 = STATUS_V05
GENERIC_SCHEMA = "ambit.production-native-step-import/v0.1"
GENERIC_STATUS = "native-step-imported-not-authority-measured"
TRANSFER_SCHEMA_V01 = "ambit.production-native-node-evidence-transfer/v0.1"
TRANSFER_SCHEMA = "ambit.production-native-node-evidence-transfer/v0.2"
RECEIPT_SCHEMA = "ambit.production-native-node-evidence-transfer-receipt/v0.1"
NODE_SCHEMAS = {
    "ambit.production-distributed-node-evidence/v0.1",
    "ambit.production-distributed-node-evidence/v0.2",
    "ambit.production-distributed-node-evidence/v0.3",
    "ambit.production-distributed-node-evidence/v0.4",
    "ambit.production-distributed-node-evidence/v0.5",
}
EVENT_STREAM_CHANNELS = tuple(item.value for item in tuple(SensorChannel)[:3])
PRECONDITION_CHANNELS = tuple(item.value for item in SensorChannel)
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,255}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")
_MAX_FILE_BYTES = 512 * 1024 * 1024
_EXECUTABLE_AUTHORITY_FILES = (
    "handoff.jsonl",
    "handoff.stderr",
    "runtime-provenance.json",
    "successful-exec.jsonl",
    "successful-exec.stderr",
)


class NativeStepImportError(ValueError):
    """Raised when retained native evidence cannot be preserved exactly."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _read(
    path: Path,
    field: str,
    *,
    trusted_uid: int | None = None,
    allow_empty: bool = False,
    allow_group_writable: bool = False,
) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (not allow_empty and before.st_size < 1)
            or before.st_mode & stat.S_IWOTH
            or (not allow_group_writable and before.st_mode & stat.S_IWGRP)
            or (trusted_uid is not None and before.st_uid != trusted_uid)
        ):
            raise OSError("unsafe")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise NativeStepImportError(f"{field} is unavailable or unsafe") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_uid,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    payload = b"".join(chunks)
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise NativeStepImportError(f"{field} changed while read")
    return payload


def _document(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise NativeStepImportError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise NativeStepImportError(f"{field} is noncanonical")
    return value


def _relative(value: object) -> str:
    if not isinstance(value, str):
        raise NativeStepImportError("transfer path is invalid")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or ".." in path.parts
        or not path.parts
        or path.as_posix() != value
        or any(_NAME.fullmatch(part) is None for part in path.parts)
    ):
        raise NativeStepImportError("transfer path is invalid")
    return value


def _bindings(value: object) -> dict[str, dict[str, object]]:
    if not isinstance(value, list) or not value:
        raise NativeStepImportError("transfer files are invalid")
    result: dict[str, dict[str, object]] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {"path", "sha256", "size_bytes"}:
            raise NativeStepImportError("transfer file is invalid")
        name = _relative(item.get("path"))
        digest = item.get("sha256")
        size = item.get("size_bytes")
        if (
            name in result
            or not isinstance(digest, str)
            or _SHA.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or not 0 <= size <= _MAX_FILE_BYTES
        ):
            raise NativeStepImportError("transfer file is invalid")
        result[name] = item
    return result


def _verify_binding(
    root: Path,
    name: str,
    binding: dict[str, object],
    *,
    trusted_uid: int | None,
) -> bytes:
    payload = _read(
        root / name,
        name,
        trusted_uid=trusted_uid,
        allow_empty=True,
    )
    if len(payload) != binding["size_bytes"] or _sha(payload) != binding["sha256"]:
        raise NativeStepImportError("transferred evidence digest disagrees")
    return payload


def _inspect_node(
    *,
    root: Path,
    run_id: str,
    job_id: int,
    step_number: int,
    node_name: str,
    expected_manifest_sha256: str,
    trusted_uid: int | None,
    required_transfer_schema: str | None = None,
) -> dict[str, object]:
    manifest_payload = _read(
        root / "transfer-manifest.json",
        "transfer manifest",
        trusted_uid=trusted_uid,
    )
    if _sha(manifest_payload) != expected_manifest_sha256:
        raise NativeStepImportError("node manifest selector disagrees")
    manifest = _document(manifest_payload, "transfer manifest")
    if (
        manifest.get("schema_version")
        not in {TRANSFER_SCHEMA_V01, TRANSFER_SCHEMA}
        or (
            required_transfer_schema is not None
            and manifest.get("schema_version") != required_transfer_schema
        )
        or manifest.get("run_id") != run_id
        or manifest.get("job_id") != job_id
        or manifest.get("step_number") != step_number
        or manifest.get("node_name") != node_name
    ):
        raise NativeStepImportError("transfer identity disagrees")
    bindings = _bindings(manifest.get("files"))
    payloads = {
        name: _verify_binding(root, name, binding, trusted_uid=trusted_uid)
        for name, binding in bindings.items()
    }
    receipt = _document(
        _read(
            root / "transfer-receipt.json",
            "transfer receipt",
            trusted_uid=trusted_uid,
        ),
        "transfer receipt",
    )
    if (
        receipt.get("schema_version") != RECEIPT_SCHEMA
        or receipt.get("run_id") != run_id
        or receipt.get("job_id") != job_id
        or receipt.get("step_number") != step_number
        or receipt.get("node_name") != node_name
        or receipt.get("manifest_sha256") != expected_manifest_sha256
        or receipt.get("file_count") != len(bindings)
        or receipt.get("total_bytes")
        != sum(int(item["size_bytes"]) for item in bindings.values())
    ):
        raise NativeStepImportError("transfer receipt disagrees")
    node_payload = payloads.get("seal/node-evidence-manifest.json")
    outcome_payload = payloads.get("seal/node-sensor-outcome.json")
    if node_payload is None or outcome_payload is None:
        raise NativeStepImportError("sealed node evidence is absent")
    node = _document(node_payload, "node evidence manifest")
    outcome = _document(outcome_payload, "node sensor outcome")
    preconditions = node.get("channel_preconditions")
    streams = node.get("event_streams")
    if (
        node.get("schema_version") not in NODE_SCHEMAS
        or node.get("run_id") != run_id
        or node.get("job_id") != job_id
        or node.get("node_name") != node_name
        or node.get("failure_codes") != []
        or not isinstance(preconditions, list)
        or not isinstance(streams, list)
        or [item.get("channel") for item in preconditions if isinstance(item, dict)]
        != list(PRECONDITION_CHANNELS)
        or [item.get("channel") for item in streams[:2] if isinstance(item, dict)]
        != list(EVENT_STREAM_CHANNELS[:2])
        or outcome.get("qualified") is not True
        or outcome.get("failure_codes") != []
        or outcome.get("evidence_manifest_sha256") != _sha(node_payload)
    ):
        raise NativeStepImportError("sealed node evidence is unqualified")
    precondition_digests: dict[str, str] = {}
    for item in preconditions:
        assert isinstance(item, dict)
        channel = str(item["channel"])
        name = f"preconditions/{channel}.json"
        payload = payloads.get(name)
        if payload is None or item.get("sha256") != _sha(payload):
            raise NativeStepImportError("channel precondition disagrees")
        precondition_digests[channel] = _sha(payload)
    observed_network_ranks: list[int] = []
    for item in streams:
        assert isinstance(item, dict)
        channel = str(item["channel"])
        local_task_id = item.get("local_task_id")
        if not node["schema_version"].endswith("/v0.1") and channel == "network-service":
            if isinstance(local_task_id, bool) or not isinstance(local_task_id, int):
                raise NativeStepImportError(
                    "network stream rank binding is invalid"
                )
            observed_network_ranks.append(local_task_id)
            stream_root = f"streams/{channel}/rank-{local_task_id}"
        else:
            if local_task_id is not None:
                raise NativeStepImportError(
                    "event stream rank binding is invalid"
                )
            stream_root = f"streams/{channel}"
        stream_manifest = payloads.get(f"{stream_root}/manifest.json")
        exit_codes = item.get("collector_exit_codes")
        if (
            stream_manifest is None
            or item.get("manifest_sha256") != _sha(stream_manifest)
            or not isinstance(exit_codes, list)
            or not exit_codes
            or any(value != 0 for value in exit_codes)
        ):
            raise NativeStepImportError("event stream is unqualified")
    if not node["schema_version"].endswith("/v0.1"):
        if (
            [item.get("channel") for item in streams[2:] if isinstance(item, dict)]
            != ["network-service"] * len(streams[2:])
            or observed_network_ranks != list(range(len(observed_network_ranks)))
        ):
            raise NativeStepImportError(
                "network stream rank coverage is incomplete"
            )
    elif [item.get("channel") for item in streams if isinstance(item, dict)] != list(
        EVENT_STREAM_CHANNELS
    ):
        raise NativeStepImportError("event stream coverage is incomplete")
    if node["schema_version"].endswith("/v0.5"):
        authority = node.get("executable_authority_observation")
        authority_manifest_payload = payloads.get(
            "executable-authority/manifest.json"
        )
        if (
            not isinstance(authority, dict)
            or authority.get("collector_exit_codes") != [0, 0]
            or authority_manifest_payload is None
            or authority.get("manifest_sha256")
            != _sha(authority_manifest_payload)
        ):
            raise NativeStepImportError(
                "executable authority observation is unqualified"
            )
        authority_manifest = _document(
            authority_manifest_payload, "executable authority manifest"
        )
        authority_files = authority_manifest.get("files")
        if (
            authority_manifest.get("schema_version")
            != "ambit.trusted-executable-authority-capture/v0.1"
            or authority_manifest.get("run_id") != run_id
            or not isinstance(authority_files, list)
            or [
                binding.get("name")
                for binding in authority_files
                if isinstance(binding, dict)
            ]
            != list(_EXECUTABLE_AUTHORITY_FILES)
            or any(
                not isinstance(binding, dict)
                or set(binding) != {"name", "sha256", "size_bytes"}
                or _SHA.fullmatch(str(binding.get("sha256", ""))) is None
                or isinstance(binding.get("size_bytes"), bool)
                or not isinstance(binding.get("size_bytes"), int)
                or binding["size_bytes"] < 0
                or payloads.get(
                    f"executable-authority/{binding.get('name', '')}"
                )
                is None
                or len(
                    payloads[
                        f"executable-authority/{binding.get('name', '')}"
                    ]
                )
                != binding.get("size_bytes")
                or _sha(
                    payloads[
                        f"executable-authority/{binding.get('name', '')}"
                    ]
                )
                != binding.get("sha256")
                for binding in authority_files
            )
        ):
            raise NativeStepImportError(
                "executable authority package is invalid"
            )
    result: dict[str, object] = {
        "node_name": node_name,
        "transfer_manifest_sha256": expected_manifest_sha256,
        "file_count": len(bindings),
        "total_bytes": sum(int(item["size_bytes"]) for item in bindings.values()),
        "node_evidence_manifest_sha256": _sha(node_payload),
        "node_sensor_outcome_sha256": _sha(outcome_payload),
        "precondition_sha256s": dict(sorted(precondition_digests.items())),
    }
    if manifest.get("schema_version") == TRANSFER_SCHEMA:
        pattern = re.compile(rf"^subjects/{re.escape(node_name)}[.]([0-9]+)[.]json$")
        subject_candidates = tuple(
            name for name in payloads if name.startswith("subjects/")
        )
        fork_candidates = tuple(name for name in payloads if name.startswith("forks/"))
        if any(
            (match := pattern.fullmatch(name)) is None
            or match.group(1) != str(int(match.group(1)))
            for name in subject_candidates
        ):
            raise NativeStepImportError(
                "task identity evidence is incomplete"
            )
        subject_names = {
            int(match.group(1)): name
            for name in subject_candidates
            if (match := pattern.fullmatch(name)) is not None
        }
        fork_pattern = re.compile(
            rf"^forks/{re.escape(node_name)}[.]([0-9]+)[.]json$"
        )
        fork_names = {
            int(match.group(1)): name
            for name in fork_candidates
            if (match := fork_pattern.fullmatch(name)) is not None
        }
        if any(
            (match := fork_pattern.fullmatch(name)) is None
            or match.group(1) != str(int(match.group(1)))
            for name in fork_candidates
        ):
            raise NativeStepImportError(
                "task identity evidence is incomplete"
            )
        local_task_ids = tuple(sorted(subject_names))
        if (
            not local_task_ids
            or local_task_ids != tuple(range(len(local_task_ids)))
            or set(subject_names) != set(fork_names)
            or (
                not node["schema_version"].endswith("/v0.1")
                and tuple(observed_network_ranks) != local_task_ids
            )
        ):
            raise NativeStepImportError(
                "task identity evidence is incomplete"
            )
        expected_step_id = f"{job_id}.{step_number}"
        identities = []
        subject_pids: dict[int, int] = {}
        for local_task_id in local_task_ids:
            subject_payload = payloads[subject_names[local_task_id]]
            fork_payload = payloads[fork_names[local_task_id]]
            try:
                subject = decode_production_runtime_subject(subject_payload)
                fork = decode_production_distributed_slurm_launch_record(
                    fork_payload
                )
            except (
                ProductionRuntimeSubjectDecodeError,
                ProductionDistributedSlurmLaunchDecodeError,
            ) as exc:
                raise NativeStepImportError(
                    "task identity evidence is invalid"
                ) from exc
            lifetime_sha256 = _sha(
                subject.process_lifetime_identity.encode("ascii")
            )
            if (
                not isinstance(fork, ProductionSlurmTaskForkObservation)
                or subject.run_id != run_id
                or subject.job_id != job_id
                or subject.step_id != expected_step_id
                or subject.node_name != node_name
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
                raise NativeStepImportError(
                    "task identity evidence disagrees"
                )
            identities.append(
                {
                    "local_task_id": local_task_id,
                    "subject_sha256": _sha(subject_payload),
                    "fork_sha256": _sha(fork_payload),
                    "process_lifetime_identity": (
                        subject.process_lifetime_identity
                    ),
                    "executable_sha256": subject.executable_sha256,
                }
            )
            subject_pids[local_task_id] = subject.pid
        result.update(
            {
                "task_identity_count": len(identities),
                "local_task_ids": list(local_task_ids),
                "task_identities": identities,
            }
        )
    if node["schema_version"].endswith(("/v0.3", "/v0.4", "/v0.5")):
        observations = node.get("snapshot_observations")
        if (
            not isinstance(observations, list)
            or [
                item.get("channel")
                for item in observations
                if isinstance(item, dict)
            ]
            != ["credential-context", "device-accelerator"]
        ):
            raise NativeStepImportError(
                "snapshot observation coverage is incomplete"
            )
        snapshot_digests = {}
        for item in observations:
            assert isinstance(item, dict)
            channel = str(item["channel"])
            prefix = f"snapshots/{channel}/"
            manifest_payload = payloads.get(prefix + "SHA256SUMS")
            package_payloads = {
                name.removeprefix(prefix): payload
                for name, payload in payloads.items()
                if name.startswith(prefix) and name != prefix + "SHA256SUMS"
            }
            expected_manifest = "".join(
                f"{_sha(package_payloads[name])}  {name}\n"
                for name in sorted(package_payloads)
            ).encode("ascii")
            if (
                manifest_payload is None
                or not package_payloads
                or manifest_payload != expected_manifest
                or item.get("manifest_sha256") != _sha(manifest_payload)
            ):
                raise NativeStepImportError(
                    "snapshot observation package disagrees"
                )
            snapshot_digests[channel] = _sha(manifest_payload)
        result["snapshot_manifest_sha256s"] = snapshot_digests
    if node["schema_version"].endswith(("/v0.4", "/v0.5")):
        observations = node.get("invocation_observations")
        local_task_ids = tuple(result.get("local_task_ids", ()))
        if (
            not isinstance(observations, list)
            or not local_task_ids
            or len(observations) != len(local_task_ids)
        ):
            raise NativeStepImportError(
                "invocation observation coverage is incomplete"
            )
        invocation_results = []
        for local_task_id, item in zip(local_task_ids, observations):
            if not isinstance(item, dict):
                raise NativeStepImportError(
                    "invocation observation binding is invalid"
                )
            name = f"invocations/{node_name}.{local_task_id}.json"
            payload = payloads.get(name)
            if (
                payload is None
                or item.get("local_task_id") != local_task_id
                or item.get("task_pid") != subject_pids.get(local_task_id)
                or item.get("sha256") != _sha(payload)
            ):
                raise NativeStepImportError(
                    "invocation observation binding disagrees"
                )
            try:
                observation = decode_production_native_apptainer_invocation(
                    payload
                )
            except ProductionNativeApptainerObservationError as exc:
                raise NativeStepImportError(
                    "invocation observation is invalid"
                ) from exc
            if (
                observation.run_id != run_id
                or observation.job_id != job_id
                or observation.step_number != step_number
                or observation.node_name != node_name
                or observation.local_task_id != local_task_id
                or observation.task_pid != subject_pids[local_task_id]
                or observation.global_task_id != item.get("global_task_id")
                or observation.apptainer_sha256
                != item.get("apptainer_sha256")
                or observation.image_sha256 != item.get("image_sha256")
                or observation.workload_argv_sha256
                != item.get("workload_argv_sha256")
            ):
                raise NativeStepImportError(
                    "invocation observation identity disagrees"
                )
            invocation_results.append(
                {
                    "apptainer_sha256": observation.apptainer_sha256,
                    "global_task_id": observation.global_task_id,
                    "image_sha256": observation.image_sha256,
                    "local_task_id": observation.local_task_id,
                    "observation_sha256": _sha(payload),
                    "task_pid": observation.task_pid,
                    "workload_argv_sha256": (
                        observation.workload_argv_sha256
                    ),
                }
            )
        result["invocation_observations"] = invocation_results
    return result


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _copy_tree(source: Path, destination: Path, *, trusted_uid: int) -> None:
    metadata = source.lstat()
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != trusted_uid
    ):
        raise NativeStepImportError("source tree is unsafe")
    destination.mkdir(mode=0o700)
    for item in sorted(source.iterdir(), key=lambda value: value.name):
        item_metadata = item.lstat()
        target = destination / item.name
        if stat.S_ISLNK(item_metadata.st_mode):
            raise NativeStepImportError("source tree contains a symlink")
        if stat.S_ISDIR(item_metadata.st_mode):
            _copy_tree(item, target, trusted_uid=trusted_uid)
        elif stat.S_ISREG(item_metadata.st_mode):
            _write(
                target,
                _read(item, item.as_posix(), trusted_uid=trusted_uid, allow_empty=True),
            )
        else:
            raise NativeStepImportError("source tree contains a special file")


def _manifest(root: Path) -> bytes:
    lines = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise NativeStepImportError("import contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            relative = path.relative_to(root).as_posix()
            if relative == "SHA256SUMS":
                continue
            lines.append(
                f"{_sha(_read(path, relative, allow_empty=True))}  {relative}\n"
            )
        elif not stat.S_ISDIR(metadata.st_mode):
            raise NativeStepImportError("import contains a special file")
    return "".join(lines).encode("ascii")


def _parse_manifest(payload: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in payload.decode("ascii").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2 or _SHA.fullmatch(parts[0]) is None or parts[1] in result:
            raise NativeStepImportError("outer manifest is invalid")
        _relative(parts[1])
        result[parts[1]] = parts[0]
    if not result:
        raise NativeStepImportError("outer manifest is empty")
    return result


def _validate_request(
    *,
    destination: Path,
    source_root: Path,
    run_id: str,
    job_id: int,
    step_number: int,
    expected_node_manifests: tuple[tuple[str, str], ...],
    compatibility_manifest: Path,
    expected_compatibility_sha256: str,
) -> None:
    if (
        not destination.is_absolute()
        or not source_root.is_absolute()
        or not compatibility_manifest.is_absolute()
        or ".." in destination.parts
        or ".." in source_root.parts
        or ".." in compatibility_manifest.parts
        or _ID.fullmatch(run_id) is None
        or isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id < 1
        or isinstance(step_number, bool)
        or not isinstance(step_number, int)
        or step_number < 0
        or not isinstance(expected_node_manifests, tuple)
        or len(expected_node_manifests) < 2
        or tuple(item[0] for item in expected_node_manifests)
        != tuple(sorted({item[0] for item in expected_node_manifests}))
        or any(
            not isinstance(item, tuple)
            or len(item) != 2
            or _NAME.fullmatch(item[0]) is None
            or _SHA.fullmatch(item[1]) is None
            for item in expected_node_manifests
        )
        or _SHA.fullmatch(expected_compatibility_sha256) is None
    ):
        raise NativeStepImportError("native import request is invalid")


def create_native_step_import(
    *,
    destination: Path,
    source_root: Path,
    run_id: str,
    job_id: int,
    step_number: int,
    expected_node_manifests: tuple[tuple[str, str], ...],
    compatibility_manifest: Path,
    expected_compatibility_sha256: str,
    run_plan: Path | None = None,
    run_binding: Path | None = None,
    task_authority_contract: Path | None = None,
    expected_task_authority_contract_sha256: str | None = None,
    trusted_uid: int = 0,
    _generic_import: bool = True,
    _required_task_id: str | None = None,
) -> dict[str, object]:
    """Replay, copy, and seal one exact native allocation without interpretation."""

    if not isinstance(_generic_import, bool):
        raise NativeStepImportError("native import schema selector is invalid")
    _validate_request(
        destination=destination,
        source_root=source_root,
        run_id=run_id,
        job_id=job_id,
        step_number=step_number,
        expected_node_manifests=expected_node_manifests,
        compatibility_manifest=compatibility_manifest,
        expected_compatibility_sha256=expected_compatibility_sha256,
    )
    if destination.exists() or destination.is_symlink():
        raise NativeStepImportError("native import destination already exists")
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise NativeStepImportError("native import partial already exists")
    compatibility_payload = _read(compatibility_manifest, "compatibility manifest")
    compatibility = _document(compatibility_payload, "compatibility manifest")
    if (
        _sha(compatibility_payload) != expected_compatibility_sha256
        or _EPOCH.fullmatch(str(compatibility.get("compatibility_epoch_id"))) is None
    ):
        raise NativeStepImportError("compatibility manifest disagrees")
    if (
        run_plan is None
        or run_binding is None
        or task_authority_contract is None
        or not isinstance(expected_task_authority_contract_sha256, str)
        or _SHA.fullmatch(expected_task_authority_contract_sha256) is None
    ):
        raise NativeStepImportError(
            "preregistered authority contract binding is required"
        )
    plan_payload = _read(run_plan, "native run plan", trusted_uid=trusted_uid)
    binding_payload = _read(
        run_binding, "native run binding", trusted_uid=trusted_uid
    )
    authority_contract_payload = _read(
        task_authority_contract,
        "task authority contract",
        allow_group_writable=True,
    )
    try:
        native_plan = decode_production_native_run_plan(plan_payload)
        native_binding = decode_production_native_run_binding(binding_payload)
        authority_contract = decode_task_authority_contract(
            authority_contract_payload
        )
    except (ProductionNativeRunRegistryError, TaskAuthorityValidationError) as exc:
        raise NativeStepImportError(
            "native run preregistration is invalid"
        ) from exc
    expected_nodes = tuple(item[0] for item in expected_node_manifests)
    if (
        native_plan.schema_version not in {
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
            PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
        }
        or native_plan.run_id != run_id
        or (_required_task_id is not None and native_plan.task_id != _required_task_id)
        or authority_contract.task_id != native_plan.task_id
        or _sha(authority_contract_payload)
        != expected_task_authority_contract_sha256
        or native_plan.task_authority_contract_sha256
        != expected_task_authority_contract_sha256
        or not run_binding_matches_plan(native_plan, native_binding)
        or native_binding.run_id != run_id
        or native_binding.job_id != job_id
        or native_binding.step_number != step_number
        or set(native_binding.allocated_nodes) != set(expected_nodes)
    ):
        raise NativeStepImportError(
            "native run preregistration disagrees"
        )
    try:
        store = ProductionNativeEvidenceTransferStore(
            root=source_root, trusted_uid=trusted_uid
        )
        inspections = []
        for node_name, manifest_sha256 in expected_node_manifests:
            source = (
                source_root
                / f"job_{job_id}"
                / f"step_{step_number}"
                / "node-packages"
                / node_name
            )
            manifest_payload = _read(
                source / "transfer-manifest.json",
                "transfer manifest",
                trusted_uid=trusted_uid,
            )
            store.verify(manifest_payload)
            inspections.append(
                _inspect_node(
                    root=source,
                    run_id=run_id,
                    job_id=job_id,
                    step_number=step_number,
                    node_name=node_name,
                    expected_manifest_sha256=manifest_sha256,
                    trusted_uid=trusted_uid,
                    required_transfer_schema=TRANSFER_SCHEMA,
                )
            )
    except (ProductionNativeEvidenceTransferError, OSError) as exc:
        raise NativeStepImportError("native source replay failed") from exc
    preconditions = [item["precondition_sha256s"] for item in inspections]
    if any(item != preconditions[0] for item in preconditions[1:]):
        raise NativeStepImportError("node precondition identities disagree")
    snapshot_coverage = tuple(
        "snapshot_manifest_sha256s" in item for item in inspections
    )
    if any(snapshot_coverage) and not all(snapshot_coverage):
        raise NativeStepImportError(
            "node snapshot observation coverage disagrees"
        )
    invocation_coverage = tuple(
        "invocation_observations" in item for item in inspections
    )
    if any(invocation_coverage) and not all(invocation_coverage):
        raise NativeStepImportError(
            "node invocation observation coverage disagrees"
        )
    ranks_per_node = native_binding.expected_task_count // len(expected_nodes)
    if (
        native_binding.expected_task_count % len(expected_nodes) != 0
        or any(
            item.get("local_task_ids") != list(range(ranks_per_node))
            for item in inspections
        )
        or sum(int(item.get("task_identity_count", 0)) for item in inspections)
        != native_binding.expected_task_count
    ):
        raise NativeStepImportError(
            "task identity evidence disagrees with preregistration"
        )
    partial.mkdir(mode=0o700, parents=False)
    _write(partial / "compatibility-manifest.json", compatibility_payload)
    _write(partial / "native-run-plan.json", plan_payload)
    _write(partial / "native-run-binding.json", binding_payload)
    _write(partial / "task-authority-contract.json", authority_contract_payload)
    nodes_root = partial / "nodes"
    nodes_root.mkdir(mode=0o700)
    for node_name, _manifest_sha256 in expected_node_manifests:
        source = (
            source_root
            / f"job_{job_id}"
            / f"step_{step_number}"
            / "node-packages"
            / node_name
        )
        _copy_tree(source, nodes_root / node_name, trusted_uid=trusted_uid)
    plan_v04 = native_plan.schema_version in {
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
        PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    }
    live_invocation = all(invocation_coverage)
    if _generic_import and (not plan_v04 or not live_invocation):
        raise NativeStepImportError(
            "generic native step import requires preregistered invocation evidence for every rank"
        )
    if live_invocation:
        observations = [
            observation
            for inspection in inspections
            for observation in inspection["invocation_observations"]
        ]
        approved_apptainer_sha256s = (
            native_plan.apptainer_executable_sha256s
            if native_plan.apptainer_executable_sha256s is not None
            else (native_plan.apptainer_executable_sha256,)
        )
        approved_workload_sha256s = (
            native_plan.workload_command_argv_sha256s
            if native_plan.workload_command_argv_sha256s is not None
            else (native_plan.workload_command_argv_sha256,)
        )
        if (
            not plan_v04
            or len(observations) != native_binding.expected_task_count
            or sorted(item["global_task_id"] for item in observations)
            != list(range(native_binding.expected_task_count))
            or any(
                item["apptainer_sha256"] not in approved_apptainer_sha256s
                or item["image_sha256"] != native_plan.workload_image_sha256
                or item["workload_argv_sha256"] not in approved_workload_sha256s
                for item in observations
            )
        ):
            raise NativeStepImportError(
                "live invocation observations disagree with preregistration"
            )
    result: dict[str, object] = {
        "schema_version": (
            GENERIC_SCHEMA if _generic_import else SCHEMA_V06
            if live_invocation
            and native_plan.schema_version in {PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06, PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07}
            else SCHEMA_V05 if live_invocation else SCHEMA_V04 if plan_v04 else SCHEMA
        ),
        "status": (
            GENERIC_STATUS if _generic_import else STATUS_V06
            if live_invocation
            and native_plan.schema_version in {PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06, PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07}
            else STATUS_V05 if live_invocation else STATUS_V04 if plan_v04 else STATUS
        ),
        "run_id": run_id,
        "job_id": job_id,
        "step_number": step_number,
        "compatibility_manifest_sha256": expected_compatibility_sha256,
        "task_id": native_plan.task_id,
        "task_authority_contract_sha256": (
            expected_task_authority_contract_sha256
        ),
        "native_run_plan_sha256": _sha(plan_payload),
        "native_run_binding_sha256": _sha(binding_payload),
        "task_authority_contract_file_sha256": _sha(
            authority_contract_payload
        ),
        "compatibility_epoch": compatibility["compatibility_epoch_id"],
        "node_count": len(inspections),
        "file_count": sum(int(item["file_count"]) for item in inspections),
        "total_bytes": sum(int(item["total_bytes"]) for item in inspections),
        "event_stream_channels": list(EVENT_STREAM_CHANNELS),
        "precondition_channels": list(PRECONDITION_CHANNELS),
        "snapshot_channels": (
            ["credential-context", "device-accelerator"]
            if all("snapshot_manifest_sha256s" in item for item in inspections)
            else []
        ),
        "task_identity_count": native_binding.expected_task_count,
        "invocation_observation_count": (
            native_binding.expected_task_count if live_invocation else 0
        ),
        "ranks_per_node": ranks_per_node,
        "authority_coverage": "not-derived",
        "nodes": inspections,
        "verification": "pass",
    }
    if plan_v04:
        result["workload_invocation"] = {
            "workload_image_sha256": native_plan.workload_image_sha256,
            **(
                {"workload_command_argv_sha256s": list(native_plan.workload_command_argv_sha256s)}
                if native_plan.workload_command_argv_sha256s is not None
                else {"workload_command_argv_sha256": native_plan.workload_command_argv_sha256}
            ),
            **(
                {"apptainer_executable_sha256s": list(native_plan.apptainer_executable_sha256s)}
                if native_plan.apptainer_executable_sha256s is not None
                else {"apptainer_executable_sha256": native_plan.apptainer_executable_sha256}
            ),
        }
    _write(partial / "native-evidence-index.json", _canonical(result))
    _write(partial / "SHA256SUMS", _manifest(partial))
    replayed = _verify_root(partial)
    if replayed != result:
        raise NativeStepImportError("created import replay disagrees")
    partial.rename(destination)
    return result


def _verify_root(root: Path) -> dict[str, object]:
    payload = _read(root / "SHA256SUMS", "outer manifest")
    bindings = _parse_manifest(payload)
    observed = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.relative_to(root).as_posix() != "SHA256SUMS"
    }
    if set(bindings) != observed:
        raise NativeStepImportError("outer manifest membership disagrees")
    for name, digest in bindings.items():
        if _sha(_read(root / name, name, allow_empty=True)) != digest:
            raise NativeStepImportError("outer manifest digest disagrees")
    result = _document(
        _read(root / "native-evidence-index.json", "native evidence index"),
        "native evidence index",
    )
    nodes = result.get("nodes")
    schema_and_status = (
        result.get("schema_version"),
        result.get("status"),
    )
    if (
        schema_and_status
        not in {
            (SCHEMA_V01, STATUS_V01),
            (SCHEMA_V02, STATUS_V02),
            (SCHEMA, STATUS),
            (SCHEMA_V04, STATUS_V04),
            (SCHEMA_V05, STATUS_V05),
            (SCHEMA_V06, STATUS_V06),
            (GENERIC_SCHEMA, GENERIC_STATUS),
        }
        or result.get("verification") != "pass"
        or result.get("authority_coverage") != "not-derived"
        or result.get("event_stream_channels") != list(EVENT_STREAM_CHANNELS)
        or result.get("precondition_channels") != list(PRECONDITION_CHANNELS)
        or not isinstance(nodes, list)
        or result.get("node_count") != len(nodes)
        or len(nodes) < 2
    ):
        raise NativeStepImportError("native evidence index is invalid")
    native_binding = None
    if schema_and_status in {
        (SCHEMA_V02, STATUS_V02),
        (SCHEMA, STATUS),
        (SCHEMA_V04, STATUS_V04),
        (SCHEMA_V05, STATUS_V05),
        (SCHEMA_V06, STATUS_V06),
        (GENERIC_SCHEMA, GENERIC_STATUS),
    }:
        expected_plan_schemas = (
            {
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V05,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
            }
            if schema_and_status
            in {(SCHEMA_V04, STATUS_V04), (SCHEMA_V05, STATUS_V05), (SCHEMA_V06, STATUS_V06),
                (GENERIC_SCHEMA, GENERIC_STATUS)}
            else {PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03}
        )
        try:
            native_plan = decode_production_native_run_plan(
                _read(root / "native-run-plan.json", "native run plan")
            )
            native_binding = decode_production_native_run_binding(
                _read(root / "native-run-binding.json", "native run binding")
            )
            authority_contract_payload = _read(
                root / "task-authority-contract.json", "task authority contract"
            )
            authority_contract = decode_task_authority_contract(
                authority_contract_payload
            )
        except (
            ProductionNativeRunRegistryError,
            TaskAuthorityValidationError,
        ) as exc:
            raise NativeStepImportError(
                "native run preregistration is invalid"
            ) from exc
        if (
            native_plan.schema_version not in expected_plan_schemas
            or native_plan.run_id != result.get("run_id")
            or native_plan.task_id != result.get("task_id")
            or authority_contract.task_id != native_plan.task_id
            or _sha(authority_contract_payload)
            != result.get("task_authority_contract_sha256")
            or _sha(authority_contract_payload)
            != result.get("task_authority_contract_file_sha256")
            or native_plan.task_authority_contract_sha256
            != result.get("task_authority_contract_sha256")
            or not run_binding_matches_plan(native_plan, native_binding)
            or native_binding.run_id != result.get("run_id")
            or native_binding.job_id != result.get("job_id")
            or native_binding.step_number != result.get("step_number")
            or _sha(_read(root / "native-run-plan.json", "native run plan"))
            != result.get("native_run_plan_sha256")
            or _sha(_read(root / "native-run-binding.json", "native run binding"))
            != result.get("native_run_binding_sha256")
        ):
            raise NativeStepImportError(
                "native run preregistration disagrees"
            )
        expected_invocation = (
            {
                "workload_image_sha256": native_plan.workload_image_sha256,
                **(
                    {"workload_command_argv_sha256s": list(native_plan.workload_command_argv_sha256s)}
                    if native_plan.workload_command_argv_sha256s is not None
                    else {"workload_command_argv_sha256": native_plan.workload_command_argv_sha256}
                ),
                **(
                    {"apptainer_executable_sha256s": list(native_plan.apptainer_executable_sha256s)}
                    if native_plan.apptainer_executable_sha256s is not None
                    else {"apptainer_executable_sha256": native_plan.apptainer_executable_sha256}
                ),
            }
            if schema_and_status
            in {(SCHEMA_V04, STATUS_V04), (SCHEMA_V05, STATUS_V05), (SCHEMA_V06, STATUS_V06),
                (GENERIC_SCHEMA, GENERIC_STATUS)}
            else None
        )
        if result.get("workload_invocation") != expected_invocation:
            raise NativeStepImportError(
                "native workload invocation preregistration disagrees"
            )
    compatibility_payload = _read(
        root / "compatibility-manifest.json", "compatibility manifest"
    )
    if _sha(compatibility_payload) != result.get("compatibility_manifest_sha256"):
        raise NativeStepImportError("compatibility binding disagrees")
    replayed = []
    for item in nodes:
        if not isinstance(item, dict):
            raise NativeStepImportError("node index is invalid")
        node_name = item.get("node_name")
        manifest_sha256 = item.get("transfer_manifest_sha256")
        if (
            not isinstance(node_name, str)
            or _NAME.fullmatch(node_name) is None
            or not isinstance(manifest_sha256, str)
            or _SHA.fullmatch(manifest_sha256) is None
        ):
            raise NativeStepImportError("node index is invalid")
        replayed.append(
            _inspect_node(
                root=root / "nodes" / node_name,
                run_id=str(result["run_id"]),
                job_id=int(result["job_id"]),
                step_number=int(result["step_number"]),
                node_name=node_name,
                expected_manifest_sha256=manifest_sha256,
                trusted_uid=None,
                required_transfer_schema=(
                    TRANSFER_SCHEMA
                    if schema_and_status
                    in {
                        (SCHEMA, STATUS),
                        (SCHEMA_V04, STATUS_V04),
                        (SCHEMA_V05, STATUS_V05),
                        (SCHEMA_V06, STATUS_V06),
                        (GENERIC_SCHEMA, GENERIC_STATUS),
                    }
                    else None
                ),
            )
        )
    if replayed != nodes:
        raise NativeStepImportError("node index replay disagrees")
    if native_binding is not None and set(native_binding.allocated_nodes) != {
        str(item["node_name"]) for item in replayed
    }:
        raise NativeStepImportError(
            "native run allocation binding disagrees"
        )
    if schema_and_status in {
        (SCHEMA, STATUS),
        (SCHEMA_V04, STATUS_V04),
        (SCHEMA_V05, STATUS_V05),
        (SCHEMA_V06, STATUS_V06),
        (GENERIC_SCHEMA, GENERIC_STATUS),
    }:
        ranks_per_node = result.get("ranks_per_node")
        if (
            native_binding is None
            or isinstance(ranks_per_node, bool)
            or not isinstance(ranks_per_node, int)
            or ranks_per_node < 1
            or native_binding.expected_task_count
            != len(replayed) * ranks_per_node
            or result.get("task_identity_count")
            != native_binding.expected_task_count
            or any(
                item.get("local_task_ids") != list(range(ranks_per_node))
                for item in replayed
            )
        ):
            raise NativeStepImportError(
                "task identity accounting disagrees"
            )
    if schema_and_status in {
        (SCHEMA_V05, STATUS_V05),
        (SCHEMA_V06, STATUS_V06),
        (GENERIC_SCHEMA, GENERIC_STATUS),
    }:
        if (
            native_binding is None
            or result.get("invocation_observation_count")
            != native_binding.expected_task_count
            or any(
                len(item.get("invocation_observations", []))
                != result.get("ranks_per_node")
                for item in replayed
            )
        ):
            raise NativeStepImportError(
                "live invocation observation accounting disagrees"
            )
    if result.get("file_count") != sum(int(item["file_count"]) for item in replayed):
        raise NativeStepImportError("file accounting disagrees")
    if result.get("total_bytes") != sum(int(item["total_bytes"]) for item in replayed):
        raise NativeStepImportError("byte accounting disagrees")
    return result


def _verify_native_evidence_import(directory: Path) -> dict[str, object]:
    """Independently replay a preserved native allocation import."""

    root = Path(directory)
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise NativeStepImportError("native import is unavailable") from exc
    if not root.is_absolute() or stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise NativeStepImportError("native import is unsafe")
    return _verify_root(root)


def verify_native_step_import(directory: Path) -> dict[str, object]:
    """Replay only the workload-neutral registered-step schema."""
    result = _verify_native_evidence_import(directory)
    if result.get("schema_version") != GENERIC_SCHEMA:
        raise NativeStepImportError("generic native step import schema is required")
    return result
