"""Load an admitted Apptainer channel into the common bundle contract."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .apptainer_channel_qualification_binding import (
    APPTAINER_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
    APPTAINER_CHANNEL_PRODUCER_V01,
    APPTAINER_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
    APPTAINER_CHANNEL_SCOPE_V01,
    APPTAINER_CHANNEL_VALIDATOR_SCHEMA_V01,
    APPTAINER_CHANNEL_VALIDATOR_V01,
    apptainer_channel_configuration_v01,
)
from .production_apptainer_capture_run import (
    PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01,
)
from .compatibility_manifest_materializer import (
    ChannelMaterializationSource,
    CompatibilityManifestMaterializationError,
    decode_channel_qualification_binding,
)
from .schemas.apptainer_invocation import APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_PACKAGE_FILES = {
    "SHA256SUMS",
    "apptainer-channel-configuration.json",
    "apptainer-channel-implementation.json",
    "apptainer-channel-qualification-source.json",
    "apptainer-channel-qualification.json",
    "apptainer-channel-validator.json",
}
_COMPONENT_ROLES = {
    "capture-materializer",
    "observation-codec",
    "observation-schema",
    "outcome-codec",
    "projection-codec",
    "projection-validator",
}
_SOURCE_FIELDS = {
    "schema_version",
    "qualification_run_id",
    "capture_manifest_sha256",
    "invocation_manifest_sha256",
    "process_projection_sha256",
    "observation_sha256",
}


class ApptainerChannelBundleAdapterError(ValueError):
    """Raised when an Apptainer admission package cannot be trusted."""


@dataclass(frozen=True)
class QualifiedApptainerChannel:
    plan: SensorChannelPlan
    materialization_source: ChannelMaterializationSource
    qualification_run_id: str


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
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ApptainerChannelBundleAdapterError(
            f"{field} must be a readable non-empty regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise ApptainerChannelBundleAdapterError(
                f"{field} must be a readable non-empty regular file"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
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
        raise ApptainerChannelBundleAdapterError(f"{field} changed while read")
    return payload


def _mapping(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ApptainerChannelBundleAdapterError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ApptainerChannelBundleAdapterError(f"{field} is not canonical JSON")
    return value


def _identity(reference: VersionedReference) -> dict[str, str]:
    return {"identifier": reference.identifier, "version": reference.version}


def _valid_components(
    value: dict[str, object],
    schema: str,
    identity: dict[str, str],
) -> bool:
    components = value.get("components")
    if (
        set(value) != {"schema_version", "identity", "components"}
        or value.get("schema_version") != schema
        or value.get("identity") != identity
        or not isinstance(components, list)
        or len(components) != len(_COMPONENT_ROLES)
    ):
        return False
    roles: set[str] = set()
    for component in components:
        if (
            not isinstance(component, dict)
            or set(component) != {"role", "sha256"}
            or not isinstance(component.get("role"), str)
            or not isinstance(component.get("sha256"), str)
            or _DIGEST.fullmatch(component["sha256"]) is None
        ):
            return False
        roles.add(component["role"])
    return roles == _COMPONENT_ROLES


def _valid_source(value: dict[str, object], qualification_run_id: str) -> bool:
    return (
        set(value) == _SOURCE_FIELDS
        and value.get("schema_version")
        == APPTAINER_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01
        and value.get("qualification_run_id") == qualification_run_id
        and isinstance(qualification_run_id, str)
        and bool(qualification_run_id)
        and qualification_run_id == qualification_run_id.strip()
        and all(
            isinstance(value.get(field), str)
            and _DIGEST.fullmatch(value[field]) is not None
            for field in (
                "capture_manifest_sha256",
                "invocation_manifest_sha256",
                "process_projection_sha256",
                "observation_sha256",
            )
        )
    )


def load_qualified_apptainer_channel(
    *, binding_root: Path
) -> QualifiedApptainerChannel:
    """Fail closed unless every byte and semantic binding is canonical."""

    root = Path(binding_root)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ApptainerChannelBundleAdapterError(
            "binding root must be an absolute real directory"
        )
    try:
        entries = list(root.iterdir())
    except OSError as exc:
        raise ApptainerChannelBundleAdapterError("binding package is unreadable") from exc
    if {path.name for path in entries} != _PACKAGE_FILES:
        raise ApptainerChannelBundleAdapterError(
            "binding package is incomplete or contains extra entries"
        )

    payloads = {
        name: _stable_file(root / name, f"binding artifact {name}")
        for name in _PACKAGE_FILES
    }
    expected_manifest = "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(_PACKAGE_FILES - {"SHA256SUMS"})
    ).encode("ascii")
    if payloads["SHA256SUMS"] != expected_manifest:
        raise ApptainerChannelBundleAdapterError("package manifest disagrees")
    if (
        payloads["apptainer-channel-configuration.json"]
        != apptainer_channel_configuration_v01()
    ):
        raise ApptainerChannelBundleAdapterError("configuration disagrees")

    implementation = _mapping(
        payloads["apptainer-channel-implementation.json"],
        "implementation manifest",
    )
    source = _mapping(
        payloads["apptainer-channel-qualification-source.json"],
        "qualification source",
    )
    validator = _mapping(
        payloads["apptainer-channel-validator.json"],
        "validator manifest",
    )
    try:
        binding = decode_channel_qualification_binding(
            payloads["apptainer-channel-qualification.json"]
        )
    except CompatibilityManifestMaterializationError as exc:
        raise ApptainerChannelBundleAdapterError(
            "qualification binding is invalid"
        ) from exc

    if not _valid_components(
        implementation,
        APPTAINER_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
        _identity(APPTAINER_CHANNEL_PRODUCER_V01),
    ) or not _valid_components(
        validator,
        APPTAINER_CHANNEL_VALIDATOR_SCHEMA_V01,
        _identity(APPTAINER_CHANNEL_VALIDATOR_V01),
    ):
        raise ApptainerChannelBundleAdapterError(
            "component manifests are invalid"
        )
    if not _valid_source(source, binding.qualification_run_id):
        raise ApptainerChannelBundleAdapterError("qualification source is invalid")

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
    wanted = (
        SensorChannel.APPTAINER,
        APPTAINER_CHANNEL_PRODUCER_V01,
        hashlib.sha256(
            payloads["apptainer-channel-implementation.json"]
        ).hexdigest(),
        APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01,
        hashlib.sha256(
            payloads["apptainer-channel-configuration.json"]
        ).hexdigest(),
        APPTAINER_CHANNEL_SCOPE_V01,
        APPTAINER_CHANNEL_VALIDATOR_V01,
        hashlib.sha256(payloads["apptainer-channel-validator.json"]).hexdigest(),
        hashlib.sha256(
            payloads["apptainer-channel-qualification-source.json"]
        ).hexdigest(),
        True,
        (),
    )
    if observed != wanted:
        raise ApptainerChannelBundleAdapterError("qualification binding disagrees")

    return QualifiedApptainerChannel(
        plan=SensorChannelPlan(
            channel=SensorChannel.APPTAINER,
            producer=binding.producer,
            configuration_sha256=binding.configuration_sha256,
            scope=binding.scope,
            collection_mode=SensorCollectionMode.SNAPSHOT_SEQUENCE,
            applicability=SensorApplicability.ALWAYS,
            evidence_artifact_ids=PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01,
        ),
        materialization_source=ChannelMaterializationSource(
            channel=SensorChannel.APPTAINER,
            implementation_path=root / "apptainer-channel-implementation.json",
            qualification_binding_path=(
                root / "apptainer-channel-qualification.json"
            ),
            qualification_validator_path=root / "apptainer-channel-validator.json",
            qualification_source_path=(
                root / "apptainer-channel-qualification-source.json"
            ),
        ),
        qualification_run_id=binding.qualification_run_id,
    )
