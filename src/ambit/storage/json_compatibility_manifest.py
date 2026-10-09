"""Canonical write-once JSON adapter for compatibility manifests."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.compatibility_manifest import (
    ChannelCompatibility,
    CompatibilityManifest,
    CompatibilityManifestValidationError,
    NodePlatformIdentity,
    NormalizerCompatibility,
)
from ..schemas.run_artifacts import VersionedReference
from ..schemas.sensor_bundle import SensorChannel


class CompatibilityManifestAlreadyExistsError(FileExistsError):
    """Raised when write-once publication would replace existing evidence."""


class CompatibilityManifestDecodeError(ValueError):
    """Raised when compatibility JSON is unsafe, invalid, or noncanonical."""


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


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("timestamp")
    return parsed


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def _reference(value: VersionedReference) -> dict[str, str]:
    return {"identifier": value.identifier, "version": value.version}


def _parse_reference(value: object) -> VersionedReference:
    item = _exact(value, {"identifier", "version"})
    return VersionedReference(item["identifier"], item["version"])


def _value(value: CompatibilityManifest) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "created_at_utc": _time(value.created_at_utc),
        "code_commit": value.code_commit,
        "cluster_name": value.cluster_name,
        "nodes": [
            {
                "node_name": item.node_name,
                "kernel_release": item.kernel_release,
                "boot_id": item.boot_id,
                "btf_sha256": item.btf_sha256,
            }
            for item in value.nodes
        ],
        "slurm_version": value.slurm_version,
        "apptainer_version": value.apptainer_version,
        "bundle": _reference(value.bundle),
        "sensor_bundle_plan_sha256": value.sensor_bundle_plan_sha256,
        "channels": [
            {
                "channel": item.channel.value,
                "producer": _reference(item.producer),
                "implementation_sha256": item.implementation_sha256,
                "raw_schema": item.raw_schema,
                "configuration_sha256": item.configuration_sha256,
                "scope": _reference(item.scope),
                "qualification_evidence_sha256": (
                    item.qualification_evidence_sha256
                ),
            }
            for item in value.channels
        ],
        "normalizers": [
            {
                "normalizer": _reference(item.normalizer),
                "implementation_sha256": item.implementation_sha256,
                "source_schema": item.source_schema,
                "target_schema": item.target_schema,
            }
            for item in value.normalizers
        ],
        "graph_builder": _reference(value.graph_builder),
        "graph_builder_sha256": value.graph_builder_sha256,
        "graph_schema": value.graph_schema,
        "contract_evaluator": (
            None
            if value.contract_evaluator is None
            else _reference(value.contract_evaluator)
        ),
        "contract_evaluator_sha256": value.contract_evaluator_sha256,
        "contract_schema": value.contract_schema,
        "compatibility_epoch_id": value.compatibility_epoch_id,
    }


def encode_compatibility_manifest(value: CompatibilityManifest) -> bytes:
    if not isinstance(value, CompatibilityManifest):
        raise TypeError("value must be CompatibilityManifest")
    return _canonical(_value(value))


def decode_compatibility_manifest(payload: bytes) -> CompatibilityManifest:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        raw = json.loads(payload)
        data = _exact(
            raw,
            {
                "schema_version",
                "run_id",
                "created_at_utc",
                "code_commit",
                "cluster_name",
                "nodes",
                "slurm_version",
                "apptainer_version",
                "bundle",
                "sensor_bundle_plan_sha256",
                "channels",
                "normalizers",
                "graph_builder",
                "graph_builder_sha256",
                "graph_schema",
                "contract_evaluator",
                "contract_evaluator_sha256",
                "contract_schema",
                "compatibility_epoch_id",
            },
        )
        nodes_raw = data["nodes"]
        channels_raw = data["channels"]
        normalizers_raw = data["normalizers"]
        if not isinstance(nodes_raw, list):
            raise ValueError("nodes")
        if not isinstance(channels_raw, list):
            raise ValueError("channels")
        if not isinstance(normalizers_raw, list):
            raise ValueError("normalizers")
        contract_raw = data["contract_evaluator"]
        result = CompatibilityManifest(
            run_id=data["run_id"],
            created_at_utc=_parse_time(data["created_at_utc"]),
            code_commit=data["code_commit"],
            cluster_name=data["cluster_name"],
            nodes=tuple(
                NodePlatformIdentity(
                    node_name=item["node_name"],
                    kernel_release=item["kernel_release"],
                    boot_id=item["boot_id"],
                    btf_sha256=item["btf_sha256"],
                )
                for raw_node in nodes_raw
                for item in [
                    _exact(
                        raw_node,
                        {"node_name", "kernel_release", "boot_id", "btf_sha256"},
                    )
                ]
            ),
            slurm_version=data["slurm_version"],
            apptainer_version=data["apptainer_version"],
            bundle=_parse_reference(data["bundle"]),
            sensor_bundle_plan_sha256=data["sensor_bundle_plan_sha256"],
            channels=tuple(
                ChannelCompatibility(
                    channel=SensorChannel(item["channel"]),
                    producer=_parse_reference(item["producer"]),
                    implementation_sha256=item["implementation_sha256"],
                    raw_schema=item["raw_schema"],
                    configuration_sha256=item["configuration_sha256"],
                    scope=_parse_reference(item["scope"]),
                    qualification_evidence_sha256=item[
                        "qualification_evidence_sha256"
                    ],
                )
                for raw_channel in channels_raw
                for item in [
                    _exact(
                        raw_channel,
                        {
                            "channel",
                            "producer",
                            "implementation_sha256",
                            "raw_schema",
                            "configuration_sha256",
                            "scope",
                            "qualification_evidence_sha256",
                        },
                    )
                ]
            ),
            normalizers=tuple(
                NormalizerCompatibility(
                    normalizer=_parse_reference(item["normalizer"]),
                    implementation_sha256=item["implementation_sha256"],
                    source_schema=item["source_schema"],
                    target_schema=item["target_schema"],
                )
                for raw_normalizer in normalizers_raw
                for item in [
                    _exact(
                        raw_normalizer,
                        {
                            "normalizer",
                            "implementation_sha256",
                            "source_schema",
                            "target_schema",
                        },
                    )
                ]
            ),
            graph_builder=_parse_reference(data["graph_builder"]),
            graph_builder_sha256=data["graph_builder_sha256"],
            graph_schema=data["graph_schema"],
            contract_evaluator=(
                None if contract_raw is None else _parse_reference(contract_raw)
            ),
            contract_evaluator_sha256=data["contract_evaluator_sha256"],
            contract_schema=data["contract_schema"],
            schema_version=data["schema_version"],
        )
        declared_epoch = data["compatibility_epoch_id"]
        if declared_epoch != result.compatibility_epoch_id:
            raise CompatibilityManifestDecodeError(
                "compatibility epoch identity does not match manifest content"
            )
    except CompatibilityManifestDecodeError:
        raise
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        CompatibilityManifestValidationError,
    ) as exc:
        raise CompatibilityManifestDecodeError(
            "compatibility manifest is invalid"
        ) from exc
    if encode_compatibility_manifest(result) != payload:
        raise CompatibilityManifestDecodeError(
            "compatibility manifest is not canonical"
        )
    return result


def write_compatibility_manifest(
    path: Path, value: CompatibilityManifest
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise CompatibilityManifestAlreadyExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_compatibility_manifest(value))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise CompatibilityManifestAlreadyExistsError(destination) from exc
    finally:
        temporary.unlink(missing_ok=True)


def read_compatibility_manifest(path: Path) -> CompatibilityManifest:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise CompatibilityManifestDecodeError(
            "compatibility manifest must be a regular file"
        )
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise CompatibilityManifestDecodeError(
            "cannot read compatibility manifest"
        ) from exc
    return decode_compatibility_manifest(payload)
