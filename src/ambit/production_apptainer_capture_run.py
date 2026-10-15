"""Production-native terminal capture for one released Apptainer invocation."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from .production_apptainer_precondition import (
    PRODUCTION_APPTAINER_ACTIVE_SCHEMA_V01,
    PRODUCTION_APPTAINER_LAUNCH_PLAN_SCHEMA_V01,
)
from .production_workload_barrier import validate_production_workload_release
from .schemas.production_channel_precondition import (
    ProductionChannelPreconditionKind,
    ProductionChannelPreconditionReceipt,
)
from .schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
    derive_command_argv_sha256,
)
from .schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadTermination,
)
from .schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from .storage.json_compatibility_manifest import decode_compatibility_manifest
from .storage.json_production_channel_precondition import (
    decode_production_channel_precondition_receipt,
    production_channel_precondition_receipt_sha256,
)
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
    decode_production_workload_release,
    encode_production_workload_release,
)
from .storage.json_production_workload_execution import (
    decode_production_workload_execution_observation,
)
from .storage.json_sensor_bundle import (
    decode_sensor_channel_outcome,
    encode_sensor_channel_outcome,
)


PRODUCTION_APPTAINER_CAPTURE_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-apptainer-capture-provenance/v0.1"
)
PRODUCTION_APPTAINER_CAPTURE_MANIFEST_SCHEMA_V01 = (
    "ambit.production-apptainer-capture-manifest/v0.1"
)
PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01 = tuple(
    sorted(
        (
            "apptainer-capture-provenance",
            "apptainer-channel-precondition",
            "apptainer-live-ancestry",
            "apptainer-launch-plan",
            "apptainer-mount-namespace",
            "apptainer-terminal-outcome",
            "apptainer-workload-execution",
            "apptainer-workload-release",
        )
    )
)
_FIXED_SOURCE_FILES = {
    "channel-precondition.json",
    "compatibility-manifest.json",
    "workload-execution.json",
    "workload-ready.json",
    "workload-release.json",
}
_FIXED_DERIVED_FILES = {
    "apptainer-channel-outcome.json",
    "capture-provenance.json",
}
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionApptainerCaptureRunError(ValueError):
    """Raised when production invocation evidence is incomplete or substituted."""


@dataclass(frozen=True)
class ProductionApptainerCaptureRun:
    directory: Path
    run_id: str
    outcome: SensorChannelOutcome
    workload_termination: ProductionWorkloadTermination
    release_sha256: str
    manifest_sha256: str
    precondition_artifact_sha256: tuple[tuple[str, str], ...]


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _mapping(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionApptainerCaptureRunError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ProductionApptainerCaptureRunError(f"{field} is noncanonical")
    return value


def _stable_file(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionApptainerCaptureRunError(f"{field} is unavailable") from exc
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionApptainerCaptureRunError(f"{field} changed while read")
    return payload


def _relative_file(root: Path, relative: str, field: str) -> bytes:
    parsed = PurePosixPath(relative) if isinstance(relative, str) else None
    if (
        parsed is None
        or parsed.is_absolute()
        or not parsed.parts
        or ".." in parsed.parts
        or parsed.as_posix() != relative
    ):
        raise ProductionApptainerCaptureRunError(f"{field} path is invalid")
    current = root
    for part in parsed.parts[:-1]:
        current /= part
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionApptainerCaptureRunError(
                f"{field} path is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise ProductionApptainerCaptureRunError(f"{field} path is unsafe")
    return _stable_file(root.joinpath(*parsed.parts), field, allow_empty=True)


def _private_root(path: Path) -> Path:
    root = Path(path)
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionApptainerCaptureRunError(
            "coordination root is unavailable"
        ) from exc
    if (
        not root.is_absolute()
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionApptainerCaptureRunError(
            "coordination root must be a private real directory"
        )
    return root


def _receipt_artifact(
    receipt: ProductionChannelPreconditionReceipt,
    suffix: str,
) -> str:
    matches = [item.relative_path for item in receipt.artifacts if item.relative_path.endswith(suffix)]
    if len(matches) != 1:
        raise ProductionApptainerCaptureRunError(
            "Apptainer precondition artifact set is incomplete"
        )
    return matches[0]


def _validate_active_and_launch(
    *,
    active_payload: bytes,
    mountinfo_payload: bytes,
    launch_payload: bytes,
    ready: ProductionWorkloadReady,
    release: ProductionWorkloadRelease,
) -> None:
    active = _mapping(active_payload, "active observation")
    launch = _mapping(launch_payload, "launch plan")
    subject = ready.subject
    if (
        set(active)
        != {
            "schema_version",
            "run_id",
            "subject_sha256",
            "cluster_name",
            "job_id",
            "step_id",
            "node_name",
            "gate_pid",
            "launcher_pid",
            "gate_mount_namespace_inode",
            "launcher_mount_namespace_inode",
            "mountinfo_sha256",
            "processes",
            "observed_at_utc",
        }
        or active.get("schema_version") != PRODUCTION_APPTAINER_ACTIVE_SCHEMA_V01
        or active.get("run_id") != release.run_id
        or active.get("subject_sha256") != release.subject_sha256
        or active.get("cluster_name") != subject.cluster_name
        or active.get("job_id") != subject.job_id
        or active.get("step_id") != subject.step_id
        or active.get("node_name") != subject.node_name
        or active.get("gate_pid") != subject.pid
        or active.get("gate_mount_namespace_inode")
        == active.get("launcher_mount_namespace_inode")
        or active.get("mountinfo_sha256") != _sha256(mountinfo_payload)
        or not isinstance(active.get("processes"), list)
        or not active["processes"]
    ):
        raise ProductionApptainerCaptureRunError(
            "active Apptainer observation disagrees"
        )
    if (
        set(launch)
        != {
            "schema_version",
            "run_id",
            "launcher_pid",
            "launcher_process_start_ticks",
            "apptainer_path",
            "apptainer_sha256",
            "sif_path",
            "sif_sha256",
            "gate_path",
            "gate_sha256",
            "runtime_options",
            "launch_argv",
        }
        or launch.get("schema_version")
        != PRODUCTION_APPTAINER_LAUNCH_PLAN_SCHEMA_V01
        or launch.get("run_id") != release.run_id
        or launch.get("launcher_pid") != active.get("launcher_pid")
        or launch.get("sif_sha256") != release.sif_sha256
        or not isinstance(launch.get("launch_argv"), list)
        or "--" not in launch["launch_argv"]
    ):
        raise ProductionApptainerCaptureRunError("Apptainer launch plan disagrees")
    separator = launch["launch_argv"].index("--")
    command = launch["launch_argv"][separator + 1 :]
    if (
        tuple(command) != release.command_argv
        or derive_command_argv_sha256(tuple(command))
        != release.command_argv_sha256
    ):
        raise ProductionApptainerCaptureRunError(
            "Apptainer launch command disagrees"
        )


def _outcome(
    workload: ProductionWorkloadExecutionObservation,
) -> SensorChannelOutcome:
    if workload.termination is ProductionWorkloadTermination.OBSERVATION_FAILED:
        return SensorChannelOutcome(
            channel=SensorChannel.APPTAINER,
            disposition=SensorTerminalDisposition.FAILED,
            evidence_artifact_ids=PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01,
            observed_records=None,
            lost_records=None,
            reason_code="apptainer-terminal-observation-failed",
        )
    return SensorChannelOutcome(
        channel=SensorChannel.APPTAINER,
        disposition=SensorTerminalDisposition.COLLECTED,
        evidence_artifact_ids=PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=1,
        lost_records=0,
        reason_code=None,
    )


def _decode_sources(payloads: dict[str, bytes]):
    try:
        ready = decode_production_workload_ready(payloads["workload-ready.json"])
        release = decode_production_workload_release(payloads["workload-release.json"])
        workload = decode_production_workload_execution_observation(
            payloads["workload-execution.json"]
        )
        receipt = decode_production_channel_precondition_receipt(
            payloads["channel-precondition.json"]
        )
        compatibility = decode_compatibility_manifest(
            payloads["compatibility-manifest.json"]
        )
    except (TypeError, ValueError) as exc:
        raise ProductionApptainerCaptureRunError(
            "production Apptainer source document is invalid"
        ) from exc
    validate_production_workload_release(ready, release)
    release_sha256 = _sha256(encode_production_workload_release(release))
    precondition = next(
        item
        for item in release.channel_preconditions
        if item.channel is SensorChannel.APPTAINER
    )
    admitted = compatibility.channel_by_name[SensorChannel.APPTAINER]
    if (
        workload.run_id != release.run_id
        or workload.workload_release_sha256 != release_sha256
        or receipt.run_id != release.run_id
        or receipt.channel is not SensorChannel.APPTAINER
        or receipt.kind is not ProductionChannelPreconditionKind.INVOCATION_OBSERVED
        or receipt.subject_sha256 != release.subject_sha256
        or receipt.compatibility_epoch_id != release.compatibility_epoch_id
        or receipt.compatibility_manifest_sha256
        != release.compatibility_manifest_sha256
        or receipt.channel_implementation_sha256 != admitted.implementation_sha256
        or receipt.channel_configuration_sha256 != admitted.configuration_sha256
        or receipt.qualification_evidence_sha256
        != admitted.qualification_evidence_sha256
        or compatibility.compatibility_epoch_id != release.compatibility_epoch_id
        or _sha256(payloads["compatibility-manifest.json"])
        != release.compatibility_manifest_sha256
        or production_channel_precondition_receipt_sha256(receipt)
        != precondition.evidence_sha256
    ):
        raise ProductionApptainerCaptureRunError(
            "production Apptainer source chain disagrees"
        )
    return ready, release, workload, receipt, release_sha256


def _manifest(payloads: dict[str, bytes], run_id: str) -> bytes:
    return _canonical(
        {
            "schema_version": PRODUCTION_APPTAINER_CAPTURE_MANIFEST_SCHEMA_V01,
            "run_id": run_id,
            "files": [
                {"path": name, "sha256": _sha256(payload), "size_bytes": len(payload)}
                for name, payload in sorted(payloads.items())
            ],
        }
    )


def _publish(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def materialize_production_apptainer_capture(
    *,
    coordination_root: Path,
    compatibility_manifest_path: Path,
    workload_observation_relative_path: str,
    destination: Path,
) -> ProductionApptainerCaptureRun:
    """Seal production-native invocation evidence without pilot migration."""

    root = _private_root(coordination_root)
    output = Path(destination)
    if not output.is_absolute() or output.exists() or output.is_symlink():
        raise ProductionApptainerCaptureRunError("destination is invalid or used")
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionApptainerCaptureRunError("destination parent is unsafe")
    payloads = {
        "workload-ready.json": _stable_file(root / "workload-ready.json", "workload-ready"),
        "workload-release.json": _stable_file(root / "workload-release.json", "workload-release"),
        "channel-precondition.json": _stable_file(
            root / "preconditions" / "apptainer.json", "Apptainer precondition"
        ),
        "compatibility-manifest.json": _stable_file(
            Path(compatibility_manifest_path), "compatibility manifest"
        ),
        "workload-execution.json": _relative_file(
            root, workload_observation_relative_path, "workload execution"
        ),
    }
    ready, release, workload, receipt, release_sha256 = _decode_sources(payloads)
    artifact_payloads: dict[str, bytes] = {}
    for artifact in receipt.artifacts:
        payload = _relative_file(root, artifact.relative_path, artifact.artifact_id)
        if len(payload) != artifact.size_bytes or _sha256(payload) != artifact.sha256:
            raise ProductionApptainerCaptureRunError(
                "Apptainer precondition artifact disagrees"
            )
        artifact_payloads[f"precondition-artifacts/{artifact.artifact_id}"] = payload
    active_name = _receipt_artifact(receipt, "/active-observation.json")
    mountinfo_name = _receipt_artifact(receipt, "/gate-mountinfo.txt")
    launch_name = _receipt_artifact(receipt, "/launch-plan.json")
    by_relative = {
        artifact.relative_path: artifact_payloads[
            f"precondition-artifacts/{artifact.artifact_id}"
        ]
        for artifact in receipt.artifacts
    }
    _validate_active_and_launch(
        active_payload=by_relative[active_name],
        mountinfo_payload=by_relative[mountinfo_name],
        launch_payload=by_relative[launch_name],
        ready=ready,
        release=release,
    )
    outcome = _outcome(workload)
    outcome_payload = encode_sensor_channel_outcome(outcome)
    provenance_payload = _canonical(
        {
            "schema_version": PRODUCTION_APPTAINER_CAPTURE_PROVENANCE_SCHEMA_V01,
            "run_id": release.run_id,
            "workload_release_sha256": release_sha256,
            "workload_execution_sha256": _sha256(payloads["workload-execution.json"]),
            "channel_precondition_sha256": _sha256(payloads["channel-precondition.json"]),
            "compatibility_manifest_sha256": _sha256(payloads["compatibility-manifest.json"]),
            "channel_outcome_sha256": _sha256(outcome_payload),
            "precondition_artifacts": [
                {
                    "artifact_id": artifact.artifact_id,
                    "source_relative_path": artifact.relative_path,
                    "package_path": f"precondition-artifacts/{artifact.artifact_id}",
                    "sha256": artifact.sha256,
                    "size_bytes": artifact.size_bytes,
                }
                for artifact in receipt.artifacts
            ],
        }
    )
    package = {
        **payloads,
        **artifact_payloads,
        "apptainer-channel-outcome.json": outcome_payload,
        "capture-provenance.json": provenance_payload,
    }
    manifest_payload = _manifest(package, release.run_id)
    partial = output.parent / f".{output.name}.{uuid.uuid4().hex}.partial"
    partial.mkdir(mode=0o700)
    try:
        for name, payload in sorted(package.items()):
            _publish(partial / name, payload)
        _publish(partial / "manifest.json", manifest_payload)
        verified = verify_production_apptainer_capture(partial)
        os.rename(partial, output)
        return replace(verified, directory=output)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise


def verify_production_apptainer_capture(
    directory: Path,
) -> ProductionApptainerCaptureRun:
    """Independently replay one production-native invocation package."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionApptainerCaptureRunError("capture directory is unsafe")
    manifest_payload = _stable_file(root / "manifest.json", "capture manifest")
    manifest = _mapping(manifest_payload, "capture manifest")
    files = manifest.get("files")
    if (
        set(manifest) != {"schema_version", "run_id", "files"}
        or manifest.get("schema_version")
        != PRODUCTION_APPTAINER_CAPTURE_MANIFEST_SCHEMA_V01
        or not isinstance(manifest.get("run_id"), str)
        or not isinstance(files, list)
        or not files
    ):
        raise ProductionApptainerCaptureRunError("capture manifest is invalid")
    bindings: dict[str, tuple[str, int]] = {}
    for item in files:
        if (
            not isinstance(item, dict)
            or set(item) != {"path", "sha256", "size_bytes"}
            or not isinstance(item.get("path"), str)
            or PurePosixPath(item["path"]).is_absolute()
            or ".." in PurePosixPath(item["path"]).parts
            or PurePosixPath(item["path"]).as_posix() != item["path"]
            or item["path"] in bindings
            or not isinstance(item.get("sha256"), str)
            or _DIGEST.fullmatch(item["sha256"]) is None
            or isinstance(item.get("size_bytes"), bool)
            or not isinstance(item.get("size_bytes"), int)
            or item["size_bytes"] < 0
        ):
            raise ProductionApptainerCaptureRunError("manifest binding is invalid")
        bindings[item["path"]] = (item["sha256"], item["size_bytes"])
    observed_files: set[str] = set()
    for path in root.rglob("*"):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionApptainerCaptureRunError(
                "capture package contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode):
            observed_files.add(path.relative_to(root).as_posix())
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionApptainerCaptureRunError(
                "capture package contains an unsupported entry"
            )
    if observed_files != set(bindings) | {"manifest.json"}:
        raise ProductionApptainerCaptureRunError("capture file set disagrees")
    payloads: dict[str, bytes] = {}
    for name, (digest, size) in bindings.items():
        payload = _stable_file(root / name, name, allow_empty=True)
        if len(payload) != size or _sha256(payload) != digest:
            raise ProductionApptainerCaptureRunError("capture artifact disagrees")
        payloads[name] = payload
    if not _FIXED_SOURCE_FILES | _FIXED_DERIVED_FILES <= set(payloads):
        raise ProductionApptainerCaptureRunError("capture package is incomplete")
    ready, release, workload, receipt, release_sha256 = _decode_sources(payloads)
    provenance = _mapping(payloads["capture-provenance.json"], "capture provenance")
    artifact_rows = provenance.get("precondition_artifacts")
    if (
        set(provenance)
        != {
            "schema_version",
            "run_id",
            "workload_release_sha256",
            "workload_execution_sha256",
            "channel_precondition_sha256",
            "compatibility_manifest_sha256",
            "channel_outcome_sha256",
            "precondition_artifacts",
        }
        or provenance.get("schema_version")
        != PRODUCTION_APPTAINER_CAPTURE_PROVENANCE_SCHEMA_V01
        or provenance.get("run_id") != release.run_id
        or provenance.get("workload_release_sha256") != release_sha256
        or provenance.get("workload_execution_sha256")
        != _sha256(payloads["workload-execution.json"])
        or provenance.get("channel_precondition_sha256")
        != _sha256(payloads["channel-precondition.json"])
        or provenance.get("compatibility_manifest_sha256")
        != _sha256(payloads["compatibility-manifest.json"])
        or provenance.get("channel_outcome_sha256")
        != _sha256(payloads["apptainer-channel-outcome.json"])
        or not isinstance(artifact_rows, list)
        or len(artifact_rows) != len(receipt.artifacts)
    ):
        raise ProductionApptainerCaptureRunError("capture provenance disagrees")
    expected_rows = [
        {
            "artifact_id": artifact.artifact_id,
            "source_relative_path": artifact.relative_path,
            "package_path": f"precondition-artifacts/{artifact.artifact_id}",
            "sha256": artifact.sha256,
            "size_bytes": artifact.size_bytes,
        }
        for artifact in receipt.artifacts
    ]
    if artifact_rows != expected_rows:
        raise ProductionApptainerCaptureRunError("precondition artifacts disagree")
    by_relative: dict[str, bytes] = {}
    for artifact in receipt.artifacts:
        package_path = f"precondition-artifacts/{artifact.artifact_id}"
        payload = payloads.get(package_path)
        if payload is None or len(payload) != artifact.size_bytes or _sha256(payload) != artifact.sha256:
            raise ProductionApptainerCaptureRunError(
                "precondition artifact copy disagrees"
            )
        by_relative[artifact.relative_path] = payload
    _validate_active_and_launch(
        active_payload=by_relative[_receipt_artifact(receipt, "/active-observation.json")],
        mountinfo_payload=by_relative[_receipt_artifact(receipt, "/gate-mountinfo.txt")],
        launch_payload=by_relative[_receipt_artifact(receipt, "/launch-plan.json")],
        ready=ready,
        release=release,
    )
    try:
        outcome = decode_sensor_channel_outcome(
            payloads["apptainer-channel-outcome.json"]
        )
    except (TypeError, ValueError) as exc:
        raise ProductionApptainerCaptureRunError("channel outcome is invalid") from exc
    if outcome != _outcome(workload):
        raise ProductionApptainerCaptureRunError("channel outcome disagrees")
    if manifest.get("run_id") != release.run_id:
        raise ProductionApptainerCaptureRunError("manifest run_id disagrees")
    return ProductionApptainerCaptureRun(
        directory=root,
        run_id=release.run_id,
        outcome=outcome,
        workload_termination=workload.termination,
        release_sha256=release_sha256,
        manifest_sha256=_sha256(manifest_payload),
        precondition_artifact_sha256=tuple(
            (artifact.artifact_id, artifact.sha256) for artifact in receipt.artifacts
        ),
    )
