"""Adapt a qualified filesystem binding into the common sensor-bundle contract."""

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
from .filesystem_channel_qualification_binding import (
    FILESYSTEM_CHANNEL_IMPLEMENTATION_SCHEMA_V02,
    FILESYSTEM_CHANNEL_PRODUCER_V01,
    FILESYSTEM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
    FILESYSTEM_CHANNEL_SCOPE_V01,
    FILESYSTEM_CHANNEL_VALIDATOR_SCHEMA_V01,
    FILESYSTEM_CHANNEL_VALIDATOR_V01,
    filesystem_channel_configuration_v01,
)
from .schemas.filesystem_sensor_qualification import (
    build_filesystem_qualification_matrix,
)
from .schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)
from .storage.jsonl_filesystem_sensor_records import (
    FILESYSTEM_SENSOR_JSONL_SCHEMA_V01,
)


FILESYSTEM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01 = (
    "filesystem-collector-stderr",
    "filesystem-jsonl",
    "filesystem-raw",
    "filesystem-terminal",
)
_PACKAGE_FILES = {
    "SHA256SUMS",
    "filesystem-channel-configuration.json",
    "filesystem-channel-implementation.json",
    "filesystem-channel-qualification.json",
    "filesystem-channel-qualification-source.json",
    "filesystem-channel-validator.json",
}
_IMPLEMENTATION_ROLES = {
    "abi-decoder",
    "bpf-object",
    "capture-finalizer",
    "capture-materializer",
    "collector",
    "jsonl-codec",
    "outcome-codec",
    "record-schema",
    "runtime-coordinator",
    "runtime-linux",
}
_VALIDATOR_ROLES = {
    "campaign-verifier",
    "cell-validator",
    "qualification-codec",
    "qualification-schema",
}
_HEXADECIMAL = frozenset("0123456789abcdef")


class FilesystemChannelBundleAdapterError(ValueError):
    """Raised when a filesystem qualification package cannot enter a bundle plan."""


@dataclass(frozen=True)
class QualifiedFilesystemChannel:
    plan: SensorChannelPlan
    materialization_source: ChannelMaterializationSource
    qualification_run_id: str


