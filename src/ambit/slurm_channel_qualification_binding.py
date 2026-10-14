"""Source-bound admission for the production Slurm channel."""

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
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorChannel, SensorTerminalDisposition
from .schemas.slurm_reconciliation import SLURM_RECONCILIATION_SCHEMA_V01
from .slurm_channel_capture_run import (
    SlurmChannelCaptureRunError,
    VerifiedSlurmChannelSource,
    verify_slurm_reconciliation,
)
from .slurm_reconciliation_run import (
    SLURM_RECONCILER_IDENTIFIER,
    SLURM_RECONCILER_VERSION,
)
from .storage.json_sensor_bundle import encode_sensor_channel_outcome


SLURM_CHANNEL_CONFIGURATION_SCHEMA_V01 = "ambit.slurm-channel-configuration/v0.1"
SLURM_CHANNEL_IMPLEMENTATION_SCHEMA_V01 = "ambit.slurm-channel-implementation/v0.1"
SLURM_CHANNEL_VALIDATOR_SCHEMA_V01 = "ambit.slurm-channel-validator/v0.1"
SLURM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01 = (
    "ambit.slurm-channel-qualification-source/v0.1"
)
SLURM_CHANNEL_PRODUCER_V01 = VersionedReference(
    "ambit-slurm-reconciliation-channel-adapter", "0.1"
)
SLURM_CHANNEL_SCOPE_V01 = VersionedReference(
    "ambit-single-job-and-explicit-step", "0.1"
)
SLURM_CHANNEL_VALIDATOR_V01 = VersionedReference(
    "ambit-slurm-channel-replay-validator", "0.1"
)


class SlurmChannelQualificationBindingError(ValueError):
    """Raised when Slurm evidence cannot bind the complete channel stack."""


@dataclass(frozen=True)
class SlurmChannelImplementationSources:
    channel_adapter: Path
    reconciliation_runner: Path
    reconciliation_semantics: Path
    reconciliation_artifact_schema: Path
    reconciliation_schema: Path
    reconciliation_report_schema: Path
    normalized_snapshot_schema: Path
    snapshot_schema: Path
    reconciliation_codec: Path
    outcome_schema: Path
    outcome_codec: Path


@dataclass(frozen=True)
class SlurmChannelBindingResult:
    configuration_path: Path
    implementation_path: Path
    validator_path: Path
    qualification_binding_path: Path
    source_evidence_path: Path
    package_manifest_path: Path
    binding: ChannelQualificationBinding
    verified: VerifiedSlurmChannelSource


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
        raise SlurmChannelQualificationBindingError(
            f"{field} must be an absolute path"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
    except OSError as exc:
        raise SlurmChannelQualificationBindingError(
            f"{field} must be a readable non-empty regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise SlurmChannelQualificationBindingError(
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
        raise SlurmChannelQualificationBindingError(
            f"{field} changed while it was read"
        )
    return payload


def _write_once(path: Path, payload: bytes) -> None:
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


def slurm_channel_configuration_v01() -> bytes:
    """Return the canonical four-source Slurm configuration."""

    return _canonical(
        {
            "schema_version": SLURM_CHANNEL_CONFIGURATION_SCHEMA_V01,
            "reconciler": {
                "identifier": SLURM_RECONCILER_IDENTIFIER,
                "version": SLURM_RECONCILER_VERSION,
            },
            "source_order": [
                "live-job",
                "live-step",
                "final-accounting",
                "final-job",
            ],
            "scope": "single-job-and-explicit-step",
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
                    "sha256": hashlib.sha256(_stable_file(path, role)).hexdigest(),
                }
                for role, path in sorted(components.items())
            ],
        }
    )


def _source_payload(verified: VerifiedSlurmChannelSource) -> bytes:
    return _canonical(
        {
            "schema_version": SLURM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
            "qualification_run_id": verified.result.run_id,
            "reconciliation_sha256": verified.result_sha256,
            "reconciliation_report_sha256": verified.report_sha256,
            "channel_outcome_sha256": hashlib.sha256(
                encode_sensor_channel_outcome(verified.outcome)
            ).hexdigest(),
            "input_references": [
                {
                    "source_kind": reference.source_kind.value,
                    "source_snapshot_id": reference.source_snapshot_id,
                    "source_snapshot_sidecar_sha256": (
                        reference.source_snapshot_sidecar_sha256
                    ),
                    "normalization_id": reference.normalization_id,
                    "normalization_report_sha256": (
                        reference.normalization_report_sha256
                    ),
                    "observation_sha256": reference.observation_sha256,
                }
                for reference in verified.report.input_references
            ],
        }
    )


