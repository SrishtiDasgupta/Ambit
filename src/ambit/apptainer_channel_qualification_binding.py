"""Source-bound admission for the migrated production Apptainer channel."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .apptainer_channel_capture_run import (
    APPTAINER_CHANNEL_ADAPTER_IDENTIFIER_V01,
    APPTAINER_CHANNEL_ADAPTER_VERSION_V01,
    ApptainerChannelCaptureRunError,
    VerifiedApptainerChannelCapture,
    verify_apptainer_channel_capture,
)
from .compatibility_manifest_materializer import (
    ChannelQualificationBinding,
    encode_channel_qualification_binding,
)
from .schemas.apptainer_invocation import APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorChannel


APPTAINER_CHANNEL_CONFIGURATION_SCHEMA_V01 = (
    "ambit.apptainer-channel-configuration/v0.1"
)
APPTAINER_CHANNEL_IMPLEMENTATION_SCHEMA_V01 = (
    "ambit.apptainer-channel-implementation/v0.1"
)
APPTAINER_CHANNEL_VALIDATOR_SCHEMA_V01 = "ambit.apptainer-channel-validator/v0.1"
APPTAINER_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01 = (
    "ambit.apptainer-channel-qualification-source/v0.1"
)
APPTAINER_CHANNEL_PRODUCER_V01 = VersionedReference(
    APPTAINER_CHANNEL_ADAPTER_IDENTIFIER_V01,
    APPTAINER_CHANNEL_ADAPTER_VERSION_V01,
)
APPTAINER_CHANNEL_SCOPE_V01 = VersionedReference(
    "ambit-qualified-slurm-step-invocation", "0.1"
)
APPTAINER_CHANNEL_VALIDATOR_V01 = VersionedReference(
    "ambit-apptainer-channel-replay-validator", "0.1"
)


class ApptainerChannelQualificationBindingError(ValueError):
    """Raised when migrated evidence cannot bind the complete channel stack."""


@dataclass(frozen=True)
class ApptainerChannelImplementationSources:
    capture_materializer: Path
    observation_schema: Path
    observation_codec: Path
    projection_validator: Path
    projection_codec: Path
    outcome_codec: Path


@dataclass(frozen=True)
class ApptainerChannelBindingResult:
    configuration_path: Path
    implementation_path: Path
    validator_path: Path
    qualification_binding_path: Path
    source_evidence_path: Path
    package_manifest_path: Path
    binding: ChannelQualificationBinding
    capture: VerifiedApptainerChannelCapture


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


def _stable_file(path: Path, field: str) -> bytes:
    source = Path(path)
    if not source.is_absolute():
        raise ApptainerChannelQualificationBindingError(
            f"{field} must be an absolute path"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
    except OSError as exc:
        raise ApptainerChannelQualificationBindingError(
            f"{field} must be a readable non-empty regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise ApptainerChannelQualificationBindingError(
                f"{field} must be a readable non-empty regular file"
            )
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) or len(payload) != before.st_size:
        raise ApptainerChannelQualificationBindingError(
            f"{field} changed while it was read"
        )
    return payload


def _write_once(path: Path, payload: bytes) -> None:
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
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def apptainer_channel_configuration_v01() -> bytes:
    """Return the canonical qualified production configuration."""

    return _canonical(
        {
            "schema_version": APPTAINER_CHANNEL_CONFIGURATION_SCHEMA_V01,
            "identity_strengths": ["observed-birth", "verified-start"],
            "invocations_per_capture": 1,
            "scope": "qualified-slurm-step-invocation",
        }
    )


def _component_manifest(
    schema: str,
    identity: VersionedReference,
    components: dict[str, Path],
) -> bytes:
    return _canonical(
        {
            "schema_version": schema,
            "identity": {
                "identifier": identity.identifier,
                "version": identity.version,
            },
            "components": [
                {
                    "role": role,
                    "sha256": hashlib.sha256(_stable_file(path, role)).hexdigest(),
                }
                for role, path in sorted(components.items())
            ],
        }
    )


def materialize_apptainer_channel_qualification_binding(
    *,
    capture_root: Path,
    implementation: ApptainerChannelImplementationSources,
    destination: Path,
) -> ApptainerChannelBindingResult:
    """Replay one capture and atomically bind it to exact implementation bytes."""

    try:
        capture = verify_apptainer_channel_capture(capture_root)
    except ApptainerChannelCaptureRunError as exc:
        raise ApptainerChannelQualificationBindingError(
            "capture replay failed"
        ) from exc

    output = Path(destination)
    if not output.is_absolute():
        raise ApptainerChannelQualificationBindingError(
            "destination must be an absolute path"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ApptainerChannelQualificationBindingError(
            "destination parent must be a real directory"
        )

    components = {
        "capture-materializer": implementation.capture_materializer,
        "observation-codec": implementation.observation_codec,
        "observation-schema": implementation.observation_schema,
        "outcome-codec": implementation.outcome_codec,
        "projection-codec": implementation.projection_codec,
        "projection-validator": implementation.projection_validator,
    }
    configuration = apptainer_channel_configuration_v01()
    implementation_payload = _component_manifest(
        APPTAINER_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
        APPTAINER_CHANNEL_PRODUCER_V01,
        components,
    )
    validator_payload = _component_manifest(
        APPTAINER_CHANNEL_VALIDATOR_SCHEMA_V01,
        APPTAINER_CHANNEL_VALIDATOR_V01,
        components,
    )
    observation_payload = _stable_file(
        capture.directory / "apptainer-invocation.json",
        "verified capture observation",
    )
    source_payload = _canonical(
        {
            "schema_version": APPTAINER_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
            "qualification_run_id": capture.observation.run_id,
            "capture_manifest_sha256": capture.manifest_sha256,
            "invocation_manifest_sha256": (
                capture.observation.source_invocation_manifest_sha256
            ),
            "process_projection_sha256": (
                capture.observation.source_process_projection_sha256
            ),
            "observation_sha256": hashlib.sha256(observation_payload).hexdigest(),
        }
    )
    binding = ChannelQualificationBinding(
        channel=SensorChannel.APPTAINER,
        producer=APPTAINER_CHANNEL_PRODUCER_V01,
        implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
        raw_schema=APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01,
        configuration_sha256=hashlib.sha256(configuration).hexdigest(),
        scope=APPTAINER_CHANNEL_SCOPE_V01,
        qualification_run_id=capture.observation.run_id,
        validator=APPTAINER_CHANNEL_VALIDATOR_V01,
        validator_implementation_sha256=hashlib.sha256(
            validator_payload
        ).hexdigest(),
        source_evidence_sha256=hashlib.sha256(source_payload).hexdigest(),
        qualified=True,
        failure_codes=(),
    )
    files = {
        "apptainer-channel-configuration.json": configuration,
        "apptainer-channel-implementation.json": implementation_payload,
        "apptainer-channel-qualification-source.json": source_payload,
        "apptainer-channel-qualification.json": (
            encode_channel_qualification_binding(binding)
        ),
        "apptainer-channel-validator.json": validator_payload,
    }
    manifest_payload = "".join(
        f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n"
        for name in sorted(files)
    ).encode("ascii")

    staging = Path(
        tempfile.mkdtemp(
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".partial",
        )
    )
    try:
        os.chmod(staging, 0o700)
        for name, payload in files.items():
            _write_once(staging / name, payload)
        _write_once(staging / "SHA256SUMS", manifest_payload)
        os.rename(staging, output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return ApptainerChannelBindingResult(
        configuration_path=output / "apptainer-channel-configuration.json",
        implementation_path=output / "apptainer-channel-implementation.json",
        validator_path=output / "apptainer-channel-validator.json",
        qualification_binding_path=output / "apptainer-channel-qualification.json",
        source_evidence_path=(
            output / "apptainer-channel-qualification-source.json"
        ),
        package_manifest_path=output / "SHA256SUMS",
        binding=binding,
        capture=capture,
    )