def _read(path: Path, field: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise FilesystemChannelBundleAdapterError(
            f"{field} must be a regular non-symlink file"
        )
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise FilesystemChannelBundleAdapterError(f"cannot read {field}") from exc
    if not payload:
        raise FilesystemChannelBundleAdapterError(f"{field} must not be empty")
    return payload


def _component_manifest(
    payload: bytes,
    *,
    schema_version: str,
    identifier: str,
    version: str,
    roles: set[str],
    field: str,
) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemChannelBundleAdapterError(f"{field} is invalid") from exc
    if (
        not isinstance(value, dict)
        or set(value) != {"schema_version", "identity", "components"}
        or value["schema_version"] != schema_version
        or value["identity"] != {"identifier": identifier, "version": version}
        or not isinstance(value["components"], list)
        or {item.get("role") for item in value["components"] if isinstance(item, dict)}
        != roles
        or any(
            not isinstance(item, dict)
            or set(item) != {"role", "sha256"}
            or not isinstance(item["sha256"], str)
            or len(item["sha256"]) != 64
            or any(character not in "0123456789abcdef" for character in item["sha256"])
            for item in value["components"]
        )
    ):
        raise FilesystemChannelBundleAdapterError(f"{field} is invalid")
    canonical = (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    if canonical != payload:
        raise FilesystemChannelBundleAdapterError(f"{field} is noncanonical")


def _digest(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in _HEXADECIMAL for character in value)
    )


def _qualification_source(payload: bytes, *, qualification_run_id: str) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemChannelBundleAdapterError(
            "filesystem qualification source is invalid"
        ) from exc
    fields = {
        "schema_version",
        "campaign_id",
        "node_name",
        "matrix_sha256",
        "campaign_manifest_sha256",
        "campaign_outcome_sha256",
        "cell_manifests",
    }
    expected_cell_ids = tuple(
        item.cell_id for item in build_filesystem_qualification_matrix()
    )
    manifests = value.get("cell_manifests") if isinstance(value, dict) else None
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or value["schema_version"]
        != FILESYSTEM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01
        or value["campaign_id"] != qualification_run_id
        or not isinstance(value["node_name"], str)
        or not value["node_name"]
        or not _digest(value["matrix_sha256"])
        or not _digest(value["campaign_manifest_sha256"])
        or not _digest(value["campaign_outcome_sha256"])
        or not isinstance(manifests, list)
        or tuple(
            item.get("cell_id") if isinstance(item, dict) else None
            for item in manifests
        )
        != expected_cell_ids
        or any(
            not isinstance(item, dict)
            or set(item) != {"cell_id", "sha256"}
            or not _digest(item["sha256"])
            for item in manifests
        )
    ):
        raise FilesystemChannelBundleAdapterError(
            "filesystem qualification source is invalid"
        )
    canonical = (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    if canonical != payload:
        raise FilesystemChannelBundleAdapterError(
            "filesystem qualification source is noncanonical"
        )


def load_qualified_filesystem_channel(*, binding_root: Path) -> QualifiedFilesystemChannel:
    """Load one exact qualified filesystem channel for bundle-plan composition."""

    root = Path(binding_root)
    if root.is_symlink() or not root.is_dir():
        raise FilesystemChannelBundleAdapterError(
            "binding_root must be a real directory"
        )
    observed = {path.name for path in root.iterdir()}
    if observed != _PACKAGE_FILES or any(
        path.is_symlink() or not path.is_file() for path in root.iterdir()
    ):
        raise FilesystemChannelBundleAdapterError(
            "binding package files are incomplete or unsafe"
        )
    configuration_path = root / "filesystem-channel-configuration.json"
    implementation_path = root / "filesystem-channel-implementation.json"
    qualification_path = root / "filesystem-channel-qualification.json"
    source_path = root / "filesystem-channel-qualification-source.json"
    validator_path = root / "filesystem-channel-validator.json"
    package_manifest_path = root / "SHA256SUMS"
    configuration_payload = _read(configuration_path, "filesystem configuration")
    implementation_payload = _read(implementation_path, "filesystem implementation")
    qualification_payload = _read(qualification_path, "filesystem qualification")
    source_payload = _read(source_path, "filesystem qualification source")
    validator_payload = _read(validator_path, "filesystem validator")
    package_manifest = _read(package_manifest_path, "filesystem package manifest")
    artifact_payloads = {
        "filesystem-channel-configuration.json": configuration_payload,
        "filesystem-channel-implementation.json": implementation_payload,
        "filesystem-channel-qualification.json": qualification_payload,
        "filesystem-channel-qualification-source.json": source_payload,
        "filesystem-channel-validator.json": validator_payload,
    }
    expected_manifest = "".join(
        f"{hashlib.sha256(artifact_payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(artifact_payloads)
    ).encode("ascii")
    if package_manifest != expected_manifest:
        raise FilesystemChannelBundleAdapterError(
            "filesystem package manifest disagrees"
        )
    if configuration_payload != filesystem_channel_configuration_v01():
        raise FilesystemChannelBundleAdapterError(
            "filesystem configuration is not the frozen v0.1 configuration"
        )
    _component_manifest(
        implementation_payload,
        schema_version=FILESYSTEM_CHANNEL_IMPLEMENTATION_SCHEMA_V02,
        identifier=FILESYSTEM_CHANNEL_PRODUCER_V01.identifier,
        version=FILESYSTEM_CHANNEL_PRODUCER_V01.version,
        roles=_IMPLEMENTATION_ROLES,
        field="filesystem implementation manifest",
    )
    _component_manifest(
        validator_payload,
        schema_version=FILESYSTEM_CHANNEL_VALIDATOR_SCHEMA_V01,
        identifier=FILESYSTEM_CHANNEL_VALIDATOR_V01.identifier,
        version=FILESYSTEM_CHANNEL_VALIDATOR_V01.version,
        roles=_VALIDATOR_ROLES,
        field="filesystem validator manifest",
    )
    try:
        binding = decode_channel_qualification_binding(qualification_payload)
    except CompatibilityManifestMaterializationError as exc:
        raise FilesystemChannelBundleAdapterError(
            "filesystem qualification binding is invalid"
        ) from exc
    _qualification_source(
        source_payload,
        qualification_run_id=binding.qualification_run_id,
    )
    expected = (
        SensorChannel.FILESYSTEM,
        FILESYSTEM_CHANNEL_PRODUCER_V01,
        hashlib.sha256(implementation_payload).hexdigest(),
        FILESYSTEM_SENSOR_JSONL_SCHEMA_V01,
        hashlib.sha256(configuration_payload).hexdigest(),
        FILESYSTEM_CHANNEL_SCOPE_V01,
        FILESYSTEM_CHANNEL_VALIDATOR_V01,
        hashlib.sha256(validator_payload).hexdigest(),
        hashlib.sha256(source_payload).hexdigest(),
        True,
        (),
    )
    observed_binding = (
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
    if observed_binding != expected:
        raise FilesystemChannelBundleAdapterError(
            "filesystem qualification binding disagrees with its source package"
        )
    return QualifiedFilesystemChannel(
        plan=SensorChannelPlan(
            channel=SensorChannel.FILESYSTEM,
            producer=binding.producer,
            configuration_sha256=binding.configuration_sha256,
            scope=binding.scope,
            collection_mode=SensorCollectionMode.EVENT_STREAM,
            applicability=SensorApplicability.ALWAYS,
            evidence_artifact_ids=FILESYSTEM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        ),
        materialization_source=ChannelMaterializationSource(
            channel=SensorChannel.FILESYSTEM,
            implementation_path=implementation_path,
            qualification_binding_path=qualification_path,
            qualification_validator_path=validator_path,
            qualification_source_path=source_path,
        ),
        qualification_run_id=binding.qualification_run_id,
    )
