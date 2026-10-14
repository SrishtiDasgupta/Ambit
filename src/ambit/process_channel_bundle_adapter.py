"""Adapt a qualified process-lifecycle package into the common bundle contract."""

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
from .process_channel_qualification_binding import (
    PROCESS_CHANNEL_CONFIGURATION_SCHEMA_V01,
    PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01,
    PROCESS_CHANNEL_IMPLEMENTATION_SCHEMA_V02,
    PROCESS_CHANNEL_PRODUCER_V01,
    PROCESS_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V02,
    PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01,
    PROCESS_CHANNEL_SCOPE_V01,
    PROCESS_CHANNEL_VALIDATOR_SCHEMA_V01,
    PROCESS_CHANNEL_VALIDATOR_V01,
    process_channel_configuration_v01,
)
from .schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)
from .storage.jsonl_process_sensor_records import PROCESS_SENSOR_JSONL_SCHEMA_V01


PROCESS_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01 = (
    "process-collector-stderr",
    "process-lifecycle-stream",
)
_PACKAGE_FILES = {
    "SHA256SUMS",
    "process-channel-configuration.json",
    "process-channel-implementation.json",
    "process-channel-qualification-source.json",
    "process-channel-qualification.json",
    "process-channel-validator.json",
}
_IMPLEMENTATION_ROLES = {
    "bpf-object",
    "capture-materializer",
    "collector",
    "jsonl-codec",
    "outcome-codec",
    "record-schema",
    "runtime-coordinator",
    "runtime-linux",
}
_VALIDATOR_ROLES = {
    "boundary-analyzer", "boundary-validator", "calibration-codec", "campaign-codec"
}
_HEX = frozenset("0123456789abcdef")


class ProcessChannelBundleAdapterError(ValueError):
    """Raised when a process qualification package cannot enter a bundle."""


@dataclass(frozen=True)
class QualifiedProcessChannel:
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
        raise ProcessChannelBundleAdapterError(
            f"{field} must be a regular non-symlink file"
        )
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise ProcessChannelBundleAdapterError(f"cannot read {field}") from exc
    if not payload:
        raise ProcessChannelBundleAdapterError(f"{field} must not be empty")
    return payload


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, allow_nan=False, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _component_manifest(
    payload: bytes, *, schema: str, identity: object, roles: set[str], field: str
) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessChannelBundleAdapterError(f"{field} is invalid") from exc
    expected_identity = {
        "identifier": getattr(identity, "identifier"),
        "version": getattr(identity, "version"),
    }
    components = value.get("components") if isinstance(value, dict) else None
    if (
        not isinstance(value, dict)
        or set(value) != {"schema_version", "identity", "components"}
        or value["schema_version"] != schema
        or value["identity"] != expected_identity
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
        raise ProcessChannelBundleAdapterError(f"{field} is invalid")


def _source(payload: bytes, campaign_id: str) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessChannelBundleAdapterError("process qualification source is invalid") from exc
    fields = {
        "schema_version", "campaign_id", "campaign_plan_sha256",
        "boundary_selection_sha256", "boundary_outcome_sha256",
        "analysis_sha256", "collector_sha256", "bpf_object_sha256", "runs",
        "preservation_archive_sha256", "preservation_campaign_manifest_sha256",
        "preservation_manifest_sha256", "nodes", "boot_ids", "selected_setting",
    }
    selected = value.get("selected_setting") if isinstance(value, dict) else None
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or value["schema_version"] != PROCESS_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V02
        or value["campaign_id"] != campaign_id
        or value["runs"] != 180
        or any(
            not _digest(value[name])
            for name in (
                "campaign_plan_sha256", "boundary_selection_sha256",
                "boundary_outcome_sha256", "analysis_sha256",
                "collector_sha256", "bpf_object_sha256",
                "preservation_archive_sha256",
                "preservation_campaign_manifest_sha256",
                "preservation_manifest_sha256",
            )
        )
        or not isinstance(value["nodes"], list)
        or not value["nodes"]
        or value["nodes"] != sorted(set(value["nodes"]))
        or not isinstance(value["boot_ids"], list)
        or not value["boot_ids"]
        or value["boot_ids"] != sorted(set(value["boot_ids"]))
        or selected != {
            "drain_interval_microseconds": (
                PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
            ),
            "ring_capacity_bytes": PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01,
        }
        or _canonical(value) != payload
    ):
        raise ProcessChannelBundleAdapterError("process qualification source is invalid")


