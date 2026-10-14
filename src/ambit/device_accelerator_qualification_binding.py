"""Source-bound admission for the qualified device-accelerator channel."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .compatibility_manifest_materializer import (
    ChannelQualificationBinding,
    encode_channel_qualification_binding,
)
from .device_accelerator_applicability import (
    DEVICE_ACCELERATOR_PRODUCER_V01,
    DEVICE_ACCELERATOR_SCOPE_V01,
)
from .device_accelerator_qualification import (
    DeviceAcceleratorQualificationError,
    DeviceAcceleratorQualificationPackage,
    verify_device_accelerator_qualification,
)
from .production_evidence_preservation import (
    ProductionEvidencePreservationError,
    VerifiedProductionEvidencePreservation,
    verify_production_evidence_preservation,
)
from .schemas.device_accelerator import DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorChannel


DEVICE_ACCELERATOR_CONFIGURATION_SCHEMA_V01 = (
    "ambit.device-accelerator-channel-configuration/v0.1"
)
DEVICE_ACCELERATOR_IMPLEMENTATION_SCHEMA_V01 = (
    "ambit.device-accelerator-channel-implementation/v0.1"
)
DEVICE_ACCELERATOR_VALIDATOR_SCHEMA_V01 = (
    "ambit.device-accelerator-channel-validator/v0.1"
)
DEVICE_ACCELERATOR_QUALIFICATION_SOURCE_SCHEMA_V01 = (
    "ambit.device-accelerator-channel-qualification-source/v0.1"
)
DEVICE_ACCELERATOR_VALIDATOR_V01 = VersionedReference(
    "ambit-device-accelerator-qualification-validator", "0.1"
)
DEVICE_ACCELERATOR_PRESERVATION_KIND_V01 = "device-accelerator-qualification"

_IMPLEMENTATION_ROLES = (
    "applicability-reconciler",
    "capture-materializer",
    "linux-observer",
    "outcome-codec",
    "snapshot-codec",
    "snapshot-schema",
)
_VALIDATOR_ROLES = ("preservation-verifier", "qualification-verifier")


class DeviceAcceleratorQualificationBindingError(ValueError):
    """Raised when device evidence cannot admit an exact implementation."""


@dataclass(frozen=True)
class DeviceAcceleratorImplementationSources:
    applicability_reconciler: Path
    capture_materializer: Path
    linux_observer: Path
    outcome_codec: Path
    snapshot_codec: Path
    snapshot_schema: Path


@dataclass(frozen=True)
class DeviceAcceleratorValidatorSources:
    qualification_verifier: Path
    preservation_verifier: Path


@dataclass(frozen=True)
class DeviceAcceleratorBindingResult:
    directory: Path
    binding: ChannelQualificationBinding
    qualification: DeviceAcceleratorQualificationPackage
    preservation: VerifiedProductionEvidencePreservation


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
        raise DeviceAcceleratorQualificationBindingError(
            f"{field} must be an absolute path"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise DeviceAcceleratorQualificationBindingError(
            f"{field} must be a readable non-empty regular file"
        ) from exc
    finally:
        if "descriptor" in locals():
            os.close(descriptor)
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
        raise DeviceAcceleratorQualificationBindingError(
            f"{field} changed while read"
        )
    return payload


def _write(path: Path, payload: bytes) -> None:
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


def device_accelerator_channel_configuration_v01() -> bytes:
    """Return the exact allocation/visibility reconciliation configuration."""

    return _canonical(
        {
            "schema_version": DEVICE_ACCELERATOR_CONFIGURATION_SCHEMA_V01,
            "allocation_source": "scontrol-json-running-job",
            "visibility_source": "linux-character-device-major-minor",
            "scope_match": "exact-slurm-job-cgroup-v2",
            "use_claimed": False,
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
                    "sha256": hashlib.sha256(
                        _stable_file(components[role], role)
                    ).hexdigest(),
                }
                for role in sorted(components)
            ],
        }
    )


def materialize_device_accelerator_qualification_binding(
    *,
    qualification_root: Path,
    preservation_root: Path,
    implementation: DeviceAcceleratorImplementationSources,
    validator: DeviceAcceleratorValidatorSources,
    destination: Path,
) -> DeviceAcceleratorBindingResult:
    """Replay, preservation-bind, and atomically admit one device profile."""

    qualification_path = Path(qualification_root)
    output = Path(destination)
    if not qualification_path.is_absolute():
        raise DeviceAcceleratorQualificationBindingError(
            "qualification_root must be absolute"
        )
    try:
        qualification = verify_device_accelerator_qualification(
            qualification_path
        )
        preservation = verify_production_evidence_preservation(
            Path(preservation_root),
            DEVICE_ACCELERATOR_PRESERVATION_KIND_V01,
            qualification_path.name,
        )
    except (
        DeviceAcceleratorQualificationError,
        ProductionEvidencePreservationError,
        OSError,
        ValueError,
    ) as exc:
        raise DeviceAcceleratorQualificationBindingError(
            "device qualification or preservation replay failed"
        ) from exc
    result = qualification.qualification
    snapshot = qualification.capture.snapshot
    source_manifest_sha256 = hashlib.sha256(
        _stable_file(
            qualification_path / "SHA256SUMS.root",
            "qualification manifest",
        )
    ).hexdigest()
    if (
        result.disposition != "pass"
        or result.failures
        or preservation.source_manifest_sha256 != source_manifest_sha256
        or preservation.node_name != snapshot.node_name
    ):
        raise DeviceAcceleratorQualificationBindingError(
            "live device qualification disagrees with preservation"
        )
    if not output.is_absolute():
        raise DeviceAcceleratorQualificationBindingError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise DeviceAcceleratorQualificationBindingError(
            "destination parent must be a real directory"
        )
    implementation_components = {
        "applicability-reconciler": implementation.applicability_reconciler,
        "capture-materializer": implementation.capture_materializer,
        "linux-observer": implementation.linux_observer,
        "outcome-codec": implementation.outcome_codec,
        "snapshot-codec": implementation.snapshot_codec,
        "snapshot-schema": implementation.snapshot_schema,
    }
    validator_components = {
        "preservation-verifier": validator.preservation_verifier,
        "qualification-verifier": validator.qualification_verifier,
    }
    assert tuple(sorted(implementation_components)) == _IMPLEMENTATION_ROLES
    assert tuple(sorted(validator_components)) == _VALIDATOR_ROLES
    configuration_payload = device_accelerator_channel_configuration_v01()
    implementation_payload = _component_manifest(
        DEVICE_ACCELERATOR_IMPLEMENTATION_SCHEMA_V01,
        DEVICE_ACCELERATOR_PRODUCER_V01,
        implementation_components,
    )
    validator_payload = _component_manifest(
        DEVICE_ACCELERATOR_VALIDATOR_SCHEMA_V01,
        DEVICE_ACCELERATOR_VALIDATOR_V01,
        validator_components,
    )
    source_payload = _canonical(
        {
            "schema_version": DEVICE_ACCELERATOR_QUALIFICATION_SOURCE_SCHEMA_V01,
            "qualification_run_id": result.run_id,
            "qualification_package_id": qualification_path.name,
            "cell_id": result.cell_id,
            "profile": result.profile.value,
            "cluster_name": snapshot.cluster_name,
            "node_name": snapshot.node_name,
            "job_id": snapshot.job_id,
            "source_capture_manifest_sha256": (
                result.source_capture_manifest_sha256
            ),
            "snapshot_sha256": result.snapshot_sha256,
            "outcome_sha256": result.outcome_sha256,
            "qualification_manifest_sha256": source_manifest_sha256,
            "preservation_archive_sha256": preservation.archive_sha256,
            "preservation_source_manifest_sha256": (
                preservation.source_manifest_sha256
            ),
            "preservation_manifest_sha256": (
                preservation.preservation_manifest_sha256
            ),
            "use_claimed": False,
        }
    )
    binding = ChannelQualificationBinding(
        channel=SensorChannel.DEVICE_ACCELERATOR,
        producer=DEVICE_ACCELERATOR_PRODUCER_V01,
        implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
        raw_schema=DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02,
        configuration_sha256=hashlib.sha256(configuration_payload).hexdigest(),
        scope=DEVICE_ACCELERATOR_SCOPE_V01,
        qualification_run_id=result.run_id,
        validator=DEVICE_ACCELERATOR_VALIDATOR_V01,
        validator_implementation_sha256=hashlib.sha256(
            validator_payload
        ).hexdigest(),
        source_evidence_sha256=hashlib.sha256(source_payload).hexdigest(),
        qualified=True,
        failure_codes=(),
    )
    payloads = {
        "device-channel-configuration.json": configuration_payload,
        "device-channel-implementation.json": implementation_payload,
        "device-channel-qualification-source.json": source_payload,
        "device-channel-qualification.json": (
            encode_channel_qualification_binding(binding)
        ),
        "device-channel-validator.json": validator_payload,
    }
    manifest_payload = "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(payloads)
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
        for name, payload in payloads.items():
            _write(staging / name, payload)
        _write(staging / "SHA256SUMS", manifest_payload)
        os.rename(staging, output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return DeviceAcceleratorBindingResult(
        output,
        binding,
        qualification,
        preservation,
    )
