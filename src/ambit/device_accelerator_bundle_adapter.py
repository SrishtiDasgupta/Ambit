"""Adapt one qualified accelerator package into the common bundle contract."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .compatibility_manifest_materializer import (
    ChannelMaterializationSource,
    CompatibilityManifestMaterializationError,
    decode_channel_qualification_binding,
)
from .device_accelerator_applicability import (
    DEVICE_ACCELERATOR_PRODUCER_V01,
    DEVICE_ACCELERATOR_SCOPE_V01,
    device_accelerator_channel_plan,
)
from .device_accelerator_qualification_binding import (
    DEVICE_ACCELERATOR_CONFIGURATION_SCHEMA_V01,
    DEVICE_ACCELERATOR_IMPLEMENTATION_SCHEMA_V01,
    DEVICE_ACCELERATOR_QUALIFICATION_SOURCE_SCHEMA_V01,
    DEVICE_ACCELERATOR_VALIDATOR_SCHEMA_V01,
    DEVICE_ACCELERATOR_VALIDATOR_V01,
    device_accelerator_channel_configuration_v01,
)
from .schemas.device_accelerator import DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02
from .schemas.sensor_bundle import SensorChannel, SensorChannelPlan


_PACKAGE_FILES = {
    "SHA256SUMS",
    "device-channel-configuration.json",
    "device-channel-implementation.json",
    "device-channel-qualification-source.json",
    "device-channel-qualification.json",
    "device-channel-validator.json",
}
_IMPLEMENTATION_ROLES = {
    "applicability-reconciler",
    "capture-materializer",
    "linux-observer",
    "outcome-codec",
    "snapshot-codec",
    "snapshot-schema",
}
_VALIDATOR_ROLES = {"preservation-verifier", "qualification-verifier"}
_SOURCE_FIELDS = {
    "schema_version",
    "qualification_run_id",
    "qualification_package_id",
    "cell_id",
    "profile",
    "cluster_name",
    "node_name",
    "job_id",
    "source_capture_manifest_sha256",
    "snapshot_sha256",
    "outcome_sha256",
    "qualification_manifest_sha256",
    "preservation_archive_sha256",
    "preservation_source_manifest_sha256",
    "preservation_manifest_sha256",
    "use_claimed",
}
_HEX = frozenset("0123456789abcdef")


class DeviceAcceleratorBundleAdapterError(ValueError):
    """Raised when device qualification cannot enter a common bundle."""


@dataclass(frozen=True)
class QualifiedDeviceAcceleratorChannel:
    plan: SensorChannelPlan
    materialization_source: ChannelMaterializationSource
    qualification_run_id: str
    qualification_profile: str


def _digest(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in _HEX for character in value)
    )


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


def _read(path: Path, field: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise DeviceAcceleratorBundleAdapterError(
            f"{field} must be a regular non-symlink file"
        )
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise DeviceAcceleratorBundleAdapterError(f"cannot read {field}") from exc
    if not payload:
        raise DeviceAcceleratorBundleAdapterError(f"{field} must not be empty")
    return payload


def _decode_canonical(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DeviceAcceleratorBundleAdapterError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise DeviceAcceleratorBundleAdapterError(f"{field} is invalid")
    return value


def _component_manifest(
    payload: bytes,
    *,
    schema: str,
    identifier: str,
    version: str,
    roles: set[str],
    field: str,
) -> None:
    value = _decode_canonical(payload, field)
    components = value.get("components")
    if (
        set(value) != {"schema_version", "identity", "components"}
        or value["schema_version"] != schema
        or value["identity"] != {"identifier": identifier, "version": version}
        or not isinstance(components, list)
        or len(components) != len(roles)
        or {item.get("role") for item in components if isinstance(item, dict)}
        != roles
        or any(
            not isinstance(item, dict)
            or set(item) != {"role", "sha256"}
            or not _digest(item["sha256"])
            for item in components
        )
    ):
        raise DeviceAcceleratorBundleAdapterError(f"{field} is invalid")


def _source(payload: bytes, qualification_run_id: str) -> dict[str, object]:
    value = _decode_canonical(payload, "device qualification source")
    if (
        set(value) != _SOURCE_FIELDS
        or value["schema_version"]
        != DEVICE_ACCELERATOR_QUALIFICATION_SOURCE_SCHEMA_V01
        or value["qualification_run_id"] != qualification_run_id
        or value["cluster_name"] != "white-lion"
        or not isinstance(value["node_name"], str)
        or not value["node_name"].startswith("white-lion-node")
        or isinstance(value["job_id"], bool)
        or not isinstance(value["job_id"], int)
        or value["job_id"] < 1
        or value["profile"]
        not in {"cpu-not-applicable", "gpu-allocated-visible"}
        or value["use_claimed"] is not False
        or any(
            not _digest(value[name])
            for name in (
                "source_capture_manifest_sha256",
                "snapshot_sha256",
                "outcome_sha256",
                "qualification_manifest_sha256",
                "preservation_archive_sha256",
                "preservation_source_manifest_sha256",
                "preservation_manifest_sha256",
            )
        )
        or value["qualification_manifest_sha256"]
        != value["preservation_source_manifest_sha256"]
    ):
        raise DeviceAcceleratorBundleAdapterError(
            "device qualification source is invalid"
        )
    return value


def load_qualified_device_accelerator_channel(
    *, binding_root: Path
) -> QualifiedDeviceAcceleratorChannel:
    """Load and cross-check one exact device-accelerator admission package."""

    root = Path(binding_root)
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorBundleAdapterError(
            "binding_root must be a real directory"
        )
    entries = tuple(root.iterdir())
    if {path.name for path in entries} != _PACKAGE_FILES or any(
        path.is_symlink() or not path.is_file() for path in entries
    ):
        raise DeviceAcceleratorBundleAdapterError(
            "device binding package files are incomplete or unsafe"
        )
    payloads = {
        name: _read(root / name, name)
        for name in _PACKAGE_FILES
        if name != "SHA256SUMS"
    }
    expected_manifest = "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(payloads)
    ).encode("ascii")
    if _read(root / "SHA256SUMS", "device package manifest") != expected_manifest:
        raise DeviceAcceleratorBundleAdapterError(
            "device package manifest disagrees"
        )
    configuration = payloads["device-channel-configuration.json"]
    implementation = payloads["device-channel-implementation.json"]
    qualification = payloads["device-channel-qualification.json"]
    source = payloads["device-channel-qualification-source.json"]
    validator = payloads["device-channel-validator.json"]
    try:
        binding = decode_channel_qualification_binding(qualification)
    except CompatibilityManifestMaterializationError as exc:
        raise DeviceAcceleratorBundleAdapterError(
            "device qualification binding is invalid"
        ) from exc
    source_value = _source(source, binding.qualification_run_id)
    if configuration != device_accelerator_channel_configuration_v01():
        raise DeviceAcceleratorBundleAdapterError(
            "device configuration is not the qualified configuration"
        )
    _component_manifest(
        implementation,
        schema=DEVICE_ACCELERATOR_IMPLEMENTATION_SCHEMA_V01,
        identifier=DEVICE_ACCELERATOR_PRODUCER_V01.identifier,
        version=DEVICE_ACCELERATOR_PRODUCER_V01.version,
        roles=_IMPLEMENTATION_ROLES,
        field="device implementation manifest",
    )
    _component_manifest(
        validator,
        schema=DEVICE_ACCELERATOR_VALIDATOR_SCHEMA_V01,
        identifier=DEVICE_ACCELERATOR_VALIDATOR_V01.identifier,
        version=DEVICE_ACCELERATOR_VALIDATOR_V01.version,
        roles=_VALIDATOR_ROLES,
        field="device validator manifest",
    )
    expected = (
        SensorChannel.DEVICE_ACCELERATOR,
        DEVICE_ACCELERATOR_PRODUCER_V01,
        hashlib.sha256(implementation).hexdigest(),
        DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02,
        hashlib.sha256(configuration).hexdigest(),
        DEVICE_ACCELERATOR_SCOPE_V01,
        DEVICE_ACCELERATOR_VALIDATOR_V01,
        hashlib.sha256(validator).hexdigest(),
        hashlib.sha256(source).hexdigest(),
        True,
        (),
    )
    observed = (
        binding.channel,
        binding.producer,
        binding.implementation_sha256,
        binding.raw_schema,
        binding.configuration_sha256,
        binding.scope,
        binding.validator,
        binding.validator_implementation_sha256,
        binding.source_evidence_sha256,
        binding.qualified,
        binding.failure_codes,
    )
    if observed != expected:
        raise DeviceAcceleratorBundleAdapterError(
            "device qualification binding disagrees with its source package"
        )
    return QualifiedDeviceAcceleratorChannel(
        plan=device_accelerator_channel_plan(binding.configuration_sha256),
        materialization_source=ChannelMaterializationSource(
            channel=SensorChannel.DEVICE_ACCELERATOR,
            implementation_path=root / "device-channel-implementation.json",
            qualification_binding_path=root / "device-channel-qualification.json",
            qualification_validator_path=root / "device-channel-validator.json",
            qualification_source_path=(
                root / "device-channel-qualification-source.json"
            ),
        ),
        qualification_run_id=binding.qualification_run_id,
        qualification_profile=str(source_value["profile"]),
    )
