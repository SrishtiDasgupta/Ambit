"""Source-bound admission for the qualified credential-context channel."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .compatibility_manifest_materializer import (
    ChannelQualificationBinding,
    encode_channel_qualification_binding,
)
from .credential_context_channel import (
    CREDENTIAL_CONTEXT_PRODUCER_V01,
    CREDENTIAL_CONTEXT_SCOPE_V01,
)
from .credential_context_qualification_campaign import (
    CredentialContextQualificationCampaignError,
    CredentialContextQualificationCampaignResult,
    verify_credential_context_qualification_campaign,
)
from .production_evidence_preservation import (
    ProductionEvidencePreservationError,
    VerifiedProductionEvidencePreservation,
    verify_production_evidence_preservation,
)
from .schemas.credential_context import CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorChannel


CREDENTIAL_CONTEXT_CONFIGURATION_SCHEMA_V01 = (
    "ambit.credential-context-channel-configuration/v0.1"
)
CREDENTIAL_CONTEXT_IMPLEMENTATION_SCHEMA_V01 = (
    "ambit.credential-context-channel-implementation/v0.1"
)
CREDENTIAL_CONTEXT_VALIDATOR_SCHEMA_V01 = (
    "ambit.credential-context-channel-validator/v0.1"
)
CREDENTIAL_CONTEXT_QUALIFICATION_SOURCE_SCHEMA_V01 = (
    "ambit.credential-context-channel-qualification-source/v0.1"
)
CREDENTIAL_CONTEXT_VALIDATOR_V01 = VersionedReference(
    "ambit-credential-context-campaign-validator", "0.1"
)
CREDENTIAL_CONTEXT_PRESERVATION_KIND_V01 = "credential-context-qualification"

_IMPLEMENTATION_ROLES = (
    "capture-materializer",
    "classification-codec",
    "classification-schema",
    "linux-capture",
    "outcome-codec",
    "outcome-mapper",
    "snapshot-codec",
    "snapshot-schema",
)
_VALIDATOR_ROLES = ("campaign-verifier", "preservation-verifier")


class CredentialContextQualificationBindingError(ValueError):
    """Raised when credential evidence cannot admit an exact implementation."""


@dataclass(frozen=True)
class CredentialContextImplementationSources:
    capture_materializer: Path
    classification_codec: Path
    classification_schema: Path
    linux_capture: Path
    outcome_codec: Path
    outcome_mapper: Path
    snapshot_codec: Path
    snapshot_schema: Path


@dataclass(frozen=True)
class CredentialContextValidatorSources:
    campaign_verifier: Path
    preservation_verifier: Path


@dataclass(frozen=True)
class CredentialContextBindingResult:
    directory: Path
    binding: ChannelQualificationBinding
    campaign: CredentialContextQualificationCampaignResult
    preservation: VerifiedProductionEvidencePreservation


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
    source = Path(path)
    if not source.is_absolute():
        raise CredentialContextQualificationBindingError(
            f"{field} must be an absolute path"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise CredentialContextQualificationBindingError(
            f"{field} must be a readable non-empty regular file"
        ) from exc
    finally:
        if "descriptor" in locals():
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
        raise CredentialContextQualificationBindingError(
            f"{field} changed while read"
        )
    return payload


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def credential_context_channel_configuration_v01(
    classification_manifest_sha256: str,
) -> bytes:
    """Build the exact privacy-safe configuration admitted by the campaign."""

    if (
        not isinstance(classification_manifest_sha256, str)
        or len(classification_manifest_sha256) != 64
        or any(character not in "0123456789abcdef" for character in classification_manifest_sha256)
    ):
        raise CredentialContextQualificationBindingError(
            "classification manifest digest is invalid"
        )
    return _canonical(
        {
            "schema_version": CREDENTIAL_CONTEXT_CONFIGURATION_SCHEMA_V01,
            "capture_mode": "environment-name-presence",
            "classification_manifest_sha256": classification_manifest_sha256,
            "scope_match": "cgroup-v2-live-subject",
            "values_recorded": False,
        }
    )


def _component_manifest(
    schema: str,
    identity: VersionedReference,
    components: dict[str, Path],
) -> bytes:
    return _canonical(
        {
            "schema_version": schema,
            "identity": {
                "identifier": identity.identifier,
                "version": identity.version,
            },
            "components": [
                {
                    "role": role,
                    "sha256": hashlib.sha256(
                        _stable_file(components[role], role)
                    ).hexdigest(),
                }
                for role in sorted(components)
            ],
        }
    )


def materialize_credential_context_qualification_binding(
    *,
    campaign_root: Path,
    preservation_root: Path,
    implementation: CredentialContextImplementationSources,
    validator: CredentialContextValidatorSources,
    destination: Path,
) -> CredentialContextBindingResult:
    """Replay, preservation-bind, and atomically admit one credential campaign."""

    campaign_path = Path(campaign_root)
    output = Path(destination)
    if not campaign_path.is_absolute():
        raise CredentialContextQualificationBindingError(
            "campaign_root must be absolute"
        )
    try:
        campaign = verify_credential_context_qualification_campaign(
            campaign_path, campaign_path.name
        )
        preservation = verify_production_evidence_preservation(
            Path(preservation_root),
            CREDENTIAL_CONTEXT_PRESERVATION_KIND_V01,
            campaign.run_id,
        )
    except (
        CredentialContextQualificationCampaignError,
        ProductionEvidencePreservationError,
        OSError,
        ValueError,
    ) as exc:
        raise CredentialContextQualificationBindingError(
            "credential qualification or preservation replay failed"
        ) from exc
    if (
        preservation.source_manifest_sha256 != campaign.manifest_sha256
        or preservation.node_name != campaign.node_name
    ):
        raise CredentialContextQualificationBindingError(
            "live credential campaign disagrees with preservation"
        )
    if not output.is_absolute():
        raise CredentialContextQualificationBindingError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise CredentialContextQualificationBindingError(
            "destination parent must be a real directory"
        )
    implementation_components = {
        "capture-materializer": implementation.capture_materializer,
        "classification-codec": implementation.classification_codec,
        "classification-schema": implementation.classification_schema,
        "linux-capture": implementation.linux_capture,
        "outcome-codec": implementation.outcome_codec,
        "outcome-mapper": implementation.outcome_mapper,
        "snapshot-codec": implementation.snapshot_codec,
        "snapshot-schema": implementation.snapshot_schema,
    }
    validator_components = {
        "campaign-verifier": validator.campaign_verifier,
        "preservation-verifier": validator.preservation_verifier,
    }
    assert tuple(sorted(implementation_components)) == _IMPLEMENTATION_ROLES
    assert tuple(sorted(validator_components)) == _VALIDATOR_ROLES
    configuration_payload = credential_context_channel_configuration_v01(
        campaign.classification_manifest_sha256
    )
    implementation_payload = _component_manifest(
        CREDENTIAL_CONTEXT_IMPLEMENTATION_SCHEMA_V01,
        CREDENTIAL_CONTEXT_PRODUCER_V01,
        implementation_components,
    )
    validator_payload = _component_manifest(
        CREDENTIAL_CONTEXT_VALIDATOR_SCHEMA_V01,
        CREDENTIAL_CONTEXT_VALIDATOR_V01,
        validator_components,
    )
    source_payload = _canonical(
        {
            "schema_version": CREDENTIAL_CONTEXT_QUALIFICATION_SOURCE_SCHEMA_V01,
            "qualification_run_id": campaign.run_id,
            "cluster_name": campaign.cluster_name,
            "node_name": campaign.node_name,
            "classification_manifest_sha256": (
                campaign.classification_manifest_sha256
            ),
            "campaign_manifest_sha256": campaign.manifest_sha256,
            "preservation_archive_sha256": preservation.archive_sha256,
            "preservation_source_manifest_sha256": (
                preservation.source_manifest_sha256
            ),
            "preservation_manifest_sha256": (
                preservation.preservation_manifest_sha256
            ),
            "present_annotations": campaign.present_annotations,
            "empty_annotations": campaign.empty_annotations,
            "values_recorded": False,
        }
    )
    binding = ChannelQualificationBinding(
        channel=SensorChannel.CREDENTIAL_CONTEXT,
        producer=CREDENTIAL_CONTEXT_PRODUCER_V01,
        implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
        raw_schema=CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01,
        configuration_sha256=hashlib.sha256(configuration_payload).hexdigest(),
        scope=CREDENTIAL_CONTEXT_SCOPE_V01,
        qualification_run_id=campaign.run_id,
        validator=CREDENTIAL_CONTEXT_VALIDATOR_V01,
        validator_implementation_sha256=hashlib.sha256(
            validator_payload
        ).hexdigest(),
        source_evidence_sha256=hashlib.sha256(source_payload).hexdigest(),
        qualified=True,
        failure_codes=(),
    )
    payloads = {
        "credential-channel-configuration.json": configuration_payload,
        "credential-channel-implementation.json": implementation_payload,
        "credential-channel-qualification-source.json": source_payload,
        "credential-channel-qualification.json": (
            encode_channel_qualification_binding(binding)
        ),
        "credential-channel-validator.json": validator_payload,
    }
    manifest_payload = "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(payloads)
    ).encode("ascii")
    staging = Path(
        tempfile.mkdtemp(
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".partial",
        )
    )
    try:
        os.chmod(staging, 0o700)
        for name, payload in payloads.items():
            _write(staging / name, payload)
        _write(staging / "SHA256SUMS", manifest_payload)
        os.rename(staging, output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return CredentialContextBindingResult(output, binding, campaign, preservation)
