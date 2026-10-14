"""Migrate qualified invocation evidence into the production Apptainer channel.

This is an evidence migration boundary, not a new pilot feature.  It independently
replays the existing manifest-bound invocation qualification against the strong
process projection, copies every admitted source byte, and emits pilot-independent
canonical evidence.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .pilot_apptainer_invocation_projection import (
    PilotApptainerInvocationProjectionError,
    project_pilot_apptainer_invocation,
)
from .pilot_task_process_projection import ProjectionIdentityStatus
from .schemas.apptainer_invocation import (
    ApptainerInvocationObservation,
    ApptainerProcessIdentityStrength,
    ApptainerWorkerBindingKind,
)
from .schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from .storage.json_apptainer_invocation import (
    ApptainerInvocationObservationDecodeError,
    decode_apptainer_invocation_observation,
    encode_apptainer_invocation_observation,
)
from .storage.json_pilot_task_process_projection import (
    PilotTaskProcessProjectionDecodeError,
    decode_pilot_task_process_projection,
)
from .storage.json_sensor_bundle import (
    SensorBundleDecodeError,
    decode_sensor_channel_outcome,
    encode_sensor_channel_outcome,
)


APPTAINER_CHANNEL_CAPTURE_PROVENANCE_SCHEMA_V01 = (
    "ambit.apptainer-channel-capture-provenance/v0.1"
)
APPTAINER_CHANNEL_ADAPTER_IDENTIFIER_V01 = "ambit-apptainer-channel-adapter"
APPTAINER_CHANNEL_ADAPTER_VERSION_V01 = "0.1"
APPTAINER_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01 = tuple(
    sorted(
        (
            "apptainer-channel-provenance",
            "apptainer-invocation-observation",
            "apptainer-source-invocation-evidence",
            "apptainer-source-process-projection",
            "apptainer-terminal-outcome",
        )
    )
)
_MANIFEST_SCHEMA = "ambit.pilot-harness-invocation-manifest/v0.1"
_EVIDENCE_SCHEMA = "ambit.pilot-harness-invocation-evidence/v0.1"
_MANIFEST_FIELDS = {
    "evidence_schema_version",
    "files",
    "invocation_identity",
    "invocation_ordinal",
    "invocation_plan_sha256",
    "qualification_disposition",
    "run_id",
    "schema_version",
}
_MAX_FILE_BYTES = 256 * 1024 * 1024
_MAX_SOURCE_BYTES = 1024 * 1024 * 1024


class ApptainerChannelCaptureRunError(RuntimeError):
    """Raised when historical evidence cannot enter the production channel."""


@dataclass(frozen=True)
class ApptainerChannelCapture:
    directory: Path
    observation: ApptainerInvocationObservation
    outcome: SensorChannelOutcome
    manifest_sha256: str


@dataclass(frozen=True)
class VerifiedApptainerChannelCapture:
    directory: Path
    observation: ApptainerInvocationObservation
    outcome: SensorChannelOutcome
    manifest_sha256: str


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


def _mapping(payload: bytes, label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ApptainerChannelCaptureRunError(f"{label} is not valid JSON") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ApptainerChannelCaptureRunError(
            f"{label} is not canonical JSON"
        )
    return value


def _read_regular(path: Path, label: str) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_FILE_BYTES
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(_MAX_FILE_BYTES + 1)
            after = os.fstat(stream.fileno())
    except OSError as exc:
        raise ApptainerChannelCaptureRunError(
            f"{label} must be a readable regular non-symlink file"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise ApptainerChannelCaptureRunError(f"{label} changed while being read")
    return payload


def _verify_invocation_directory(
    root: Path,
) -> tuple[dict[str, object], bytes, dict[str, bytes]]:
    if root.is_symlink() or not root.is_dir():
        raise ApptainerChannelCaptureRunError(
            "invocation_directory must be a real directory"
        )
    manifest_payload = _read_regular(root / "manifest.json", "invocation manifest")
    manifest = _mapping(manifest_payload, "invocation manifest")
    if (
        set(manifest) != _MANIFEST_FIELDS
        or manifest["schema_version"] != _MANIFEST_SCHEMA
        or manifest["evidence_schema_version"] != _EVIDENCE_SCHEMA
        or manifest["qualification_disposition"] != "qualified"
        or not isinstance(manifest["files"], list)
    ):
        raise ApptainerChannelCaptureRunError(
            "invocation manifest is not an admitted qualified source"
        )
    declared: dict[str, bytes] = {}
    total = 0
    for item in manifest["files"]:
        if not isinstance(item, dict) or set(item) != {
            "path",
            "sha256",
            "size_bytes",
        }:
            raise ApptainerChannelCaptureRunError(
                "invocation manifest contains an invalid entry"
            )
        name = item["path"]
        relative = PurePosixPath(name) if isinstance(name, str) else None
        if (
            relative is None
            or not name
            or relative.is_absolute()
            or ".." in relative.parts
            or relative.as_posix() != name
            or name in declared
        ):
            raise ApptainerChannelCaptureRunError(
                "invocation manifest contains an unsafe path"
            )
        payload = _read_regular(
            root.joinpath(*relative.parts), f"invocation artifact {name}"
        )
        total += len(payload)
        if total > _MAX_SOURCE_BYTES:
            raise ApptainerChannelCaptureRunError("invocation evidence is too large")
        if (
            item["size_bytes"] != len(payload)
            or item["sha256"] != hashlib.sha256(payload).hexdigest()
        ):
            raise ApptainerChannelCaptureRunError(
                f"invocation manifest disagrees with {name}"
            )
        declared[name] = payload
    actual: set[str] = set()
    for path in root.rglob("*"):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ApptainerChannelCaptureRunError(
                "invocation evidence contains a non-symlink requirement violation"
            )
        if stat.S_ISREG(metadata.st_mode):
            actual.add(path.relative_to(root).as_posix())
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ApptainerChannelCaptureRunError(
                "invocation evidence contains an unsupported entry"
            )
    if actual != set(declared) | {"manifest.json"}:
        raise ApptainerChannelCaptureRunError(
            "invocation manifest does not cover the complete directory"
        )
    required = {"invocation-plan.json", "candidate.json", "qualification.json"}
    if not required.issubset(declared):
        raise ApptainerChannelCaptureRunError(
            "invocation manifest omits required semantic sources"
        )
    return manifest, manifest_payload, declared


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _copy_sources(
    partial: Path,
    manifest_payload: bytes,
    invocation_payloads: dict[str, bytes],
    process_projection_payload: bytes,
) -> None:
    source = partial / "source" / "invocation"
    for relative, payload in sorted(invocation_payloads.items()):
        _write(source.joinpath(*PurePosixPath(relative).parts), payload)
    _write(source / "manifest.json", manifest_payload)
    _write(
        partial / "source" / "task-process-projection.json",
        process_projection_payload,
    )


def _replay_sources(
    invocation_directory: Path,
    process_projection_path: Path,
) -> tuple[ApptainerInvocationObservation, bytes, dict[str, bytes], bytes]:
    manifest, manifest_payload, invocation_payloads = (
        _verify_invocation_directory(Path(invocation_directory))
    )
    process_projection_payload = _read_regular(
        Path(process_projection_path), "task/process projection"
    )
    try:
        process_projection = decode_pilot_task_process_projection(
            process_projection_payload
        )
        projection = project_pilot_apptainer_invocation(
            manifest=manifest,
            manifest_sha256=hashlib.sha256(manifest_payload).hexdigest(),
            plan=_mapping(
                invocation_payloads["invocation-plan.json"], "invocation plan"
            ),
            plan_sha256=hashlib.sha256(
                invocation_payloads["invocation-plan.json"]
            ).hexdigest(),
            candidate=_mapping(
                invocation_payloads["candidate.json"], "invocation candidate"
            ),
            candidate_sha256=hashlib.sha256(
                invocation_payloads["candidate.json"]
            ).hexdigest(),
            qualification=_mapping(
                invocation_payloads["qualification.json"],
                "invocation qualification",
            ),
            qualification_sha256=hashlib.sha256(
                invocation_payloads["qualification.json"]
            ).hexdigest(),
            process_projection=process_projection,
            process_projection_sha256=hashlib.sha256(
                process_projection_payload
            ).hexdigest(),
        )
    except (
        PilotTaskProcessProjectionDecodeError,
        PilotApptainerInvocationProjectionError,
    ) as exc:
        raise ApptainerChannelCaptureRunError(
            "qualified invocation cannot be replayed against process evidence"
        ) from exc
    strength = {
        ProjectionIdentityStatus.VERIFIED_START: (
            ApptainerProcessIdentityStrength.VERIFIED_START
        ),
        ProjectionIdentityStatus.OBSERVED_BIRTH: (
            ApptainerProcessIdentityStrength.OBSERVED_BIRTH
        ),
    }.get(projection.process_identity_status)
    if strength is None:
        raise ApptainerChannelCaptureRunError(
            "invocation projection lacks a strong process identity"
        )
    try:
        worker_binding = ApptainerWorkerBindingKind(projection.binding_status)
    except ValueError as exc:
        raise ApptainerChannelCaptureRunError(
            "invocation projection has an unsupported worker binding"
        ) from exc
    return (
        ApptainerInvocationObservation(
            run_id=projection.run_id,
            cluster_name=projection.cluster_name,
            job_id=projection.job_id,
            step_id=projection.step_id,
            node_name=projection.node_name,
            invocation_ordinal=projection.invocation_ordinal,
            invocation_identity=projection.invocation_identity,
            sif_sha256=projection.sif_sha256,
            command_argv_sha256=projection.command_argv_sha256,
            witness_process_identity=projection.witness_process_identity,
            worker_process_identity=projection.worker_process_vertex_id,
            worker_task_identity=projection.worker_task_vertex_id,
            worker_exec_sequence=projection.worker_exec_sequence,
            worker_executable_path=projection.worker_executable_path,
            process_identity_strength=strength,
            worker_binding=worker_binding,
            source_invocation_manifest_sha256=(
                projection.source_invocation_manifest_sha256
            ),
            source_process_projection_sha256=(
                projection.source_process_projection_sha256
            ),
            source_evidence_schema=manifest["evidence_schema_version"],
            source_process_projection_schema=process_projection.schema_version,
        ),
        manifest_payload,
        invocation_payloads,
        process_projection_payload,
    )


def materialize_apptainer_channel_capture(
    *,
    invocation_directory: Path,
    process_projection_path: Path,
    destination: Path,
) -> ApptainerChannelCapture:
    """Replay admitted historical sources and atomically publish generic evidence."""

    final = Path(destination)
    partial = final.with_name(final.name + ".partial")
    if final.exists() or final.is_symlink():
        raise FileExistsError(final)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if final.parent.is_symlink() or not final.parent.is_dir():
        raise ApptainerChannelCaptureRunError(
            "destination parent must be a real directory"
        )
    (
        observation,
        manifest_payload,
        invocation_payloads,
        process_projection_payload,
    ) = _replay_sources(
        Path(invocation_directory), Path(process_projection_path)
    )
    outcome = SensorChannelOutcome(
        channel=SensorChannel.APPTAINER,
        disposition=SensorTerminalDisposition.COLLECTED,
        evidence_artifact_ids=APPTAINER_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=1,
        lost_records=0,
        reason_code=None,
    )
    observation_payload = encode_apptainer_invocation_observation(observation)
    outcome_payload = encode_sensor_channel_outcome(outcome)
    provenance_payload = _canonical(
        {
            "schema_version": APPTAINER_CHANNEL_CAPTURE_PROVENANCE_SCHEMA_V01,
            "adapter": {
                "identifier": APPTAINER_CHANNEL_ADAPTER_IDENTIFIER_V01,
                "version": APPTAINER_CHANNEL_ADAPTER_VERSION_V01,
            },
            "run_id": observation.run_id,
            "source_invocation_manifest_sha256": (
                observation.source_invocation_manifest_sha256
            ),
            "source_process_projection_sha256": (
                observation.source_process_projection_sha256
            ),
            "observation_sha256": hashlib.sha256(observation_payload).hexdigest(),
            "outcome_sha256": hashlib.sha256(outcome_payload).hexdigest(),
        }
    )
    try:
        partial.mkdir(mode=0o700)
        _copy_sources(
            partial,
            manifest_payload,
            invocation_payloads,
            process_projection_payload,
        )
        derived = {
            "apptainer-invocation.json": observation_payload,
            "channel-outcome.json": outcome_payload,
            "provenance.json": provenance_payload,
        }
        for name, payload in derived.items():
            _write(partial / name, payload)
        indexed = {
            path.relative_to(partial).as_posix(): path.read_bytes()
            for path in partial.rglob("*")
            if path.is_file()
        }
        manifest_payload_out = "".join(
            f"{hashlib.sha256(indexed[name]).hexdigest()}  {name}\n"
            for name in sorted(indexed)
        ).encode("ascii")
        _write(partial / "SHA256SUMS", manifest_payload_out)
        os.rename(partial, final)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return ApptainerChannelCapture(
        directory=final,
        observation=observation,
        outcome=outcome,
        manifest_sha256=hashlib.sha256(manifest_payload_out).hexdigest(),
    )


def _verify_package_manifest(root: Path) -> tuple[bytes, dict[str, bytes]]:
    manifest_payload = _read_regular(root / "SHA256SUMS", "checksum manifest")
    try:
        lines = manifest_payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise ApptainerChannelCaptureRunError(
            "checksum manifest is invalid"
        ) from exc
    declared: dict[str, bytes] = {}
    for line in lines:
        if len(line) < 67 or line[64:66] != "  ":
            raise ApptainerChannelCaptureRunError(
                "checksum manifest is invalid"
            )
        digest, name = line[:64], line[66:]
        relative = PurePosixPath(name)
        if (
            len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            or not name
            or relative.is_absolute()
            or ".." in relative.parts
            or relative.as_posix() != name
            or name in declared
            or name == "SHA256SUMS"
        ):
            raise ApptainerChannelCaptureRunError(
                "checksum manifest is invalid"
            )
        payload = _read_regular(root.joinpath(*relative.parts), f"package file {name}")
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ApptainerChannelCaptureRunError(
                f"checksum manifest disagrees with {name}"
            )
        declared[name] = payload
    actual: set[str] = set()
    for path in root.rglob("*"):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ApptainerChannelCaptureRunError(
                "capture package contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode) and path.name != "SHA256SUMS":
            actual.add(path.relative_to(root).as_posix())
        elif not stat.S_ISREG(metadata.st_mode) and not stat.S_ISDIR(metadata.st_mode):
            raise ApptainerChannelCaptureRunError(
                "capture package contains an unsupported entry"
            )
    if actual != set(declared):
        raise ApptainerChannelCaptureRunError(
            "checksum manifest does not cover the complete package"
        )
    required = {
        "apptainer-invocation.json",
        "channel-outcome.json",
        "provenance.json",
        "source/invocation/manifest.json",
        "source/task-process-projection.json",
    }
    if not required.issubset(declared):
        raise ApptainerChannelCaptureRunError(
            "checksum manifest omits required package files"
        )
    return manifest_payload, declared


def verify_apptainer_channel_capture(
    directory: Path,
) -> VerifiedApptainerChannelCapture:
    """Independently re-hash and semantically replay a migrated capture."""

    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ApptainerChannelCaptureRunError(
            "capture directory must be a real directory"
        )
    package_manifest, payloads = _verify_package_manifest(root)
    try:
        observation = decode_apptainer_invocation_observation(
            payloads["apptainer-invocation.json"]
        )
        outcome = decode_sensor_channel_outcome(payloads["channel-outcome.json"])
    except (
        ApptainerInvocationObservationDecodeError,
        SensorBundleDecodeError,
    ) as exc:
        raise ApptainerChannelCaptureRunError(
            "derived Apptainer channel artifacts are invalid"
        ) from exc
    replayed, _, _, _ = _replay_sources(
        root / "source" / "invocation",
        root / "source" / "task-process-projection.json",
    )
    if replayed != observation:
        raise ApptainerChannelCaptureRunError(
            "Apptainer observation does not match replayed sources"
        )
    expected_outcome = SensorChannelOutcome(
        channel=SensorChannel.APPTAINER,
        disposition=SensorTerminalDisposition.COLLECTED,
        evidence_artifact_ids=APPTAINER_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=1,
        lost_records=0,
        reason_code=None,
    )
    if outcome != expected_outcome:
        raise ApptainerChannelCaptureRunError(
            "Apptainer channel outcome disagrees with replayed evidence"
        )
    provenance = _mapping(payloads["provenance.json"], "capture provenance")
    expected_provenance = {
        "schema_version": APPTAINER_CHANNEL_CAPTURE_PROVENANCE_SCHEMA_V01,
        "adapter": {
            "identifier": APPTAINER_CHANNEL_ADAPTER_IDENTIFIER_V01,
            "version": APPTAINER_CHANNEL_ADAPTER_VERSION_V01,
        },
        "run_id": observation.run_id,
        "source_invocation_manifest_sha256": (
            observation.source_invocation_manifest_sha256
        ),
        "source_process_projection_sha256": (
            observation.source_process_projection_sha256
        ),
        "observation_sha256": hashlib.sha256(
            payloads["apptainer-invocation.json"]
        ).hexdigest(),
        "outcome_sha256": hashlib.sha256(
            payloads["channel-outcome.json"]
        ).hexdigest(),
    }
    if provenance != expected_provenance:
        raise ApptainerChannelCaptureRunError(
            "capture provenance disagrees with replayed evidence"
        )
    return VerifiedApptainerChannelCapture(
        directory=root,
        observation=observation,
        outcome=outcome,
        manifest_sha256=hashlib.sha256(package_manifest).hexdigest(),
    )
