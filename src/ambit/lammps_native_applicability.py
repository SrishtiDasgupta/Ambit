"""Qualify same-run resource and Apptainer applicability for native LAMMPS."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from .credential_context_capture_run import (
    CredentialContextCaptureRunError,
    verify_credential_context_capture,
)
from .device_accelerator_capture_run import (
    DeviceAcceleratorCaptureRunError,
    verify_device_accelerator_capture,
)
from .lammps_native_evidence_import import (
    LammpsNativeEvidenceImportError,
    verify_lammps_native_evidence_import,
)
from .lammps_native_rank_process_binding import (
    LammpsNativeRankProcessBindingError,
    verify_lammps_native_rank_process_binding,
)
from .schemas.device_accelerator import DeviceAcceleratorApplicability


SCHEMA = "ambit.lammps-native-applicability/v0.1"
STATUS = "native-resource-and-invocation-applicability-qualified"
AUTHORITY_COVERAGE = "applicability-qualified-observation-assembly-pending"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_MAX_BYTES = 64 * 1024 * 1024


class LammpsNativeApplicabilityError(ValueError):
    """Raised when same-run applicability evidence is incomplete or disagrees."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _read(path: Path, field: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_BYTES
            or before.st_mode & stat.S_IWOTH
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsNativeApplicabilityError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev, value.st_ino, value.st_mode, value.st_uid,
        value.st_size, value.st_mtime_ns, value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsNativeApplicabilityError(f"{field} changed while read")
    return payload


def _sha(path: Path, field: str) -> str:
    return hashlib.sha256(_read(path, field)).hexdigest()


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _manifest(root: Path) -> bytes:
    return "".join(
        f"{_sha(path, path.name)}  {path.name}\n"
        for path in sorted(root.iterdir(), key=lambda item: item.name)
        if path.is_file() and path.name != "SHA256SUMS"
    ).encode("ascii")


