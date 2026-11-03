"""Preserve and replay one scheduler-native LAMMPS evidence allocation."""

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
from .production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    ProductionNativeRunRegistryError,
    decode_production_native_run_binding,
    decode_production_native_run_plan,
)
from .schemas.sensor_bundle import SensorChannel
from .schemas.task_authority import TaskAuthorityValidationError
from .storage.json_task_authority import decode_task_authority_contract


SCHEMA_V01 = "ambit.lammps-native-evidence-import/v0.1"
STATUS_V01 = "native-evidence-imported-not-authority-measured"
SCHEMA = "ambit.lammps-native-evidence-import/v0.2"
STATUS = "native-evidence-imported-authority-preregistered-not-measured"
TRANSFER_SCHEMA = "ambit.production-native-node-evidence-transfer/v0.1"
RECEIPT_SCHEMA = "ambit.production-native-node-evidence-transfer-receipt/v0.1"
NODE_SCHEMA = "ambit.production-distributed-node-evidence/v0.1"
EVENT_STREAM_CHANNELS = tuple(item.value for item in tuple(SensorChannel)[:3])
PRECONDITION_CHANNELS = tuple(item.value for item in SensorChannel)
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,255}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")
_MAX_FILE_BYTES = 512 * 1024 * 1024


class LammpsNativeEvidenceImportError(ValueError):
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
        raise LammpsNativeEvidenceImportError(f"{field} is unavailable or unsafe") from exc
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
        raise LammpsNativeEvidenceImportError(f"{field} changed while read")
    return payload


def _document(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise LammpsNativeEvidenceImportError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise LammpsNativeEvidenceImportError(f"{field} is noncanonical")
    return value


def _relative(value: object) -> str:
    if not isinstance(value, str):
        raise LammpsNativeEvidenceImportError("transfer path is invalid")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or ".." in path.parts
        or not path.parts
        or path.as_posix() != value
        or any(_NAME.fullmatch(part) is None for part in path.parts)
    ):
        raise LammpsNativeEvidenceImportError("transfer path is invalid")
    return value


def _bindings(value: object) -> dict[str, dict[str, object]]:
    if not isinstance(value, list) or not value:
        raise LammpsNativeEvidenceImportError("transfer files are invalid")
    result: dict[str, dict[str, object]] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {"path", "sha256", "size_bytes"}:
            raise LammpsNativeEvidenceImportError("transfer file is invalid")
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
            raise LammpsNativeEvidenceImportError("transfer file is invalid")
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
        raise LammpsNativeEvidenceImportError("transferred evidence digest disagrees")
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
) -> dict[str, object]:
    manifest_payload = _read(
        root / "transfer-manifest.json",
        "transfer manifest",
        trusted_uid=trusted_uid,
    )
    if _sha(manifest_payload) != expected_manifest_sha256:
        raise LammpsNativeEvidenceImportError("node manifest selector disagrees")
    manifest = _document(manifest_payload, "transfer manifest")
    if (
        manifest.get("schema_version") != TRANSFER_SCHEMA
        or manifest.get("run_id") != run_id
        or manifest.get("job_id") != job_id
        or manifest.get("step_number") != step_number
        or manifest.get("node_name") != node_name
    ):
        raise LammpsNativeEvidenceImportError("transfer identity disagrees")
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
        raise LammpsNativeEvidenceImportError("transfer receipt disagrees")
    node_payload = payloads.get("seal/node-evidence-manifest.json")
    outcome_payload = payloads.get("seal/node-sensor-outcome.json")
    if node_payload is None or outcome_payload is None:
        raise LammpsNativeEvidenceImportError("sealed node evidence is absent")
    node = _document(node_payload, "node evidence manifest")
    outcome = _document(outcome_payload, "node sensor outcome")
    preconditions = node.get("channel_preconditions")
    streams = node.get("event_streams")
    if (
        node.get("schema_version") != NODE_SCHEMA
        or node.get("run_id") != run_id
        or node.get("job_id") != job_id
        or node.get("node_name") != node_name
        or node.get("failure_codes") != []
        or not isinstance(preconditions, list)
        or not isinstance(streams, list)
        or [item.get("channel") for item in preconditions if isinstance(item, dict)]
        != list(PRECONDITION_CHANNELS)
        or [item.get("channel") for item in streams if isinstance(item, dict)]
        != list(EVENT_STREAM_CHANNELS)
        or outcome.get("qualified") is not True
        or outcome.get("failure_codes") != []
        or outcome.get("evidence_manifest_sha256") != _sha(node_payload)
    ):
        raise LammpsNativeEvidenceImportError("sealed node evidence is unqualified")
    precondition_digests: dict[str, str] = {}
    for item in preconditions:
        assert isinstance(item, dict)
        channel = str(item["channel"])
        name = f"preconditions/{channel}.json"
        payload = payloads.get(name)
        if payload is None or item.get("sha256") != _sha(payload):
            raise LammpsNativeEvidenceImportError("channel precondition disagrees")
        precondition_digests[channel] = _sha(payload)
    for item in streams:
        assert isinstance(item, dict)
        channel = str(item["channel"])
        stream_manifest = payloads.get(f"streams/{channel}/manifest.json")
        exit_codes = item.get("collector_exit_codes")
        if (
            stream_manifest is None
            or item.get("manifest_sha256") != _sha(stream_manifest)
            or not isinstance(exit_codes, list)
            or not exit_codes
            or any(value != 0 for value in exit_codes)
        ):
            raise LammpsNativeEvidenceImportError("event stream is unqualified")
    return {
        "node_name": node_name,
        "transfer_manifest_sha256": expected_manifest_sha256,
        "file_count": len(bindings),
        "total_bytes": sum(int(item["size_bytes"]) for item in bindings.values()),
        "node_evidence_manifest_sha256": _sha(node_payload),
        "node_sensor_outcome_sha256": _sha(outcome_payload),
        "precondition_sha256s": dict(sorted(precondition_digests.items())),
    }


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
        raise LammpsNativeEvidenceImportError("source tree is unsafe")
    destination.mkdir(mode=0o700)
    for item in sorted(source.iterdir(), key=lambda value: value.name):
        item_metadata = item.lstat()
        target = destination / item.name
        if stat.S_ISLNK(item_metadata.st_mode):
            raise LammpsNativeEvidenceImportError("source tree contains a symlink")
        if stat.S_ISDIR(item_metadata.st_mode):
            _copy_tree(item, target, trusted_uid=trusted_uid)
        elif stat.S_ISREG(item_metadata.st_mode):
            _write(
                target,
                _read(item, item.as_posix(), trusted_uid=trusted_uid, allow_empty=True),
            )
        else:
            raise LammpsNativeEvidenceImportError("source tree contains a special file")


