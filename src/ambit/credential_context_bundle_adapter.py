"""Adapt a qualified credential-context package into the common bundle contract."""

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
from .credential_context_channel import (
    CREDENTIAL_CONTEXT_PRODUCER_V01,
    CREDENTIAL_CONTEXT_SCOPE_V01,
    credential_context_channel_plan,
)
from .credential_context_qualification_binding import (
    CREDENTIAL_CONTEXT_IMPLEMENTATION_SCHEMA_V01,
    CREDENTIAL_CONTEXT_QUALIFICATION_SOURCE_SCHEMA_V01,
    CREDENTIAL_CONTEXT_VALIDATOR_SCHEMA_V01,
    CREDENTIAL_CONTEXT_VALIDATOR_V01,
    credential_context_channel_configuration_v01,
)
from .schemas.credential_context import CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01
from .schemas.sensor_bundle import SensorChannel, SensorChannelPlan


_PACKAGE_FILES = {
    "SHA256SUMS",
    "credential-channel-configuration.json",
    "credential-channel-implementation.json",
    "credential-channel-qualification-source.json",
    "credential-channel-qualification.json",
    "credential-channel-validator.json",
}
_IMPLEMENTATION_ROLES = {
    "capture-materializer",
    "classification-codec",
    "classification-schema",
    "linux-capture",
    "outcome-codec",
    "outcome-mapper",
    "snapshot-codec",
    "snapshot-schema",
}
_VALIDATOR_ROLES = {"campaign-verifier", "preservation-verifier"}
_SOURCE_FIELDS = {
    "schema_version",
    "qualification_run_id",
    "cluster_name",
    "node_name",
    "classification_manifest_sha256",
    "campaign_manifest_sha256",
    "preservation_archive_sha256",
    "preservation_source_manifest_sha256",
    "preservation_manifest_sha256",
    "present_annotations",
    "empty_annotations",
    "values_recorded",
}
_HEX = frozenset("0123456789abcdef")


class CredentialContextBundleAdapterError(ValueError):
    """Raised when a credential qualification package cannot enter a bundle."""


@dataclass(frozen=True)
class QualifiedCredentialContextChannel:
    plan: SensorChannelPlan
    materialization_source: ChannelMaterializationSource
    qualification_run_id: str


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
        raise CredentialContextBundleAdapterError(
            f"{field} must be a regular non-symlink file"
        )
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise CredentialContextBundleAdapterError(f"cannot read {field}") from exc
    if not payload:
        raise CredentialContextBundleAdapterError(f"{field} must not be empty")
    return payload


def _decode_canonical(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CredentialContextBundleAdapterError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise CredentialContextBundleAdapterError(f"{field} is invalid")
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
        raise CredentialContextBundleAdapterError(f"{field} is invalid")


def _source(payload: bytes, qualification_run_id: str) -> dict[str, object]:
    value = _decode_canonical(payload, "credential qualification source")
    if (
        set(value) != _SOURCE_FIELDS
        or value["schema_version"]
        != CREDENTIAL_CONTEXT_QUALIFICATION_SOURCE_SCHEMA_V01
        or value["qualification_run_id"] != qualification_run_id
        or value["cluster_name"] != "white-lion"
        or value["node_name"] != "white-lion-node3"
        or value["present_annotations"] != 1
        or value["empty_annotations"] != 0
        or value["values_recorded"] is not False
        or any(
            not _digest(value[name])
            for name in (
                "classification_manifest_sha256",
                "campaign_manifest_sha256",
                "preservation_archive_sha256",
                "preservation_source_manifest_sha256",
                "preservation_manifest_sha256",
            )
        )
        or value["campaign_manifest_sha256"]
        != value["preservation_source_manifest_sha256"]
    ):
        raise CredentialContextBundleAdapterError(
            "credential qualification source is invalid"
        )
    return value


def load_qualified_credential_context_channel(
    *, binding_root: Path
) -> QualifiedCredentialContextChannel:
    """Load and cross-check one exact credential-context admission package."""

    root = Path(binding_root)
    if root.is_symlink() or not root.is_dir():
        raise CredentialContextBundleAdapterError(
            "binding_root must be a real directory"
        )
    entries = tuple(root.iterdir())
    if {path.name for path in entries} != _PACKAGE_FILES or any(
        path.is_symlink() or not path.is_file() for path in entries
    ):
        raise CredentialContextBundleAdapterError(
            "credential binding package files are incomplete or unsafe"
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
    if _read(root / "SHA256SUMS", "credential package manifest") != expected_manifest:
        raise CredentialContextBundleAdapterError(
            "credential package manifest disagrees"
        )
    configuration = payloads["credential-channel-configuration.json"]
    implementation = payloads["credential-channel-implementation.json"]
    qualification = payloads["credential-channel-qualification.json"]
    source = payloads["credential-channel-qualification-source.json"]
    validator = payloads["credential-channel-validator.json"]
    try:
        binding = decode_channel_qualification_binding(qualification)
    except CompatibilityManifestMaterializationError as exc:
        raise CredentialContextBundleAdapterError(
            "credential qualification binding is invalid"
        ) from exc
    source_value = _source(source, binding.qualification_run_id)
    expected_configuration = credential_context_channel_configuration_v01(
        str(source_value["classification_manifest_sha256"])
    )
    if configuration != expected_configuration:
        raise CredentialContextBundleAdapterError(
            "credential configuration is not the qualified configuration"
        )
    _component_manifest(
        implementation,
        schema=CREDENTIAL_CONTEXT_IMPLEMENTATION_SCHEMA_V01,
        identifier=CREDENTIAL_CONTEXT_PRODUCER_V01.identifier,
        version=CREDENTIAL_CONTEXT_PRODUCER_V01.version,
        roles=_IMPLEMENTATION_ROLES,
        field="credential implementation manifest",
    )
    _component_manifest(
        validator,
        schema=CREDENTIAL_CONTEXT_VALIDATOR_SCHEMA_V01,
        identifier=CREDENTIAL_CONTEXT_VALIDATOR_V01.identifier,
        version=CREDENTIAL_CONTEXT_VALIDATOR_V01.version,
        roles=_VALIDATOR_ROLES,
        field="credential validator manifest",
    )
    expected = (
        SensorChannel.CREDENTIAL_CONTEXT,
        CREDENTIAL_CONTEXT_PRODUCER_V01,
        hashlib.sha256(implementation).hexdigest(),
        CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01,
        hashlib.sha256(configuration).hexdigest(),
        CREDENTIAL_CONTEXT_SCOPE_V01,
        CREDENTIAL_CONTEXT_VALIDATOR_V01,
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
        raise CredentialContextBundleAdapterError(
            "credential qualification binding disagrees with its source package"
        )
    return QualifiedCredentialContextChannel(
        plan=credential_context_channel_plan(binding.configuration_sha256),
        materialization_source=ChannelMaterializationSource(
            channel=SensorChannel.CREDENTIAL_CONTEXT,
            implementation_path=root / "credential-channel-implementation.json",
            qualification_binding_path=root / "credential-channel-qualification.json",
            qualification_validator_path=root / "credential-channel-validator.json",
            qualification_source_path=(
                root / "credential-channel-qualification-source.json"
            ),
        ),
        qualification_run_id=binding.qualification_run_id,
    )