def _derive(native_root: Path, rank_root: Path) -> tuple[dict[str, object], dict[str, object]]:
    try:
        imported = verify_lammps_native_evidence_import(native_root)
        ranks = verify_lammps_native_rank_process_binding(rank_root)
    except (
        LammpsNativeEvidenceImportError,
        LammpsNativeRankProcessBindingError,
    ) as exc:
        raise LammpsNativeApplicabilityError(
            "applicability source replay failed"
        ) from exc
    if (
        (imported.get("schema_version"), imported.get("status"))
        not in {
            (
                "ambit.lammps-native-evidence-import/v0.5",
                "native-evidence-imported-live-applicability-not-measured",
            ),
            (
                "ambit.lammps-native-evidence-import/v0.6",
                "native-evidence-imported-live-applicability-not-measured",
            ),
        }
        or ranks.get("status")
        != "native-rank-processes-bound-applicability-pending"
        or any(
            ranks.get(field) != imported.get(field)
            for field in ("run_id", "job_id", "step_number", "node_count")
        )
    ):
        raise LammpsNativeApplicabilityError(
            "applicability sources disagree"
        )
    rank_nodes = {
        item["node_name"]: item
        for item in ranks.get("nodes", [])
        if isinstance(item, dict) and isinstance(item.get("node_name"), str)
    }
    results = []
    global_tasks: list[int] = []
    for node in imported.get("nodes", []):
        if not isinstance(node, dict) or node.get("node_name") not in rank_nodes:
            raise LammpsNativeApplicabilityError("node applicability is incomplete")
        node_name = str(node["node_name"])
        rank_node = rank_nodes[node_name]
        rank_bindings = rank_node.get("rank_bindings")
        invocations = node.get("invocation_observations")
        if not isinstance(rank_bindings, list) or not isinstance(invocations, list):
            raise LammpsNativeApplicabilityError("rank applicability is incomplete")
        rank_map = {
            item.get("local_task_id"): item
            for item in rank_bindings if isinstance(item, dict)
        }
        if (
            len(rank_map) != len(rank_bindings)
            or len(invocations) != len(rank_bindings)
            or any(
                not isinstance(item, dict)
                or item.get("local_task_id") not in rank_map
                or item.get("task_pid")
                != rank_map[item.get("local_task_id")].get("pid")
                for item in invocations
            )
        ):
            raise LammpsNativeApplicabilityError(
                "rank invocation applicability disagrees"
            )
        global_tasks.extend(int(item["global_task_id"]) for item in invocations)
        credential_root = (
            native_root / "nodes" / node_name
            / "snapshots" / "credential-context"
        )
        device_root = (
            native_root / "nodes" / node_name
            / "snapshots" / "device-accelerator"
        )
        try:
            credential = verify_credential_context_capture(credential_root)
            device = verify_device_accelerator_capture(device_root)
        except (
            CredentialContextCaptureRunError,
            DeviceAcceleratorCaptureRunError,
        ) as exc:
            raise LammpsNativeApplicabilityError(
                "live applicability snapshot replay failed"
            ) from exc
        rank_pids = {int(item["pid"]) for item in rank_bindings}
        rank_lifetimes = {
            str(item["process_lifetime_identity"])
            for item in node.get("task_identities", [])
            if isinstance(item, dict)
        }
        provenance = json.loads(
            _read(device_root / "capture-provenance.json", "device provenance")
        )
        if (
            credential.snapshot.run_id != imported["run_id"]
            or credential.snapshot.node_name != node_name
            or credential.snapshot.coverage_complete is not True
            or credential.subject.tgid not in rank_pids
            or credential.subject.process_lifetime_identity not in rank_lifetimes
            or device.snapshot.run_id != imported["run_id"]
            or device.snapshot.job_id != imported["job_id"]
            or device.snapshot.node_name != node_name
            or device.snapshot.boot_id != rank_node.get("boot_id")
            or device.snapshot.applicability
            is DeviceAcceleratorApplicability.INCONSISTENT
            or not isinstance(provenance, dict)
            or provenance.get("subject_tgid") not in rank_pids
        ):
            raise LammpsNativeApplicabilityError(
                "live applicability identity disagrees"
            )
        results.append(
            {
                "credential_annotation_count": len(
                    credential.snapshot.annotations
                ),
                "credential_manifest_sha256": _sha(
                    credential_root / "SHA256SUMS", "credential manifest"
                ),
                "credential_subject_pid": credential.subject.tgid,
                "device_applicability": device.snapshot.applicability.value,
                "device_manifest_sha256": _sha(
                    device_root / "SHA256SUMS", "device manifest"
                ),
                "invocation_count": len(invocations),
                "node_name": node_name,
                "verification": "pass",
            }
        )
    expected_count = int(imported["task_identity_count"])
    if (
        len(results) != imported.get("node_count")
        or sorted(global_tasks) != list(range(expected_count))
        or sum(int(item["invocation_count"]) for item in results) != expected_count
    ):
        raise LammpsNativeApplicabilityError(
            "allocation applicability coverage is incomplete"
        )
    index: dict[str, object] = {
        "schema_version": SCHEMA,
        "status": STATUS,
        "run_id": imported["run_id"],
        "job_id": imported["job_id"],
        "step_number": imported["step_number"],
        "node_count": imported["node_count"],
        "rank_count": expected_count,
        "invocation_applicability": "required-and-observed",
        "credential_applicability": "always-and-observed",
        "device_applicability": "resource-conditional-and-observed",
        "nodes": results,
        "authority_coverage": AUTHORITY_COVERAGE,
        "verification": "pass",
    }
    return index, imported