def _manifest(root: Path) -> bytes:
    lines = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise LammpsNativeEvidenceImportError("import contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            relative = path.relative_to(root).as_posix()
            if relative == "SHA256SUMS":
                continue
            lines.append(
                f"{_sha(_read(path, relative, allow_empty=True))}  {relative}\n"
            )
        elif not stat.S_ISDIR(metadata.st_mode):
            raise LammpsNativeEvidenceImportError("import contains a special file")
    return "".join(lines).encode("ascii")


def _parse_manifest(payload: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in payload.decode("ascii").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2 or _SHA.fullmatch(parts[0]) is None or parts[1] in result:
            raise LammpsNativeEvidenceImportError("outer manifest is invalid")
        _relative(parts[1])
        result[parts[1]] = parts[0]
    if not result:
        raise LammpsNativeEvidenceImportError("outer manifest is empty")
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
        raise LammpsNativeEvidenceImportError("native import request is invalid")


def create_lammps_native_evidence_import(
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
) -> dict[str, object]:
    """Replay, copy, and seal one exact native allocation without interpretation."""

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
        raise LammpsNativeEvidenceImportError("native import destination already exists")
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise LammpsNativeEvidenceImportError("native import partial already exists")
    compatibility_payload = _read(compatibility_manifest, "compatibility manifest")
    compatibility = _document(compatibility_payload, "compatibility manifest")
    if (
        _sha(compatibility_payload) != expected_compatibility_sha256
        or _EPOCH.fullmatch(str(compatibility.get("compatibility_epoch_id"))) is None
    ):
        raise LammpsNativeEvidenceImportError("compatibility manifest disagrees")
    if (
        run_plan is None
        or run_binding is None
        or task_authority_contract is None
        or not isinstance(expected_task_authority_contract_sha256, str)
        or _SHA.fullmatch(expected_task_authority_contract_sha256) is None
    ):
        raise LammpsNativeEvidenceImportError(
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
        raise LammpsNativeEvidenceImportError(
            "native run preregistration is invalid"
        ) from exc
    expected_nodes = tuple(item[0] for item in expected_node_manifests)
    if (
        native_plan.schema_version != PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03
        or native_plan.run_id != run_id
        or native_plan.task_id != "task:lammps-lj-recovery:v2"
        or authority_contract.task_id != native_plan.task_id
        or _sha(authority_contract_payload)
        != expected_task_authority_contract_sha256
        or native_plan.task_authority_contract_sha256
        != expected_task_authority_contract_sha256
        or native_binding.run_id != run_id
        or native_binding.job_id != job_id
        or native_binding.step_number != step_number
        or set(native_binding.allocated_nodes) != set(expected_nodes)
    ):
        raise LammpsNativeEvidenceImportError(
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
                )
            )
    except (ProductionNativeEvidenceTransferError, OSError) as exc:
        raise LammpsNativeEvidenceImportError("native source replay failed") from exc
    preconditions = [item["precondition_sha256s"] for item in inspections]
    if any(item != preconditions[0] for item in preconditions[1:]):
        raise LammpsNativeEvidenceImportError("node precondition identities disagree")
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
    result: dict[str, object] = {
        "schema_version": SCHEMA,
        "status": STATUS,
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
        "authority_coverage": "not-derived",
        "nodes": inspections,
        "verification": "pass",
    }
    _write(partial / "native-evidence-index.json", _canonical(result))
    _write(partial / "SHA256SUMS", _manifest(partial))
    replayed = _verify_root(partial)
    if replayed != result:
        raise LammpsNativeEvidenceImportError("created import replay disagrees")
    partial.rename(destination)
    return result


def _verify_root(root: Path) -> dict[str, object]:
    payload = _read(root / "SHA256SUMS", "outer manifest")
    bindings = _parse_manifest(payload)
    observed = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    if set(bindings) != observed:
        raise LammpsNativeEvidenceImportError("outer manifest membership disagrees")
    for name, digest in bindings.items():
        if _sha(_read(root / name, name, allow_empty=True)) != digest:
            raise LammpsNativeEvidenceImportError("outer manifest digest disagrees")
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
        schema_and_status not in {(SCHEMA_V01, STATUS_V01), (SCHEMA, STATUS)}
        or result.get("verification") != "pass"
        or result.get("authority_coverage") != "not-derived"
        or result.get("event_stream_channels") != list(EVENT_STREAM_CHANNELS)
        or result.get("precondition_channels") != list(PRECONDITION_CHANNELS)
        or not isinstance(nodes, list)
        or result.get("node_count") != len(nodes)
        or len(nodes) < 2
    ):
        raise LammpsNativeEvidenceImportError("native evidence index is invalid")
    native_binding = None
    if schema_and_status == (SCHEMA, STATUS):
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
            raise LammpsNativeEvidenceImportError(
                "native run preregistration is invalid"
            ) from exc
        if (
            native_plan.schema_version != PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03
            or native_plan.run_id != result.get("run_id")
            or native_plan.task_id != result.get("task_id")
            or authority_contract.task_id != native_plan.task_id
            or _sha(authority_contract_payload)
            != result.get("task_authority_contract_sha256")
            or _sha(authority_contract_payload)
            != result.get("task_authority_contract_file_sha256")
            or native_plan.task_authority_contract_sha256
            != result.get("task_authority_contract_sha256")
            or native_binding.run_id != result.get("run_id")
            or native_binding.job_id != result.get("job_id")
            or native_binding.step_number != result.get("step_number")
            or _sha(_read(root / "native-run-plan.json", "native run plan"))
            != result.get("native_run_plan_sha256")
            or _sha(_read(root / "native-run-binding.json", "native run binding"))
            != result.get("native_run_binding_sha256")
        ):
            raise LammpsNativeEvidenceImportError(
                "native run preregistration disagrees"
            )
    compatibility_payload = _read(
        root / "compatibility-manifest.json", "compatibility manifest"
    )
    if _sha(compatibility_payload) != result.get("compatibility_manifest_sha256"):
        raise LammpsNativeEvidenceImportError("compatibility binding disagrees")
    replayed = []
    for item in nodes:
        if not isinstance(item, dict):
            raise LammpsNativeEvidenceImportError("node index is invalid")
        node_name = item.get("node_name")
        manifest_sha256 = item.get("transfer_manifest_sha256")
        if (
            not isinstance(node_name, str)
            or _NAME.fullmatch(node_name) is None
            or not isinstance(manifest_sha256, str)
            or _SHA.fullmatch(manifest_sha256) is None
        ):
            raise LammpsNativeEvidenceImportError("node index is invalid")
        replayed.append(
            _inspect_node(
                root=root / "nodes" / node_name,
                run_id=str(result["run_id"]),
                job_id=int(result["job_id"]),
                step_number=int(result["step_number"]),
                node_name=node_name,
                expected_manifest_sha256=manifest_sha256,
                trusted_uid=None,
            )
        )
    if replayed != nodes:
        raise LammpsNativeEvidenceImportError("node index replay disagrees")
    if native_binding is not None and set(native_binding.allocated_nodes) != {
        str(item["node_name"]) for item in replayed
    }:
        raise LammpsNativeEvidenceImportError(
            "native run allocation binding disagrees"
        )
    if result.get("file_count") != sum(int(item["file_count"]) for item in replayed):
        raise LammpsNativeEvidenceImportError("file accounting disagrees")
    if result.get("total_bytes") != sum(int(item["total_bytes"]) for item in replayed):
        raise LammpsNativeEvidenceImportError("byte accounting disagrees")
    return result


def verify_lammps_native_evidence_import(directory: Path) -> dict[str, object]:
    """Independently replay a preserved native allocation import."""

    root = Path(directory)
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise LammpsNativeEvidenceImportError("native import is unavailable") from exc
    if not root.is_absolute() or stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise LammpsNativeEvidenceImportError("native import is unsafe")
    return _verify_root(root)
