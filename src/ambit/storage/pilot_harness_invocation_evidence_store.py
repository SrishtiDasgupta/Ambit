"""Manifest-last evidence for one root-qualified Apptainer invocation."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..pilot_apptainer_invocation import (
    PilotApptainerInvocationCandidate,
    PilotApptainerInvocationQualification,
    StableLinuxProcessSnapshot,
)
from ..pilot_apptainer_invocation_linux import (
    ExactWitnessProcessDiscovery,
    StableLinuxProcessCapture,
)
from ..pilot_apptainer_invocation_plan import (
    PilotApptainerInvocationPlan,
    encode_pilot_apptainer_invocation_plan,
    pilot_apptainer_invocation_plan_sha256,
)
from ..pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from ..schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
)
from .pilot_apptainer_invocation_barrier_store import (
    encode_apptainer_invocation_barrier,
)


SCHEMA_V01 = "ambit.pilot-harness-invocation-evidence/v0.1"
MANIFEST_SCHEMA_V01 = "ambit.pilot-harness-invocation-manifest/v0.1"
_MAX_FILE = 32 * 1024 * 1024


class PilotHarnessInvocationEvidenceStoreError(RuntimeError):
    """Raised when invocation evidence cannot be sealed or verified exactly."""


@dataclass(frozen=True)
class VerifiedPilotHarnessInvocationEvidence:
    directory: Path
    manifest_sha256: str
    qualification_disposition: str
    invocation_identity: str | None
    file_count: int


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


def _snapshot(value: StableLinuxProcessSnapshot) -> dict[str, object]:
    return {
        "boot_id": value.boot_id,
        "cgroup_id": value.cgroup_id,
        "cgroup_path": value.cgroup_path,
        "executable_sha256": value.executable_sha256,
        "mountinfo_sha256": value.mountinfo_sha256,
        "namespace_identities": [
            {"inode": item.inode, "kind": item.kind.value}
            for item in value.namespace_identities
        ],
        "pid": value.pid,
        "process_identity": value.process_identity,
        "start_ticks": value.start_ticks,
        "user_ids": list(value.user_ids),
    }


def _capture_payloads(
    prefix: str,
    value: StableLinuxProcessCapture,
) -> dict[str, bytes]:
    result = {
        f"{prefix}/snapshot.json": _canonical(_snapshot(value.snapshot)),
        f"{prefix}/stat-before.bin": value.stat_before,
        f"{prefix}/status.bin": value.status,
        f"{prefix}/cgroup.bin": value.cgroup,
        f"{prefix}/executable-target.bin": value.executable_target,
        f"{prefix}/mountinfo.bin": value.mountinfo,
        f"{prefix}/stat-after.bin": value.stat_after,
    }
    for item in value.namespace_links:
        result[f"{prefix}/namespaces/{item.kind.value}.bin"] = item.target
    return result


def _candidate(value: PilotApptainerInvocationCandidate) -> dict[str, object]:
    return {
        "cluster_name": value.cluster_name,
        "command_argv_sha256": value.command_argv_sha256,
        "expected_witness_sha256": value.expected_witness_sha256,
        "gate_process_identity": value.gate_process.process_identity,
        "invocation_ordinal": value.invocation_ordinal,
        "job_id": value.job_id,
        "job_root_cgroup_path": value.job_root_cgroup_path,
        "node_name": value.node_name,
        "run_id": value.run_id,
        "sif_sha256": value.sif_sha256,
        "step_id": value.step_id,
        "step_root_cgroup_path": value.step_root_cgroup_path,
        "witness_process_identity": value.witness_process.process_identity,
    }


def _qualification(
    value: PilotApptainerInvocationQualification,
) -> dict[str, object]:
    return {
        "disposition": value.disposition.value,
        "failures": list(value.failures),
        "invocation_identity": value.invocation_identity,
        "worker_binding_status": value.worker_binding_status,
    }


def _prepare_parent(root: Path, parent: Path) -> None:
    missing: list[Path] = []
    current = parent
    while current != root:
        if root not in current.parents:
            raise PilotHarnessInvocationEvidenceStoreError(
                "invocation evidence path escapes its root"
            )
        if current.exists() or current.is_symlink():
            break
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        directory.mkdir(mode=0o700)
    chain: list[Path] = []
    current = parent
    while True:
        chain.append(current)
        if current == root:
            break
        current = current.parent
    for directory in reversed(chain):
        metadata = directory.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
            or metadata.st_uid != os.geteuid()
        ):
            raise PilotHarnessInvocationEvidenceStoreError(
                "invocation evidence directory is unsafe"
            )


def _publish(root: Path, path: Path, payload: bytes) -> None:
    _prepare_parent(root, path.parent)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    os.fchmod(descriptor, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def materialize_pilot_harness_invocation_evidence(
    deployment: PilotHarnessDeploymentPlan,
    invocation: PilotApptainerInvocationPlan,
    ready: ApptainerInvocationBarrierRecord,
    gate: StableLinuxProcessCapture,
    discovery: ExactWitnessProcessDiscovery,
    candidate: PilotApptainerInvocationCandidate,
    qualification: PilotApptainerInvocationQualification,
) -> Path:
    """Publish one immutable directory; its manifest is written last."""

    final = deployment.evidence_root / (
        f"apptainer-invocation-{invocation.invocation_ordinal:06d}"
    )
    partial = deployment.evidence_root / f".{final.name}.{uuid.uuid4().hex}.partial"
    if final.exists() or final.is_symlink():
        raise PilotHarnessInvocationEvidenceStoreError(
            "invocation evidence already exists"
        )
    payloads: dict[str, bytes] = {
        "invocation-plan.json": encode_pilot_apptainer_invocation_plan(invocation),
        "invocation-ready.json": encode_apptainer_invocation_barrier(ready),
        "candidate.json": _canonical(_candidate(candidate)),
        "qualification.json": _canonical(_qualification(qualification)),
        "discovery.json": _canonical(
            {
                "observed_pids": list(discovery.observed_pids),
                "witness_pid": discovery.witness.snapshot.pid,
                "non_witness_pids": [
                    item.snapshot.pid for item in discovery.non_witnesses
                ],
            }
        ),
    }
    payloads.update(_capture_payloads("gate", gate))
    payloads.update(_capture_payloads("witness", discovery.witness))
    for peer in discovery.non_witnesses:
        payloads.update(_capture_payloads(f"peers/{peer.snapshot.pid}", peer))
    try:
        partial.mkdir(mode=0o700)
        for relative, payload in sorted(payloads.items()):
            _publish(partial, partial / relative, payload)
        entries = [
            {
                "path": relative,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size_bytes": len(payload),
            }
            for relative, payload in sorted(payloads.items())
        ]
        manifest = _canonical(
            {
                "evidence_schema_version": SCHEMA_V01,
                "files": entries,
                "invocation_identity": qualification.invocation_identity,
                "invocation_ordinal": invocation.invocation_ordinal,
                "invocation_plan_sha256": pilot_apptainer_invocation_plan_sha256(
                    invocation
                ),
                "qualification_disposition": qualification.disposition.value,
                "run_id": deployment.run_id,
                "schema_version": MANIFEST_SCHEMA_V01,
            }
        )
        _publish(partial, partial / "manifest.json", manifest)
        _sync(partial)
        os.rename(partial, final)
        _sync(deployment.evidence_root)
    except BaseException as exc:
        shutil.rmtree(partial, ignore_errors=True)
        raise PilotHarnessInvocationEvidenceStoreError(
            "cannot publish invocation evidence"
        ) from exc
    return final


def _safe_parent_chain(root: Path, path: Path) -> None:
    current = path.parent
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise PilotHarnessInvocationEvidenceStoreError(
                "invocation evidence parent is missing"
            ) from exc
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
            or metadata.st_uid != os.geteuid()
        ):
            raise PilotHarnessInvocationEvidenceStoreError(
                "invocation evidence parent is unsafe"
            )
        if current == root:
            return
        if root not in current.parents:
            raise PilotHarnessInvocationEvidenceStoreError(
                "invocation evidence path escapes its root"
            )
        current = current.parent


def _read(root: Path, path: Path) -> bytes:
    _safe_parent_chain(root, path)
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o400
            or before.st_uid != os.geteuid()
            or before.st_size < 1
            or before.st_size > _MAX_FILE
        ):
            raise OSError("unsafe")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(_MAX_FILE + 1)
            after = os.fstat(stream.fileno())
    except OSError as exc:
        raise PilotHarnessInvocationEvidenceStoreError(
            f"invocation evidence is unsafe: {path}"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessInvocationEvidenceStoreError(
            "invocation evidence changed while reading"
        )
    return payload


def verify_pilot_harness_invocation_evidence(
    directory: Path,
) -> VerifiedPilotHarnessInvocationEvidence:
    root = Path(directory)
    try:
        metadata = root.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
            or metadata.st_uid != os.geteuid()
        ):
            raise OSError("unsafe")
        manifest_payload = _read(root, root / "manifest.json")
        manifest = json.loads(manifest_payload)
        if (
            not isinstance(manifest, dict)
            or manifest.get("schema_version") != MANIFEST_SCHEMA_V01
            or not isinstance(manifest.get("files"), list)
        ):
            raise ValueError("manifest")
        declared_paths: set[str] = set()
        for item in manifest["files"]:
            if not isinstance(item, dict) or set(item) != {
                "path", "sha256", "size_bytes"
            }:
                raise ValueError("entry")
            relative = item["path"]
            if (
                not isinstance(relative, str)
                or not relative
                or relative.startswith("/")
                or ".." in Path(relative).parts
                or relative in declared_paths
            ):
                raise ValueError("path")
            payload = _read(root, root / relative)
            if (
                len(payload) != item["size_bytes"]
                or hashlib.sha256(payload).hexdigest() != item["sha256"]
            ):
                raise ValueError("digest")
            declared_paths.add(relative)
        actual = {
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_file()
        }
        if actual != declared_paths | {"manifest.json"}:
            raise ValueError("unaccounted files")
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise PilotHarnessInvocationEvidenceStoreError(
            "invocation evidence verification failed"
        ) from exc
    return VerifiedPilotHarnessInvocationEvidence(
        root,
        hashlib.sha256(manifest_payload).hexdigest(),
        manifest["qualification_disposition"],
        manifest["invocation_identity"],
        len(declared_paths),
    )