def create_lammps_native_applicability(
    *,
    native_import: Path,
    rank_process_binding: Path,
    destination: Path,
    native_import_manifest_sha256: str,
    rank_process_binding_manifest_sha256: str,
    runtime_zipapp_sha256: str,
) -> dict[str, object]:
    for value in (
        native_import_manifest_sha256,
        rank_process_binding_manifest_sha256,
        runtime_zipapp_sha256,
    ):
        if not isinstance(value, str) or _SHA.fullmatch(value) is None:
            raise LammpsNativeApplicabilityError("source digest is invalid")
    if destination.exists() or destination.is_symlink():
        raise LammpsNativeApplicabilityError("destination already exists")
    if _sha(native_import / "SHA256SUMS", "native import manifest") != native_import_manifest_sha256:
        raise LammpsNativeApplicabilityError("native import selector disagrees")
    if _sha(rank_process_binding / "SHA256SUMS", "rank binding manifest") != rank_process_binding_manifest_sha256:
        raise LammpsNativeApplicabilityError("rank binding selector disagrees")
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise LammpsNativeApplicabilityError("partial destination already exists")
    try:
        index, _imported = _derive(native_import, rank_process_binding)
        partial.mkdir(mode=0o700)
        binding = {
            "schema_version": "ambit.lammps-native-applicability-source-binding/v0.1",
            "native_import": str(native_import),
            "native_import_manifest_sha256": native_import_manifest_sha256,
            "rank_process_binding": str(rank_process_binding),
            "rank_process_binding_manifest_sha256": rank_process_binding_manifest_sha256,
            "runtime_zipapp_sha256": runtime_zipapp_sha256,
        }
        _write(partial / "source-binding.json", _canonical(binding))
        _write(partial / "applicability-index.json", _canonical(index))
        _write(partial / "SHA256SUMS", _manifest(partial))
        if verify_lammps_native_applicability(partial) != index:
            raise LammpsNativeApplicabilityError("created replay disagrees")
        partial.rename(destination)
        return index
    except Exception:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise


def verify_lammps_native_applicability(directory: Path) -> dict[str, object]:
    root = Path(directory)
    sums = _read(root / "SHA256SUMS", "outer manifest").decode("ascii").splitlines()
    expected = {}
    for line in sums:
        digest, separator, name = line.partition("  ")
        if separator != "  " or _SHA.fullmatch(digest) is None or name in expected:
            raise LammpsNativeApplicabilityError("outer manifest is invalid")
        expected[name] = digest
    if set(expected) != {"applicability-index.json", "source-binding.json"}:
        raise LammpsNativeApplicabilityError("outer manifest membership disagrees")
    if any(_sha(root / name, name) != digest for name, digest in expected.items()):
        raise LammpsNativeApplicabilityError("outer manifest digest disagrees")
    binding = json.loads(_read(root / "source-binding.json", "source binding"))
    index = json.loads(_read(root / "applicability-index.json", "applicability index"))
    if (
        not isinstance(binding, dict)
        or not isinstance(index, dict)
        or _canonical(binding) != _read(root / "source-binding.json", "source binding")
        or _canonical(index) != _read(root / "applicability-index.json", "applicability index")
        or binding.get("schema_version")
        != "ambit.lammps-native-applicability-source-binding/v0.1"
        or _SHA.fullmatch(str(binding.get("runtime_zipapp_sha256", ""))) is None
    ):
        raise LammpsNativeApplicabilityError("applicability package is invalid")
    native_root = Path(str(binding.get("native_import", "")))
    rank_root = Path(str(binding.get("rank_process_binding", "")))
    if (
        _sha(native_root / "SHA256SUMS", "native import manifest")
        != binding.get("native_import_manifest_sha256")
        or _sha(rank_root / "SHA256SUMS", "rank binding manifest")
        != binding.get("rank_process_binding_manifest_sha256")
    ):
        raise LammpsNativeApplicabilityError("applicability source changed")
    replayed, _imported = _derive(native_root, rank_root)
    if replayed != index:
        raise LammpsNativeApplicabilityError("applicability replay disagrees")
    return index