def load_qualified_process_channel(*, binding_root: Path) -> QualifiedProcessChannel:
    """Load and cross-check one exact process-lifecycle admission package."""

    root = Path(binding_root)
    if root.is_symlink() or not root.is_dir():
        raise ProcessChannelBundleAdapterError("binding_root must be a real directory")
    entries = tuple(root.iterdir())
    if {path.name for path in entries} != _PACKAGE_FILES or any(
        path.is_symlink() or not path.is_file() for path in entries
    ):
        raise ProcessChannelBundleAdapterError(
            "process binding package files are incomplete or unsafe"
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
    if _read(root / "SHA256SUMS", "process package manifest") != expected_manifest:
        raise ProcessChannelBundleAdapterError("process package manifest disagrees")
    configuration = payloads["process-channel-configuration.json"]
    implementation = payloads["process-channel-implementation.json"]
    qualification = payloads["process-channel-qualification.json"]
    source = payloads["process-channel-qualification-source.json"]
    validator = payloads["process-channel-validator.json"]
    if configuration != process_channel_configuration_v01():
        raise ProcessChannelBundleAdapterError(
            "process configuration is not the frozen v0.1 configuration"
        )
    _component_manifest(
        implementation,
        schema=PROCESS_CHANNEL_IMPLEMENTATION_SCHEMA_V02,
        identity=PROCESS_CHANNEL_PRODUCER_V01,
        roles=_IMPLEMENTATION_ROLES,
        field="process implementation manifest",
    )
    _component_manifest(
        validator,
        schema=PROCESS_CHANNEL_VALIDATOR_SCHEMA_V01,
        identity=PROCESS_CHANNEL_VALIDATOR_V01,
        roles=_VALIDATOR_ROLES,
        field="process validator manifest",
    )
    try:
        binding = decode_channel_qualification_binding(qualification)
    except CompatibilityManifestMaterializationError as exc:
        raise ProcessChannelBundleAdapterError(
            "process qualification binding is invalid"
        ) from exc
    _source(source, binding.qualification_run_id)
    expected = (
        SensorChannel.PROCESS_LIFECYCLE,
        PROCESS_CHANNEL_PRODUCER_V01,
        hashlib.sha256(implementation).hexdigest(),
        PROCESS_SENSOR_JSONL_SCHEMA_V01,
        hashlib.sha256(configuration).hexdigest(),
        PROCESS_CHANNEL_SCOPE_V01,
        PROCESS_CHANNEL_VALIDATOR_V01,
        hashlib.sha256(validator).hexdigest(),
        hashlib.sha256(source).hexdigest(),
        True,
        (),
    )
    observed = (
        binding.channel, binding.producer, binding.implementation_sha256,
        binding.raw_schema, binding.configuration_sha256, binding.scope,
        binding.validator, binding.validator_implementation_sha256,
        binding.source_evidence_sha256, binding.qualified, binding.failure_codes,
    )
    if observed != expected:
        raise ProcessChannelBundleAdapterError(
            "process qualification binding disagrees with its source package"
        )
    return QualifiedProcessChannel(
        plan=SensorChannelPlan(
            channel=SensorChannel.PROCESS_LIFECYCLE,
            producer=binding.producer,
            configuration_sha256=binding.configuration_sha256,
            scope=binding.scope,
            collection_mode=SensorCollectionMode.EVENT_STREAM,
            applicability=SensorApplicability.ALWAYS,
            evidence_artifact_ids=PROCESS_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        ),
        materialization_source=ChannelMaterializationSource(
            channel=SensorChannel.PROCESS_LIFECYCLE,
            implementation_path=root / "process-channel-implementation.json",
            qualification_binding_path=root / "process-channel-qualification.json",
            qualification_validator_path=root / "process-channel-validator.json",
            qualification_source_path=root / "process-channel-qualification-source.json",
        ),
        qualification_run_id=binding.qualification_run_id,
    )
