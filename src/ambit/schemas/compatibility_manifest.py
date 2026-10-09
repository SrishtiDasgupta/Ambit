"""Frozen compatibility identity for one AMBIT evidence-producing run.

The manifest binds per-run provenance to a stable measurement epoch.  Run and
boot identities remain in the manifest, but are deliberately excluded from the
epoch so independently repeated runs can be compared without pretending that
different sensor configurations are equivalent.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Mapping

from .run_artifacts import VersionedReference
from .sensor_bundle import SensorChannel


COMPATIBILITY_MANIFEST_SCHEMA_V01 = "ambit.compatibility-manifest/v0.1"
COMPATIBILITY_EPOCH_PREFIX = "compatibility-sha256:"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_GIT_COMMIT = re.compile(r"^[0-9a-f]{40}$")
_EXPECTED_BUNDLE = VersionedReference("ambit-common-hpc-sensor-bundle", "0.1")


class CompatibilityManifestValidationError(ValueError):
    """Raised when compatibility evidence is incomplete or ambiguous."""


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise CompatibilityManifestValidationError(
            f"{field} must be non-empty canonical text"
        )
    return value


def _sha256(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise CompatibilityManifestValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )
    return value


def _reference(value: object, field: str) -> VersionedReference:
    if not isinstance(value, VersionedReference):
        raise CompatibilityManifestValidationError(
            f"{field} must be a VersionedReference"
        )
    return value


def _reference_value(value: VersionedReference) -> dict[str, str]:
    return {"identifier": value.identifier, "version": value.version}


@dataclass(frozen=True)
class NodePlatformIdentity:
    """Kernel identity of one node participating in a run."""

    node_name: str
    kernel_release: str
    boot_id: str
    btf_sha256: str

    def __post_init__(self) -> None:
        _text(self.node_name, "node_name")
        _text(self.kernel_release, "kernel_release")
        _sha256(self.btf_sha256, "btf_sha256")
        try:
            parsed = uuid.UUID(self.boot_id)
        except (AttributeError, TypeError, ValueError) as exc:
            raise CompatibilityManifestValidationError(
                "boot_id must be a canonical UUID"
            ) from exc
        if str(parsed) != self.boot_id:
            raise CompatibilityManifestValidationError(
                "boot_id must be a canonical lowercase UUID"
            )


@dataclass(frozen=True)
class ChannelCompatibility:
    """Measurement-relevant implementation identity for one fixed channel."""

    channel: SensorChannel
    producer: VersionedReference
    implementation_sha256: str
    raw_schema: str
    configuration_sha256: str
    scope: VersionedReference
    qualification_evidence_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.channel, SensorChannel):
            raise CompatibilityManifestValidationError("channel is invalid")
        _reference(self.producer, "producer")
        _sha256(self.implementation_sha256, "implementation_sha256")
        _text(self.raw_schema, "raw_schema")
        _sha256(self.configuration_sha256, "configuration_sha256")
        _reference(self.scope, "scope")
        _sha256(
            self.qualification_evidence_sha256,
            "qualification_evidence_sha256",
        )


@dataclass(frozen=True)
class NormalizerCompatibility:
    """Identity and schema boundary of one normalization implementation."""

    normalizer: VersionedReference
    implementation_sha256: str
    source_schema: str
    target_schema: str

    def __post_init__(self) -> None:
        _reference(self.normalizer, "normalizer")
        _sha256(self.implementation_sha256, "implementation_sha256")
        _text(self.source_schema, "source_schema")
        _text(self.target_schema, "target_schema")


@dataclass(frozen=True)
class CompatibilityManifest:
    """Complete compatibility boundary for one immutable run."""

    run_id: str
    created_at_utc: datetime
    code_commit: str
    cluster_name: str
    nodes: tuple[NodePlatformIdentity, ...]
    slurm_version: str
    apptainer_version: str
    bundle: VersionedReference
    sensor_bundle_plan_sha256: str
    channels: tuple[ChannelCompatibility, ...]
    normalizers: tuple[NormalizerCompatibility, ...]
    graph_builder: VersionedReference
    graph_builder_sha256: str
    graph_schema: str
    contract_evaluator: VersionedReference | None
    contract_evaluator_sha256: str | None
    contract_schema: str | None
    schema_version: str = COMPATIBILITY_MANIFEST_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        if (
            not isinstance(self.created_at_utc, datetime)
            or self.created_at_utc.tzinfo is None
            or self.created_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.created_at_utc)
        ):
            raise CompatibilityManifestValidationError(
                "created_at_utc must use UTC"
            )
        if not isinstance(self.code_commit, str) or not _GIT_COMMIT.fullmatch(
            self.code_commit
        ):
            raise CompatibilityManifestValidationError(
                "code_commit must be an exact lowercase 40-character Git object name"
            )
        _text(self.cluster_name, "cluster_name")
        if (
            not isinstance(self.nodes, tuple)
            or not self.nodes
            or not all(isinstance(item, NodePlatformIdentity) for item in self.nodes)
        ):
            raise CompatibilityManifestValidationError(
                "nodes must contain at least one NodePlatformIdentity"
            )
        if len({item.node_name for item in self.nodes}) != len(self.nodes):
            raise CompatibilityManifestValidationError("node names must be unique")
        _text(self.slurm_version, "slurm_version")
        _text(self.apptainer_version, "apptainer_version")
        _reference(self.bundle, "bundle")
        if self.bundle != _EXPECTED_BUNDLE:
            raise CompatibilityManifestValidationError(
                "bundle identity is invalid for compatibility manifest v0.1"
            )
        _sha256(self.sensor_bundle_plan_sha256, "sensor_bundle_plan_sha256")
        if not isinstance(self.channels, tuple) or not all(
            isinstance(item, ChannelCompatibility) for item in self.channels
        ):
            raise CompatibilityManifestValidationError("channels are invalid")
        observed_channels = tuple(item.channel for item in self.channels)
        if (
            len(observed_channels) != len(SensorChannel)
            or set(observed_channels) != set(SensorChannel)
        ):
            raise CompatibilityManifestValidationError(
                "every sensor channel must occur exactly once"
            )
        if not isinstance(self.normalizers, tuple) or not all(
            isinstance(item, NormalizerCompatibility) for item in self.normalizers
        ):
            raise CompatibilityManifestValidationError("normalizers are invalid")
        normalizer_ids = tuple(
            item.normalizer.identifier for item in self.normalizers
        )
        if len(normalizer_ids) != len(set(normalizer_ids)):
            raise CompatibilityManifestValidationError(
                "normalizer identifiers must be unique"
            )
        _reference(self.graph_builder, "graph_builder")
        _sha256(self.graph_builder_sha256, "graph_builder_sha256")
        _text(self.graph_schema, "graph_schema")

        contract_values = (
            self.contract_evaluator,
            self.contract_evaluator_sha256,
            self.contract_schema,
        )
        if any(item is None for item in contract_values) and not all(
            item is None for item in contract_values
        ):
            raise CompatibilityManifestValidationError(
                "contract evaluator fields must be all present or all absent"
            )
        if self.contract_evaluator is not None:
            _reference(self.contract_evaluator, "contract_evaluator")
            _sha256(
                self.contract_evaluator_sha256,
                "contract_evaluator_sha256",
            )
            _text(self.contract_schema, "contract_schema")
        if self.schema_version != COMPATIBILITY_MANIFEST_SCHEMA_V01:
            raise CompatibilityManifestValidationError(
                "unsupported compatibility manifest schema"
            )

        object.__setattr__(
            self, "nodes", tuple(sorted(self.nodes, key=lambda item: item.node_name))
        )
        object.__setattr__(
            self,
            "channels",
            tuple(sorted(self.channels, key=lambda item: item.channel.value)),
        )
        object.__setattr__(
            self,
            "normalizers",
            tuple(
                sorted(
                    self.normalizers,
                    key=lambda item: (
                        item.normalizer.identifier,
                        item.normalizer.version,
                    ),
                )
            ),
        )

    @property
    def channel_by_name(self) -> Mapping[SensorChannel, ChannelCompatibility]:
        """Return an immutable lookup keyed by the fixed channel enum."""

        return MappingProxyType({item.channel: item for item in self.channels})

    def _epoch_payload(self) -> dict[str, object]:
        """Return only fields that affect measurement compatibility.

        Per-run IDs, timestamps, boot IDs, node names and the per-run bundle-plan
        digest are provenance, not configuration.  Kernel/BTF combinations are
        retained, so changing the execution platform changes the epoch.
        """

        platforms = sorted(
            {
                (item.kernel_release, item.btf_sha256)
                for item in self.nodes
            }
        )
        return {
            "schema_version": self.schema_version,
            "code_commit": self.code_commit,
            "cluster_name": self.cluster_name,
            "platforms": [
                {"kernel_release": kernel, "btf_sha256": btf}
                for kernel, btf in platforms
            ],
            "slurm_version": self.slurm_version,
            "apptainer_version": self.apptainer_version,
            "bundle": _reference_value(self.bundle),
            "channels": [
                {
                    "channel": item.channel.value,
                    "producer": _reference_value(item.producer),
                    "implementation_sha256": item.implementation_sha256,
                    "raw_schema": item.raw_schema,
                    "configuration_sha256": item.configuration_sha256,
                    "scope": _reference_value(item.scope),
                    "qualification_evidence_sha256": (
                        item.qualification_evidence_sha256
                    ),
                }
                for item in self.channels
            ],
            "normalizers": [
                {
                    "normalizer": _reference_value(item.normalizer),
                    "implementation_sha256": item.implementation_sha256,
                    "source_schema": item.source_schema,
                    "target_schema": item.target_schema,
                }
                for item in self.normalizers
            ],
            "graph_builder": _reference_value(self.graph_builder),
            "graph_builder_sha256": self.graph_builder_sha256,
            "graph_schema": self.graph_schema,
            "contract_evaluator": (
                None
                if self.contract_evaluator is None
                else _reference_value(self.contract_evaluator)
            ),
            "contract_evaluator_sha256": self.contract_evaluator_sha256,
            "contract_schema": self.contract_schema,
        }

    @property
    def compatibility_epoch_id(self) -> str:
        encoded = json.dumps(
            self._epoch_payload(),
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return COMPATIBILITY_EPOCH_PREFIX + hashlib.sha256(encoded).hexdigest()
