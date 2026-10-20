"""Atomic same-run production task/process and Apptainer identity package."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .process_channel_capture_run import (
    ProcessChannelCaptureRunError,
    verify_process_channel_capture,
)
from .production_apptainer_capture_run import (
    ProductionApptainerCaptureRunError,
    verify_production_apptainer_capture,
)
from .production_runtime_identity import derive_production_runtime_identity
from .production_workflow_state_source import (
    ProductionWorkflowStateSourceError,
    verify_production_workflow_state_source,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.apptainer_invocation import ApptainerInvocationObservation
from .pilot_task_process_projection import PilotTaskProcessProjection
from .storage.json_apptainer_invocation import (
    decode_apptainer_invocation_observation,
    encode_apptainer_invocation_observation,
)
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
    encode_pilot_task_process_projection,
)
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
    decode_production_workload_release,
)
from .storage.jsonl_process_sensor_records import (
    decode_process_sensor_stream,
    encode_process_sensor_record,
)


PRODUCTION_RUNTIME_IDENTITY_PROVENANCE_SCHEMA_V02 = (
    "ambit.production-runtime-identity-provenance/v0.2"
)
_MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024
_OUTPUT_FILES = {
    "task-process-projection.json",
    "apptainer-invocation.json",
    "provenance.json",
}


class ProductionRuntimeIdentityPackageError(ValueError):
    """Raised when runtime identity evidence is unsafe or cannot be replayed."""


@dataclass(frozen=True)
class ProductionRuntimeIdentityPackage:
    directory: Path
    run_id: str
    projection: PilotTaskProcessProjection
    invocation: ApptainerInvocationObservation
    manifest_sha256: str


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


def _regular_bytes(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionRuntimeIdentityPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise ProductionRuntimeIdentityPackageError(
                f"{field} must be a bounded regular file"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionRuntimeIdentityPackageError(f"{field} changed while read")
    return payload


def _tree_payloads(root: Path, prefix: str) -> dict[str, bytes]:
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionRuntimeIdentityPackageError(
            f"{prefix} source is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionRuntimeIdentityPackageError(f"{prefix} source is unsafe")
    result: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        item = path.lstat()
        if stat.S_ISLNK(item.st_mode):
            raise ProductionRuntimeIdentityPackageError(
                f"{prefix} source contains a symlink"
            )
        if stat.S_ISREG(item.st_mode):
            relative = path.relative_to(root).as_posix()
            result[f"source/{prefix}/{relative}"] = _regular_bytes(
                path, f"{prefix} artifact {relative}", allow_empty=True
            )
        elif not stat.S_ISDIR(item.st_mode):
            raise ProductionRuntimeIdentityPackageError(
                f"{prefix} source contains an unsupported entry"
            )
    if not result:
        raise ProductionRuntimeIdentityPackageError(f"{prefix} source is empty")
    return result


def _write_once(path: Path, payload: bytes) -> None:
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
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        os.close(descriptor)


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _manifest_bindings(payload: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        for line in payload.decode("ascii").splitlines():
            digest, name = line.split("  ", 1)
            path = PurePosixPath(name)
            if (
                len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
                or path.is_absolute()
                or ".." in path.parts
                or path.as_posix() != name
                or name in result
            ):
                raise ValueError
            result[name] = digest
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProductionRuntimeIdentityPackageError(
            "runtime identity manifest is invalid"
        ) from exc
    return result


def _bound_derivation(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_runtime_identity",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionRuntimeIdentityPackageError(
            "derivation source disagrees with loaded implementation"
        ) from exc


def _json(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionRuntimeIdentityPackageError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ProductionRuntimeIdentityPackageError(f"{field} is noncanonical")
    return value


def _apptainer_artifact(
    apptainer_root: Path, suffix: str
) -> tuple[bytes, str]:
    provenance = _json(
        _regular_bytes(
            apptainer_root / "capture-provenance.json", "Apptainer provenance"
        ),
        "Apptainer provenance",
    )
    rows = provenance.get("precondition_artifacts")
    if not isinstance(rows, list):
        raise ProductionRuntimeIdentityPackageError(
            "Apptainer provenance artifact set is invalid"
        )
    matches = [
        item
        for item in rows
        if isinstance(item, dict)
        and isinstance(item.get("source_relative_path"), str)
        and item["source_relative_path"].endswith(suffix)
    ]
    if len(matches) != 1 or not isinstance(matches[0].get("package_path"), str):
        raise ProductionRuntimeIdentityPackageError(
            f"Apptainer {suffix} artifact is missing or ambiguous"
        )
    package_path = matches[0]["package_path"]
    path = PurePosixPath(package_path)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != package_path:
        raise ProductionRuntimeIdentityPackageError(
            f"Apptainer {suffix} artifact path is invalid"
        )
    return (
        _regular_bytes(apptainer_root.joinpath(*path.parts), suffix),
        package_path,
    )


def _derive(
    process_root: Path,
    apptainer_root: Path,
    workflow_root: Path,
) -> tuple[PilotTaskProcessProjection, ApptainerInvocationObservation, dict[str, str]]:
    try:
        process = verify_process_channel_capture(process_root)
        apptainer = verify_production_apptainer_capture(apptainer_root)
        workflow = verify_production_workflow_state_source(workflow_root)
        if process.run_id != apptainer.run_id or process.run_id != workflow.run_id:
            raise ProductionRuntimeIdentityPackageError(
                "runtime identity source run identities disagree"
            )
        process_payload = _regular_bytes(
            process_root / "process.jsonl", "process stream"
        )
        records = decode_process_sensor_stream(process_payload)
        if (
            b"".join(encode_process_sensor_record(item) for item in records)
            != process_payload
        ):
            raise ProductionRuntimeIdentityPackageError(
                "process stream is noncanonical"
            )
        ready_payload = _regular_bytes(
            apptainer_root / "workload-ready.json", "workload-ready"
        )
        release_payload = _regular_bytes(
            apptainer_root / "workload-release.json", "workload-release"
        )
        ready = decode_production_workload_ready(ready_payload)
        release = decode_production_workload_release(release_payload)
        if workflow.source_host != ready.subject.node_name:
            raise ProductionRuntimeIdentityPackageError(
                "workflow-state and runtime node identities disagree"
            )
        active_payload, active_path = _apptainer_artifact(
            apptainer_root, "/active-observation.json"
        )
        launch_payload, launch_path = _apptainer_artifact(
            apptainer_root, "/launch-plan.json"
        )
        result = derive_production_runtime_identity(
            process_records=records,
            process_stream_sha256=_sha256(process_payload),
            workload_ready_sha256=_sha256(ready_payload),
            ready=ready,
            release=release,
            active_observation=_json(active_payload, "active Apptainer observation"),
            launch_plan=_json(launch_payload, "Apptainer launch plan"),
            apptainer_manifest_sha256=apptainer.manifest_sha256,
            workflow_clock_domain_id=workflow.clock_domain_id,
            controller_observed_identity=workflow.controller.observed_identity,
        )
    except ProductionRuntimeIdentityPackageError:
        raise
    except (
        OSError,
        TypeError,
        ValueError,
        ProcessChannelCaptureRunError,
        ProductionApptainerCaptureRunError,
        ProductionWorkflowStateSourceError,
    ) as exc:
        raise ProductionRuntimeIdentityPackageError(
            "production runtime identity source replay failed"
        ) from exc
    return result.projection, result.invocation, {
        "process_manifest_sha256": process.manifest_sha256,
        "apptainer_manifest_sha256": apptainer.manifest_sha256,
        "process_stream_sha256": _sha256(process_payload),
        "workload_ready_sha256": _sha256(ready_payload),
        "workload_release_sha256": _sha256(release_payload),
        "active_observation_package_path": active_path,
        "active_observation_sha256": _sha256(active_payload),
        "launch_plan_package_path": launch_path,
        "launch_plan_sha256": _sha256(launch_payload),
        "workflow_state_manifest_sha256": _sha256(
            _regular_bytes(workflow_root / "SHA256SUMS", "workflow-state manifest")
        ),
    }


def _provenance(
    *,
    run_id: str,
    source: dict[str, str],
    derivation_payload: bytes,
    projection_payload: bytes,
    invocation_payload: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": PRODUCTION_RUNTIME_IDENTITY_PROVENANCE_SCHEMA_V02,
            "run_id": run_id,
            **source,
            "derivation_sha256": _sha256(derivation_payload),
            "task_process_projection_sha256": _sha256(projection_payload),
            "apptainer_invocation_sha256": _sha256(invocation_payload),
        }
    )


def materialize_production_runtime_identity_package(
    *,
    process_channel: Path,
    apptainer_channel: Path,
    workflow_state_source: Path,
    expected_process_manifest_sha256: str,
    expected_apptainer_manifest_sha256: str,
    expected_workflow_state_manifest_sha256: str,
    derivation_path: Path,
    destination: Path,
) -> ProductionRuntimeIdentityPackage:
    """Snapshot same-run channels and workflow state, derive, replay, and publish."""

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise ProductionRuntimeIdentityPackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionRuntimeIdentityPackageError("destination parent is unsafe")
    try:
        process_result = verify_process_channel_capture(Path(process_channel))
        apptainer_result = verify_production_apptainer_capture(
            Path(apptainer_channel)
        )
        workflow_result = verify_production_workflow_state_source(
            Path(workflow_state_source)
        )
    except (
        ProcessChannelCaptureRunError,
        ProductionApptainerCaptureRunError,
        ProductionWorkflowStateSourceError,
    ) as exc:
        raise ProductionRuntimeIdentityPackageError(
            "production runtime identity source package is invalid"
        ) from exc
    if process_result.manifest_sha256 != expected_process_manifest_sha256:
        raise ProductionRuntimeIdentityPackageError(
            "process channel manifest digest disagrees"
        )
    if apptainer_result.manifest_sha256 != expected_apptainer_manifest_sha256:
        raise ProductionRuntimeIdentityPackageError(
            "Apptainer channel manifest digest disagrees"
        )
    workflow_manifest_sha256 = _sha256(
        _regular_bytes(
            Path(workflow_state_source) / "SHA256SUMS", "workflow-state manifest"
        )
    )
    if workflow_manifest_sha256 != expected_workflow_state_manifest_sha256:
        raise ProductionRuntimeIdentityPackageError(
            "workflow-state source manifest digest disagrees"
        )
    if workflow_result.run_id != process_result.run_id:
        raise ProductionRuntimeIdentityPackageError(
            "workflow-state source run identity disagrees"
        )
    derivation_payload = _bound_derivation(
        _regular_bytes(Path(derivation_path), "derivation implementation")
    )
    payloads = {
        **_tree_payloads(Path(process_channel), "process-channel"),
        **_tree_payloads(Path(apptainer_channel), "apptainer-channel"),
        **_tree_payloads(Path(workflow_state_source), "workflow-state"),
    }
    try:
        partial.mkdir(mode=0o700)
        for name, payload in sorted(payloads.items()):
            _write_once(partial / name, payload)
        projection, invocation, source = _derive(
            partial / "source/process-channel",
            partial / "source/apptainer-channel",
            partial / "source/workflow-state",
        )
        projection_payload = encode_pilot_task_process_projection(projection)
        invocation_payload = encode_apptainer_invocation_observation(invocation)
        derived = {
            "task-process-projection.json": projection_payload,
            "apptainer-invocation.json": invocation_payload,
            "provenance.json": _provenance(
                run_id=projection.run_id,
                source=source,
                derivation_payload=derivation_payload,
                projection_payload=projection_payload,
                invocation_payload=invocation_payload,
            ),
        }
        for name, payload in sorted(derived.items()):
            _write_once(partial / name, payload)
        all_payloads = {**payloads, **derived}
        manifest_payload = _manifest(all_payloads)
        _write_once(partial / "SHA256SUMS", manifest_payload)
        verified = verify_production_runtime_identity_package(
            partial, derivation_path=derivation_path
        )
        directory_descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_descriptor)
        finally:
            os.close(directory_descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
        return ProductionRuntimeIdentityPackage(
            output,
            verified.run_id,
            verified.projection,
            verified.invocation,
            verified.manifest_sha256,
        )
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise


def verify_production_runtime_identity_package(
    directory: Path,
    *,
    derivation_path: Path,
) -> ProductionRuntimeIdentityPackage:
    """Recompute both identity artifacts from every packaged source byte."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionRuntimeIdentityPackageError(
            "runtime identity package root is unsafe"
        )
    actual: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionRuntimeIdentityPackageError(
                "runtime identity package contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode):
            name = path.relative_to(root).as_posix()
            actual[name] = _regular_bytes(path, name, allow_empty=True)
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionRuntimeIdentityPackageError(
                "runtime identity package contains an unsupported entry"
            )
    manifest_payload = actual.pop("SHA256SUMS", None)
    if manifest_payload is None or manifest_payload != _manifest(actual):
        raise ProductionRuntimeIdentityPackageError(
            "runtime identity checksum manifest disagrees"
        )
    bindings = _manifest_bindings(manifest_payload)
    if set(bindings) != set(actual) or not _OUTPUT_FILES <= set(actual):
        raise ProductionRuntimeIdentityPackageError(
            "runtime identity package file set is invalid"
        )
    source_names = set(actual) - _OUTPUT_FILES
    if (
        not source_names
        or any(
            not name.startswith("source/process-channel/")
            and not name.startswith("source/apptainer-channel/")
            and not name.startswith("source/workflow-state/")
            for name in source_names
        )
    ):
        raise ProductionRuntimeIdentityPackageError(
            "runtime identity source set is invalid"
        )
    derivation_payload = _bound_derivation(
        _regular_bytes(Path(derivation_path), "derivation implementation")
    )
    projection, invocation, source = _derive(
        root / "source/process-channel",
        root / "source/apptainer-channel",
        root / "source/workflow-state",
    )
    projection_payload = encode_pilot_task_process_projection(projection)
    invocation_payload = encode_apptainer_invocation_observation(invocation)
    expected_provenance = _provenance(
        run_id=projection.run_id,
        source=source,
        derivation_payload=derivation_payload,
        projection_payload=projection_payload,
        invocation_payload=invocation_payload,
    )
    try:
        observed_projection = decode_pilot_task_process_projection(
            actual["task-process-projection.json"]
        )
        observed_invocation = decode_apptainer_invocation_observation(
            actual["apptainer-invocation.json"]
        )
    except (TypeError, ValueError) as exc:
        raise ProductionRuntimeIdentityPackageError(
            "runtime identity derived output is invalid"
        ) from exc
    if (
        observed_projection != projection
        or observed_invocation != invocation
        or actual["task-process-projection.json"] != projection_payload
        or actual["apptainer-invocation.json"] != invocation_payload
        or actual["provenance.json"] != expected_provenance
    ):
        raise ProductionRuntimeIdentityPackageError(
            "runtime identity package replay disagrees"
        )
    return ProductionRuntimeIdentityPackage(
        root,
        projection.run_id,
        projection,
        invocation,
        _sha256(manifest_payload),
    )
