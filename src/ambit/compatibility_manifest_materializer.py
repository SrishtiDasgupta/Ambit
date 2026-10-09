"""Fail-closed materialization of a run compatibility manifest.

This module deliberately separates a *declared* sensor-bundle plan from the
files that prove an implementation was qualified.  A compatibility manifest is
created only when every fixed channel has one real implementation artifact and
one canonical qualification binding whose source evidence is still present and
byte-identical.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .schemas.compatibility_manifest import (
    ChannelCompatibility,
    CompatibilityManifest,
    NodePlatformIdentity,
    NormalizerCompatibility,
)
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorBundlePlan, SensorChannel
from .storage.json_compatibility_manifest import write_compatibility_manifest
from .storage.json_sensor_bundle import (
    decode_sensor_bundle_plan,
    encode_sensor_bundle_plan,
)


CHANNEL_QUALIFICATION_BINDING_SCHEMA_V01 = (
    "ambit.channel-qualification-binding/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class CompatibilityManifestMaterializationError(ValueError):
    """Raised when production compatibility identity cannot be proven."""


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


def _reference_value(value: VersionedReference) -> dict[str, str]:
    return {"identifier": value.identifier, "version": value.version}


def _parse_reference(value: object) -> VersionedReference:
    if not isinstance(value, dict) or set(value) != {"identifier", "version"}:
        raise CompatibilityManifestMaterializationError(
            "qualification reference is invalid"
        )
    try:
        return VersionedReference(value["identifier"], value["version"])
    except (TypeError, ValueError) as exc:
        raise CompatibilityManifestMaterializationError(
            "qualification reference is invalid"
        ) from exc


def _require_digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise CompatibilityManifestMaterializationError(
            f"{field} must be a lowercase SHA-256 digest"
        )
    return value


def _require_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise CompatibilityManifestMaterializationError(
            f"{field} must be non-empty canonical text"
        )
    return value


def _absolute(path: Path, field: str) -> Path:
    source = Path(path)
    if not source.is_absolute():
        raise CompatibilityManifestMaterializationError(
            f"{field} must be an absolute path"
        )
    return source


def _stable_file(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    source = _absolute(path, field)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
    except OSError as exc:
        raise CompatibilityManifestMaterializationError(
            f"{field} must be a readable regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise CompatibilityManifestMaterializationError(
                f"{field} must be a regular file"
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
    ):
        raise CompatibilityManifestMaterializationError(
            f"{field} changed while it was being read"
        )
    payload = b"".join(chunks)
    if not allow_empty and not payload:
        raise CompatibilityManifestMaterializationError(f"{field} must not be empty")
    return payload


def _stable_sha256(path: Path, field: str) -> str:
    return hashlib.sha256(_stable_file(path, field)).hexdigest()


@dataclass(frozen=True)
class ChannelQualificationBinding:
    """Canonical proof that one exact channel implementation was qualified."""

    channel: SensorChannel
    producer: VersionedReference
    implementation_sha256: str
    raw_schema: str
    configuration_sha256: str
    scope: VersionedReference
    qualification_run_id: str
    validator: VersionedReference
    validator_implementation_sha256: str
    source_evidence_sha256: str
    qualified: bool
    failure_codes: tuple[str, ...]
    schema_version: str = CHANNEL_QUALIFICATION_BINDING_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.channel, SensorChannel):
            raise CompatibilityManifestMaterializationError("channel is invalid")
        if not isinstance(self.producer, VersionedReference):
            raise CompatibilityManifestMaterializationError("producer is invalid")
        _require_digest(self.implementation_sha256, "implementation_sha256")
        _require_text(self.raw_schema, "raw_schema")
        _require_digest(self.configuration_sha256, "configuration_sha256")
        if not isinstance(self.scope, VersionedReference):
            raise CompatibilityManifestMaterializationError("scope is invalid")
        _require_text(self.qualification_run_id, "qualification_run_id")
        if not isinstance(self.validator, VersionedReference):
            raise CompatibilityManifestMaterializationError("validator is invalid")
        _require_digest(
            self.validator_implementation_sha256,
            "validator_implementation_sha256",
        )
        _require_digest(self.source_evidence_sha256, "source_evidence_sha256")
        if not isinstance(self.qualified, bool):
            raise CompatibilityManifestMaterializationError("qualified must be bool")
        if (
            not isinstance(self.failure_codes, tuple)
            or any(not isinstance(item, str) or not item for item in self.failure_codes)
            or tuple(sorted(set(self.failure_codes))) != self.failure_codes
        ):
            raise CompatibilityManifestMaterializationError(
                "failure_codes must be unique and ordered"
            )
        if self.qualified == bool(self.failure_codes):
            raise CompatibilityManifestMaterializationError(
                "qualified and failure_codes disagree"
            )
        if self.schema_version != CHANNEL_QUALIFICATION_BINDING_SCHEMA_V01:
            raise CompatibilityManifestMaterializationError(
                "unsupported channel qualification binding schema"
            )


@dataclass(frozen=True)
class ChannelMaterializationSource:
    channel: SensorChannel
    implementation_path: Path
    qualification_binding_path: Path
    qualification_validator_path: Path
    qualification_source_path: Path


@dataclass(frozen=True)
class NormalizerMaterializationSource:
    normalizer: VersionedReference
    implementation_path: Path
    source_schema: str
    target_schema: str


def encode_channel_qualification_binding(
    value: ChannelQualificationBinding,
) -> bytes:
    if not isinstance(value, ChannelQualificationBinding):
        raise TypeError("value must be ChannelQualificationBinding")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "channel": value.channel.value,
            "producer": _reference_value(value.producer),
            "implementation_sha256": value.implementation_sha256,
            "raw_schema": value.raw_schema,
            "configuration_sha256": value.configuration_sha256,
            "scope": _reference_value(value.scope),
            "qualification_run_id": value.qualification_run_id,
            "validator": _reference_value(value.validator),
            "validator_implementation_sha256": (
                value.validator_implementation_sha256
            ),
            "source_evidence_sha256": value.source_evidence_sha256,
            "qualified": value.qualified,
            "failure_codes": list(value.failure_codes),
        }
    )


def decode_channel_qualification_binding(
    payload: bytes,
) -> ChannelQualificationBinding:
    try:
        raw = json.loads(payload)
        fields = {
            "schema_version",
            "channel",
            "producer",
            "implementation_sha256",
            "raw_schema",
            "configuration_sha256",
            "scope",
            "qualification_run_id",
            "validator",
            "validator_implementation_sha256",
            "source_evidence_sha256",
            "qualified",
            "failure_codes",
        }
        if not isinstance(raw, dict) or set(raw) != fields:
            raise CompatibilityManifestMaterializationError(
                "qualification binding fields are invalid"
            )
        failures = raw["failure_codes"]
        if not isinstance(failures, list):
            raise CompatibilityManifestMaterializationError(
                "qualification failure_codes are invalid"
            )
        result = ChannelQualificationBinding(
            channel=SensorChannel(raw["channel"]),
            producer=_parse_reference(raw["producer"]),
            implementation_sha256=raw["implementation_sha256"],
            raw_schema=raw["raw_schema"],
            configuration_sha256=raw["configuration_sha256"],
            scope=_parse_reference(raw["scope"]),
            qualification_run_id=raw["qualification_run_id"],
            validator=_parse_reference(raw["validator"]),
            validator_implementation_sha256=raw[
                "validator_implementation_sha256"
            ],
            source_evidence_sha256=raw["source_evidence_sha256"],
            qualified=raw["qualified"],
            failure_codes=tuple(failures),
            schema_version=raw["schema_version"],
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        if isinstance(exc, CompatibilityManifestMaterializationError):
            raise
        raise CompatibilityManifestMaterializationError(
            "qualification binding is invalid"
        ) from exc
    if encode_channel_qualification_binding(result) != payload:
        raise CompatibilityManifestMaterializationError(
            "qualification binding is not canonical"
        )
    return result


def write_channel_qualification_binding(
    path: Path, value: ChannelQualificationBinding
) -> None:
    destination = _absolute(path, "qualification binding destination")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir() or destination.parent.is_symlink():
        raise CompatibilityManifestMaterializationError(
            "qualification binding parent must be a real directory"
        )
    payload = encode_channel_qualification_binding(value)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _read_plan(path: Path) -> tuple[SensorBundlePlan, bytes]:
    payload = _stable_file(path, "sensor bundle plan")
    try:
        plan = decode_sensor_bundle_plan(payload)
    except ValueError as exc:
        raise CompatibilityManifestMaterializationError(
            "sensor bundle plan is invalid"
        ) from exc
    if encode_sensor_bundle_plan(plan) != payload:
        raise CompatibilityManifestMaterializationError(
            "sensor bundle plan is not canonical"
        )
    return plan, payload


def materialize_compatibility_manifest(
    *,
    run_id: str,
    created_at_utc: datetime,
    code_commit: str,
    cluster_name: str,
    nodes: tuple[NodePlatformIdentity, ...],
    slurm_version: str,
    apptainer_version: str,
    sensor_bundle_plan_path: Path,
    channels: tuple[ChannelMaterializationSource, ...],
    normalizers: tuple[NormalizerMaterializationSource, ...],
    graph_builder: VersionedReference,
    graph_builder_path: Path,
    graph_schema: str,
    contract_evaluator: VersionedReference | None = None,
    contract_evaluator_path: Path | None = None,
    contract_schema: str | None = None,
    destination: Path | None = None,
) -> CompatibilityManifest:
    """Materialize an exact manifest or fail before publication.

    Paths are evidence inputs, not mere labels.  Every path is opened without
    following a final symlink and its exact bytes are hashed by this function.
    """

    plan, plan_payload = _read_plan(sensor_bundle_plan_path)
    if (
        not isinstance(channels, tuple)
        or len(channels) != len(SensorChannel)
        or {item.channel for item in channels} != set(SensorChannel)
    ):
        raise CompatibilityManifestMaterializationError(
            "every channel materialization source must occur exactly once"
        )
    if len({item.channel for item in channels}) != len(channels):
        raise CompatibilityManifestMaterializationError(
            "channel materialization sources must be unique"
        )
    planned = {item.channel: item for item in plan.channels}
    compatibility_channels: list[ChannelCompatibility] = []
    for source in sorted(channels, key=lambda item: item.channel.value):
        declared = planned[source.channel]
        implementation_sha256 = _stable_sha256(
            source.implementation_path,
            f"{source.channel.value} implementation",
        )
        qualification_payload = _stable_file(
            source.qualification_binding_path,
            f"{source.channel.value} qualification binding",
        )
        qualification = decode_channel_qualification_binding(qualification_payload)
        validator_implementation_sha256 = _stable_sha256(
            source.qualification_validator_path,
            f"{source.channel.value} qualification validator",
        )
        source_evidence_sha256 = _stable_sha256(
            source.qualification_source_path,
            f"{source.channel.value} qualification source evidence",
        )
        expected = (
            source.channel,
            declared.producer,
            implementation_sha256,
            declared.configuration_sha256,
            declared.scope,
        )
        observed = (
            qualification.channel,
            qualification.producer,
            qualification.implementation_sha256,
            qualification.configuration_sha256,
            qualification.scope,
        )
        if observed != expected:
            raise CompatibilityManifestMaterializationError(
                f"{source.channel.value} qualification does not bind the plan and implementation"
            )
        if qualification.source_evidence_sha256 != source_evidence_sha256:
            raise CompatibilityManifestMaterializationError(
                f"{source.channel.value} qualification source evidence digest disagrees"
            )
        if (
            qualification.validator_implementation_sha256
            != validator_implementation_sha256
        ):
            raise CompatibilityManifestMaterializationError(
                f"{source.channel.value} qualification validator digest disagrees"
            )
        if not qualification.qualified or qualification.failure_codes:
            raise CompatibilityManifestMaterializationError(
                f"{source.channel.value} is not qualified"
            )
        compatibility_channels.append(
            ChannelCompatibility(
                channel=source.channel,
                producer=declared.producer,
                implementation_sha256=implementation_sha256,
                raw_schema=qualification.raw_schema,
                configuration_sha256=declared.configuration_sha256,
                scope=declared.scope,
                qualification_evidence_sha256=hashlib.sha256(
                    qualification_payload
                ).hexdigest(),
            )
        )

    if not isinstance(normalizers, tuple) or not normalizers:
        raise CompatibilityManifestMaterializationError(
            "at least one normalizer source is required"
        )
    normalizer_values = tuple(
        NormalizerCompatibility(
            normalizer=source.normalizer,
            implementation_sha256=_stable_sha256(
                source.implementation_path,
                f"{source.normalizer.identifier} normalizer implementation",
            ),
            source_schema=_require_text(source.source_schema, "source_schema"),
            target_schema=_require_text(source.target_schema, "target_schema"),
        )
        for source in normalizers
    )

    contract_fields = (
        contract_evaluator,
        contract_evaluator_path,
        contract_schema,
    )
    if any(item is None for item in contract_fields) and not all(
        item is None for item in contract_fields
    ):
        raise CompatibilityManifestMaterializationError(
            "contract evaluator reference, file, and schema must be all present or all absent"
        )
    contract_sha256 = (
        None
        if contract_evaluator_path is None
        else _stable_sha256(contract_evaluator_path, "contract evaluator implementation")
    )
    result = CompatibilityManifest(
        run_id=run_id,
        created_at_utc=created_at_utc,
        code_commit=code_commit,
        cluster_name=cluster_name,
        nodes=nodes,
        slurm_version=slurm_version,
        apptainer_version=apptainer_version,
        bundle=plan.bundle,
        sensor_bundle_plan_sha256=hashlib.sha256(plan_payload).hexdigest(),
        channels=tuple(compatibility_channels),
        normalizers=normalizer_values,
        graph_builder=graph_builder,
        graph_builder_sha256=_stable_sha256(
            graph_builder_path, "graph builder implementation"
        ),
        graph_schema=graph_schema,
        contract_evaluator=contract_evaluator,
        contract_evaluator_sha256=contract_sha256,
        contract_schema=contract_schema,
    )
    if destination is not None:
        write_compatibility_manifest(destination, result)
    return result
