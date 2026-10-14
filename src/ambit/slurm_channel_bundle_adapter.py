"""Load an admitted Slurm channel into the common bundle contract."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .compatibility_manifest_materializer import (
    ChannelMaterializationSource,
    CompatibilityManifestMaterializationError,
    decode_channel_qualification_binding,
)
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)
from .schemas.slurm_reconciliation import SLURM_RECONCILIATION_SCHEMA_V01
from .slurm_channel_capture_run import SLURM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01
from .slurm_channel_qualification_binding import (
    SLURM_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
    SLURM_CHANNEL_PRODUCER_V01,
    SLURM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
    SLURM_CHANNEL_SCOPE_V01,
    SLURM_CHANNEL_VALIDATOR_SCHEMA_V01,
    SLURM_CHANNEL_VALIDATOR_V01,
    slurm_channel_configuration_v01,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_PACKAGE_FILES = {
    "SHA256SUMS",
    "slurm-channel-configuration.json",
    "slurm-channel-implementation.json",
    "slurm-channel-qualification-source.json",
    "slurm-channel-qualification.json",
    "slurm-channel-validator.json",
}
_COMPONENT_ROLES = {
    "channel-adapter",
    "normalized-snapshot-schema",
    "outcome-codec",
    "outcome-schema",
    "reconciliation-artifact-schema",
    "reconciliation-codec",
    "reconciliation-report-schema",
    "reconciliation-runner",
    "reconciliation-schema",
    "reconciliation-semantics",
    "snapshot-schema",
}
_SOURCE_FIELDS = {
    "schema_version",
    "qualification_run_id",
    "reconciliation_sha256",
    "reconciliation_report_sha256",
    "channel_outcome_sha256",
    "input_references",
}
_REFERENCE_FIELDS = {
    "source_kind",
    "source_snapshot_id",
    "source_snapshot_sidecar_sha256",
    "normalization_id",
    "normalization_report_sha256",
    "observation_sha256",
}
_SOURCE_ORDER = ("live-job", "live-step", "final-accounting", "final-job")


class SlurmChannelBundleAdapterError(ValueError):
    """Raised when a Slurm admission package cannot be trusted."""


@dataclass(frozen=True)
class QualifiedSlurmChannel:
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
        raise SlurmChannelBundleAdapterError(
            f"{field} must be a readable non-empty regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise SlurmChannelBundleAdapterError(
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
        raise SlurmChannelBundleAdapterError(f"{field} changed while read")
    return payload


def _mapping(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SlurmChannelBundleAdapterError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise SlurmChannelBundleAdapterError(f"{field} is not canonical JSON")
    return value


def _identity(reference: VersionedReference) -> dict[str, str]:
    return {"identifier": reference.identifier, "version": reference.version}


def _valid_text(value: object) -> bool:
    return isinstance(value, str) and bool(value) and value == value.strip()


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


def _valid_reference(value: object, expected_kind: str, ordinal: int) -> bool:
    if not isinstance(value, dict) or set(value) != _REFERENCE_FIELDS:
        return False
    observation = value.get("observation_sha256")
    return (
        value.get("source_kind") == expected_kind
        and _valid_text(value.get("source_snapshot_id"))
        and _valid_text(value.get("normalization_id"))
        and isinstance(value.get("source_snapshot_sidecar_sha256"), str)
        and _DIGEST.fullmatch(value["source_snapshot_sidecar_sha256"]) is not None
        and isinstance(value.get("normalization_report_sha256"), str)
        and _DIGEST.fullmatch(value["normalization_report_sha256"]) is not None
        and (
            isinstance(observation, str)
            and _DIGEST.fullmatch(observation) is not None
            or ordinal == 3
            and observation is None
        )
    )


def _valid_source(value: dict[str, object], qualification_run_id: str) -> bool:
    references = value.get("input_references")
    return (
        set(value) == _SOURCE_FIELDS
        and value.get("schema_version")
        == SLURM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01
        and value.get("qualification_run_id") == qualification_run_id
        and _valid_text(qualification_run_id)
        and all(
            isinstance(value.get(field), str)
            and _DIGEST.fullmatch(value[field]) is not None
            for field in (
                "reconciliation_sha256",
                "reconciliation_report_sha256",
                "channel_outcome_sha256",
            )
        )
        and isinstance(references, list)
        and len(references) == 4
        and all(
            _valid_reference(reference, _SOURCE_ORDER[index], index)
            for index, reference in enumerate(references)
        )
        and len(
            {reference["source_snapshot_id"] for reference in references}
        )
        == 4
    )


def load_qualified_slurm_channel(*, binding_root: Path) -> QualifiedSlurmChannel:
    """Fail closed unless every byte and semantic binding is canonical."""

    root = Path(binding_root)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise SlurmChannelBundleAdapterError(
            "binding root must be an absolute real directory"
        )
    try:
        entries = list(root.iterdir())
    except OSError as exc:
        raise SlurmChannelBundleAdapterError("binding package is unreadable") from exc
    if {path.name for path in entries} != _PACKAGE_FILES:
        raise SlurmChannelBundleAdapterError(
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
        raise SlurmChannelBundleAdapterError("package manifest disagrees")
    if (
        payloads["slurm-channel-configuration.json"]
        != slurm_channel_configuration_v01()
    ):
        raise SlurmChannelBundleAdapterError("configuration disagrees")

    implementation = _mapping(
        payloads["slurm-channel-implementation.json"],
        "implementation manifest",
    )
    source = _mapping(
        payloads["slurm-channel-qualification-source.json"],
        "qualification source",
    )
    validator = _mapping(
        payloads["slurm-channel-validator.json"],
        "validator manifest",
    )
    try:
        binding = decode_channel_qualification_binding(
            payloads["slurm-channel-qualification.json"]
        )
    except CompatibilityManifestMaterializationError as exc:
        raise SlurmChannelBundleAdapterError(
            "qualification binding is invalid"
        ) from exc

    if not _valid_components(
        implementation,
        SLURM_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
        _identity(SLURM_CHANNEL_PRODUCER_V01),
    ) or not _valid_components(
        validator,
        SLURM_CHANNEL_VALIDATOR_SCHEMA_V01,
        _identity(SLURM_CHANNEL_VALIDATOR_V01),
    ):
        raise SlurmChannelBundleAdapterError("component manifests are invalid")
    if not _valid_source(source, binding.qualification_run_id):
        raise SlurmChannelBundleAdapterError("qualification source is invalid")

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
        SensorChannel.SLURM,
        SLURM_CHANNEL_PRODUCER_V01,
        hashlib.sha256(payloads["slurm-channel-implementation.json"]).hexdigest(),
        SLURM_RECONCILIATION_SCHEMA_V01,
        hashlib.sha256(payloads["slurm-channel-configuration.json"]).hexdigest(),
        SLURM_CHANNEL_SCOPE_V01,
        SLURM_CHANNEL_VALIDATOR_V01,
        hashlib.sha256(payloads["slurm-channel-validator.json"]).hexdigest(),
        hashlib.sha256(
            payloads["slurm-channel-qualification-source.json"]
        ).hexdigest(),
        True,
        (),
    )
    if observed != wanted:
        raise SlurmChannelBundleAdapterError("qualification binding disagrees")

    return QualifiedSlurmChannel(
        plan=SensorChannelPlan(
            channel=SensorChannel.SLURM,
            producer=binding.producer,
            configuration_sha256=binding.configuration_sha256,
            scope=binding.scope,
            collection_mode=SensorCollectionMode.SNAPSHOT_SEQUENCE,
            applicability=SensorApplicability.ALWAYS,
            evidence_artifact_ids=SLURM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        ),
        materialization_source=ChannelMaterializationSource(
            channel=SensorChannel.SLURM,
            implementation_path=root / "slurm-channel-implementation.json",
            qualification_binding_path=root / "slurm-channel-qualification.json",
            qualification_validator_path=root / "slurm-channel-validator.json",
            qualification_source_path=(
                root / "slurm-channel-qualification-source.json"
            ),
        ),
        qualification_run_id=binding.qualification_run_id,
    )
