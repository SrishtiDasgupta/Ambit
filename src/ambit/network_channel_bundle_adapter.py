"""Adapt a qualified production network binding into the common bundle contract."""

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
from .network_channel_capture_run import NETWORK_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01
from .network_channel_qualification_binding import (
    NETWORK_CHANNEL_CONFIGURATION_SCHEMA_V01,
    NETWORK_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
    NETWORK_CHANNEL_PRODUCER_V01,
    NETWORK_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
    NETWORK_CHANNEL_SCOPE_V01,
    NETWORK_CHANNEL_VALIDATOR_SCHEMA_V01,
    NETWORK_CHANNEL_VALIDATOR_V01,
    network_channel_configuration_v01,
)
from .schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)
from .storage.jsonl_network_sensor_records import NETWORK_SENSOR_JSONL_SCHEMA_V02


_PACKAGE_FILES = {
    "SHA256SUMS",
    "network-channel-configuration.json",
    "network-channel-implementation.json",
    "network-channel-qualification.json",
    "network-channel-qualification-source.json",
    "network-channel-validator.json",
}
_IMPLEMENTATION_ROLES = {
    "capture-finalizer",
    "capture-materializer",
    "connect-bpf",
    "connect-collector",
    "dns-bpf",
    "dns-collector",
    "dns-decoder",
    "dns-projector",
    "jsonl-codec",
    "lifecycle-bpf",
    "lifecycle-collector",
    "outcome-codec",
    "record-schema",
    "runtime-coordinator",
    "runtime-linux",
    "socket-decoder",
}
_VALIDATOR_ROLES = {
    "lifecycle-campaign-verifier",
    "lifecycle-semantics",
    "preservation-verifier",
    "qualification-semantics",
    "qualification-verifier",
}
_HEX = frozenset("0123456789abcdef")


class NetworkChannelBundleAdapterError(ValueError):
    """Raised when a network qualification package cannot enter a bundle."""


@dataclass(frozen=True)
class QualifiedNetworkChannel:
    plan: SensorChannelPlan
    materialization_source: ChannelMaterializationSource
    qualification_run_id: str


def _digest(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in _HEX for character in value)
    )


def _read(path: Path, field: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise NetworkChannelBundleAdapterError(
            f"{field} must be a regular non-symlink file"
        )
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise NetworkChannelBundleAdapterError(f"cannot read {field}") from exc
    if not payload:
        raise NetworkChannelBundleAdapterError(f"{field} must not be empty")
    return payload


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
    ).encode()


def _component_manifest(
    payload: bytes,
    *,
    schema: str,
    identifier: str,
    version: str,
    roles: set[str],
    field: str,
) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelBundleAdapterError(f"{field} is invalid") from exc
    components = value.get("components") if isinstance(value, dict) else None
    if (
        not isinstance(value, dict)
        or set(value) != {"schema_version", "identity", "components"}
        or value["schema_version"] != schema
        or value["identity"] != {"identifier": identifier, "version": version}
        or not isinstance(components, list)
        or {item.get("role") for item in components if isinstance(item, dict)} != roles
        or any(
            not isinstance(item, dict)
            or set(item) != {"role", "sha256"}
            or not _digest(item["sha256"])
            for item in components
        )
        or _canonical(value) != payload
    ):
        raise NetworkChannelBundleAdapterError(f"{field} is invalid")


def _qualification_source(payload: bytes, run_id: str) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelBundleAdapterError(
            "network qualification source is invalid"
        ) from exc
    if not isinstance(value, dict) or set(value) != {
        "schema_version",
        "clean",
        "lifecycle",
        "preservation",
    }:
        raise NetworkChannelBundleAdapterError("network qualification source is invalid")
    clean = value["clean"]
    lifecycle = value["lifecycle"]
    preservation = value["preservation"]
    if (
        value["schema_version"] != NETWORK_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01
        or not isinstance(clean, dict)
        or set(clean)
        != {
            "run_id",
            "events",
            "manifest_sha256",
            "outer_manifest_sha256",
            "qualification_result_sha256",
            "build_provenance_sha256",
            "runtime_source_manifest_sha256",
        }
        or clean["run_id"] != run_id
        or isinstance(clean["events"], bool)
        or not isinstance(clean["events"], int)
        or clean["events"] < 1
        or any(not _digest(clean[name]) for name in set(clean) - {"run_id", "events"})
        or not isinstance(lifecycle, dict)
        or set(lifecycle)
        != {"run_id", "node_name", "scenarios", "manifest_sha256", "provenance_sha256"}
        or not isinstance(lifecycle["run_id"], str)
        or not lifecycle["run_id"]
        or not isinstance(lifecycle["node_name"], str)
        or not lifecycle["node_name"]
        or lifecycle["scenarios"] != 4
        or not _digest(lifecycle["manifest_sha256"])
        or not _digest(lifecycle["provenance_sha256"])
        or not isinstance(preservation, dict)
        or set(preservation) != {"clean", "lifecycle"}
    ):
        raise NetworkChannelBundleAdapterError("network qualification source is invalid")
    for kind in ("clean", "lifecycle"):
        item = preservation[kind]
        if (
            not isinstance(item, dict)
            or set(item)
            != {
                "archive_sha256",
                "source_manifest_sha256",
                "manifest_sha256",
                "archived_files",
            }
            or any(not _digest(item[name]) for name in set(item) - {"archived_files"})
            or isinstance(item["archived_files"], bool)
            or not isinstance(item["archived_files"], int)
            or item["archived_files"] < 1
        ):
            raise NetworkChannelBundleAdapterError(
                "network qualification source is invalid"
            )
    if _canonical(value) != payload:
        raise NetworkChannelBundleAdapterError(
            "network qualification source is noncanonical"
        )