def materialize_slurm_channel_qualification_binding(
    *,
    reconciliation_root: Path,
    implementation: SlurmChannelImplementationSources,
    destination: Path,
) -> SlurmChannelBindingResult:
    """Verify a clean reconciliation and atomically bind exact implementation bytes."""

    try:
        verified = verify_slurm_reconciliation(reconciliation_root)
    except SlurmChannelCaptureRunError as exc:
        raise SlurmChannelQualificationBindingError(
            f"Slurm reconciliation replay failed: {exc}"
        ) from exc
    if (
        verified.outcome.disposition is not SensorTerminalDisposition.COLLECTED
        or verified.outcome.observed_records != 4
        or verified.outcome.lost_records != 0
    ):
        raise SlurmChannelQualificationBindingError(
            "Slurm reconciliation is not a clean qualification source"
        )

    output = Path(destination)
    if not output.is_absolute():
        raise SlurmChannelQualificationBindingError(
            "destination must be an absolute path"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise SlurmChannelQualificationBindingError(
            "destination parent must be a real directory"
        )

    components = {
        "channel-adapter": implementation.channel_adapter,
        "normalized-snapshot-schema": implementation.normalized_snapshot_schema,
        "outcome-codec": implementation.outcome_codec,
        "outcome-schema": implementation.outcome_schema,
        "reconciliation-artifact-schema": (
            implementation.reconciliation_artifact_schema
        ),
        "reconciliation-codec": implementation.reconciliation_codec,
        "reconciliation-report-schema": implementation.reconciliation_report_schema,
        "reconciliation-runner": implementation.reconciliation_runner,
        "reconciliation-schema": implementation.reconciliation_schema,
        "reconciliation-semantics": implementation.reconciliation_semantics,
        "snapshot-schema": implementation.snapshot_schema,
    }
    configuration = slurm_channel_configuration_v01()
    implementation_payload = _component_manifest(
        SLURM_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
        SLURM_CHANNEL_PRODUCER_V01,
        components,
    )
    validator_payload = _component_manifest(
        SLURM_CHANNEL_VALIDATOR_SCHEMA_V01,
        SLURM_CHANNEL_VALIDATOR_V01,
        components,
    )
    source_payload = _source_payload(verified)
    binding = ChannelQualificationBinding(
        channel=SensorChannel.SLURM,
        producer=SLURM_CHANNEL_PRODUCER_V01,
        implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
        raw_schema=SLURM_RECONCILIATION_SCHEMA_V01,
        configuration_sha256=hashlib.sha256(configuration).hexdigest(),
        scope=SLURM_CHANNEL_SCOPE_V01,
        qualification_run_id=verified.result.run_id,
        validator=SLURM_CHANNEL_VALIDATOR_V01,
        validator_implementation_sha256=hashlib.sha256(
            validator_payload
        ).hexdigest(),
        source_evidence_sha256=hashlib.sha256(source_payload).hexdigest(),
        qualified=True,
        failure_codes=(),
    )
    files = {
        "slurm-channel-configuration.json": configuration,
        "slurm-channel-implementation.json": implementation_payload,
        "slurm-channel-qualification-source.json": source_payload,
        "slurm-channel-qualification.json": encode_channel_qualification_binding(
            binding
        ),
        "slurm-channel-validator.json": validator_payload,
    }
    manifest_payload = "".join(
        f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n"
        for name in sorted(files)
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
        for name, payload in files.items():
            _write_once(staging / name, payload)
        _write_once(staging / "SHA256SUMS", manifest_payload)
        os.rename(staging, output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return SlurmChannelBindingResult(
        configuration_path=output / "slurm-channel-configuration.json",
        implementation_path=output / "slurm-channel-implementation.json",
        validator_path=output / "slurm-channel-validator.json",
        qualification_binding_path=output / "slurm-channel-qualification.json",
        source_evidence_path=output / "slurm-channel-qualification-source.json",
        package_manifest_path=output / "SHA256SUMS",
        binding=binding,
        verified=verified,
    )