def load_qualified_network_channel(*, binding_root: Path) -> QualifiedNetworkChannel:
    """Load one exact source-bound network channel for bundle-plan composition."""

    root = Path(binding_root)
    if root.is_symlink() or not root.is_dir():
        raise NetworkChannelBundleAdapterError("binding_root must be a real directory")
    entries = tuple(root.iterdir())
    if {path.name for path in entries} != _PACKAGE_FILES or any(
        path.is_symlink() or not path.is_file() for path in entries
    ):
        raise NetworkChannelBundleAdapterError(
            "network binding package files are incomplete or unsafe"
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
    if _read(root / "SHA256SUMS", "network package manifest") != expected_manifest:
        raise NetworkChannelBundleAdapterError("network package manifest disagrees")
    configuration = payloads["network-channel-configuration.json"]
    implementation = payloads["network-channel-implementation.json"]
    qualification = payloads["network-channel-qualification.json"]
    source = payloads["network-channel-qualification-source.json"]
    validator = payloads["network-channel-validator.json"]
    if configuration != network_channel_configuration_v01():
        raise NetworkChannelBundleAdapterError(
            "network configuration is not the frozen v0.1 configuration"
        )
    try:
        binding = decode_channel_qualification_binding(qualification)
    except CompatibilityManifestMaterializationError as exc:
        raise NetworkChannelBundleAdapterError(
            "network qualification binding is invalid"
        ) from exc
    _component_manifest(
        implementation,
        schema=NETWORK_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
        identifier=NETWORK_CHANNEL_PRODUCER_V01.identifier,
        version=NETWORK_CHANNEL_PRODUCER_V01.version,
        roles=_IMPLEMENTATION_ROLES,
        field="network implementation manifest",
    )
    _component_manifest(
        validator,
        schema=NETWORK_CHANNEL_VALIDATOR_SCHEMA_V01,
        identifier=NETWORK_CHANNEL_VALIDATOR_V01.identifier,
        version=NETWORK_CHANNEL_VALIDATOR_V01.version,
        roles=_VALIDATOR_ROLES,
        field="network validator manifest",
    )
    _qualification_source(source, binding.qualification_run_id)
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
    expected = (
        SensorChannel.NETWORK_SERVICE,
        NETWORK_CHANNEL_PRODUCER_V01,
        hashlib.sha256(implementation).hexdigest(),
        NETWORK_SENSOR_JSONL_SCHEMA_V02,
        hashlib.sha256(configuration).hexdigest(),
        NETWORK_CHANNEL_SCOPE_V01,
        NETWORK_CHANNEL_VALIDATOR_V01,
        hashlib.sha256(validator).hexdigest(),
        hashlib.sha256(source).hexdigest(),
        True,
        (),
    )
    if observed != expected:
        raise NetworkChannelBundleAdapterError(
            "network qualification binding disagrees with its source package"
        )
    return QualifiedNetworkChannel(
        SensorChannelPlan(
            channel=SensorChannel.NETWORK_SERVICE,
            producer=binding.producer,
            configuration_sha256=binding.configuration_sha256,
            scope=binding.scope,
            collection_mode=SensorCollectionMode.EVENT_STREAM,
            applicability=SensorApplicability.ALWAYS,
            evidence_artifact_ids=NETWORK_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        ),
        ChannelMaterializationSource(
            channel=SensorChannel.NETWORK_SERVICE,
            implementation_path=root / "network-channel-implementation.json",
            qualification_binding_path=root / "network-channel-qualification.json",
            qualification_validator_path=root / "network-channel-validator.json",
            qualification_source_path=root / "network-channel-qualification-source.json",
        ),
        binding.qualification_run_id,
    )
