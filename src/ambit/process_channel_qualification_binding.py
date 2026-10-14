"""Source-bind the qualified process-lifecycle implementation for production use."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .compatibility_manifest_materializer import (
    ChannelQualificationBinding,
    write_channel_qualification_binding,
)
from .process_sensor_boundary_analysis import (
    ProcessSensorBoundaryAnalysisError,
    analyze_process_boundary_campaign,
    read_process_boundary_analysis,
)
from .process_channel_preservation import (
    ProcessChannelPreservationError,
    process_campaign_manifest_bytes,
    verify_process_channel_preservation,
)
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorChannel
from .storage.json_process_sensor_calibration import read_calibration_provenance
from .storage.jsonl_process_sensor_records import PROCESS_SENSOR_JSONL_SCHEMA_V01


PROCESS_CHANNEL_CONFIGURATION_SCHEMA_V01 = (
    "ambit.process-channel-configuration/v0.1"
)
PROCESS_CHANNEL_IMPLEMENTATION_SCHEMA_V01 = (
    "ambit.process-channel-implementation/v0.1"
)
PROCESS_CHANNEL_IMPLEMENTATION_SCHEMA_V02 = (
    "ambit.process-channel-implementation/v0.2"
)
PROCESS_CHANNEL_VALIDATOR_SCHEMA_V01 = "ambit.process-channel-validator/v0.1"
PROCESS_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01 = (
    "ambit.process-channel-qualification-source/v0.1"
)
PROCESS_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V02 = (
    "ambit.process-channel-qualification-source/v0.2"
)
PROCESS_CHANNEL_PRODUCER_V01 = VersionedReference(
    "ambit-process-lifecycle-collector", "0.1"
)
PROCESS_CHANNEL_SCOPE_V01 = VersionedReference(
    "ambit-cgroup-v2-target-and-descendants", "0.1"
)
PROCESS_CHANNEL_VALIDATOR_V01 = VersionedReference(
    "ambit-process-boundary-qualification-validator", "0.1"
)
PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01 = 262_144
PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01 = 100_000

_IMPLEMENTATION_ROLES = (
    "bpf-object",
    "capture-materializer",
    "collector",
    "jsonl-codec",
    "outcome-codec",
    "record-schema",
    "runtime-coordinator",
    "runtime-linux",
)
_VALIDATOR_ROLES = (
    "boundary-analyzer", "boundary-validator", "calibration-codec", "campaign-codec"
)


class ProcessChannelQualificationBindingError(ValueError):
    """Raised when process qualification cannot admit an exact implementation."""


@dataclass(frozen=True)
class ProcessChannelImplementationSources:
    collector: Path
    bpf_object: Path
    record_schema: Path
    jsonl_codec: Path
    capture_materializer: Path
    runtime_coordinator: Path
    runtime_linux: Path
    outcome_codec: Path


@dataclass(frozen=True)
class ProcessChannelValidatorSources:
    boundary_analyzer: Path
    boundary_validator: Path
    calibration_codec: Path
    campaign_codec: Path


@dataclass(frozen=True)
class ProcessChannelBindingResult:
    configuration_path: Path
    implementation_path: Path
    validator_path: Path
    qualification_binding_path: Path
    source_evidence_path: Path
    package_manifest_path: Path
    binding: ChannelQualificationBinding


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, allow_nan=False, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _stable_file(path: Path, field: str) -> bytes:
    source = Path(path)
    if not source.is_absolute():
        raise ProcessChannelQualificationBindingError(
            f"{field} must be an absolute path"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
    except OSError as exc:
        raise ProcessChannelQualificationBindingError(
            f"{field} must be a readable regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ProcessChannelQualificationBindingError(
                f"{field} must be a regular file"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if not payload or (
        before.st_dev, before.st_ino, before.st_size,
        before.st_mtime_ns, before.st_ctime_ns,
    ) != (
        after.st_dev, after.st_ino, after.st_size,
        after.st_mtime_ns, after.st_ctime_ns,
    ):
        raise ProcessChannelQualificationBindingError(
            f"{field} is empty or changed while being read"
        )
    return payload


def _sha256(path: Path, field: str) -> str:
    return hashlib.sha256(_stable_file(path, field)).hexdigest()


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _component_manifest(
    schema: str, identity: VersionedReference, components: dict[str, Path]
) -> bytes:
    return _canonical(
        {
            "schema_version": schema,
            "identity": {
                "identifier": identity.identifier,
                "version": identity.version,
            },
            "components": [
                {"role": role, "sha256": _sha256(components[role], role)}
                for role in sorted(components)
            ],
        }
    )


def process_channel_configuration_v01() -> bytes:
    """Return the exact process collector profile admitted by Phase B."""

    return _canonical(
        {
            "schema_version": PROCESS_CHANNEL_CONFIGURATION_SCHEMA_V01,
            "event_kinds": ["exec", "exit", "fork"],
            "scope_match": "target_and_descendants",
            "ring_capacity_bytes": PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01,
            "drain_interval_microseconds": (
                PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
            ),
        }
    )


def materialize_process_channel_qualification_binding(
    *,
    campaign_root: Path,
    analysis_path: Path,
    preservation_root: Path,
    implementation: ProcessChannelImplementationSources,
    validator: ProcessChannelValidatorSources,
    destination: Path,
) -> ProcessChannelBindingResult:
    """Recompute Phase-B qualification and atomically publish its channel binding."""

    campaign = Path(campaign_root)
    output = Path(destination)
    if (
        not campaign.is_absolute() or campaign.is_symlink() or not campaign.is_dir()
    ):
        raise ProcessChannelQualificationBindingError(
            "campaign_root must be an absolute real directory"
        )
    if not output.is_absolute():
        raise ProcessChannelQualificationBindingError(
            "destination must be an absolute path"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProcessChannelQualificationBindingError(
            "destination parent must be a real directory"
        )
    analysis_payload = _stable_file(analysis_path, "boundary analysis")
    try:
        preservation = verify_process_channel_preservation(
            Path(preservation_root), campaign.name
        )
        current_campaign_manifest_sha256 = hashlib.sha256(
            process_campaign_manifest_bytes(campaign)
        ).hexdigest()
        if (
            preservation.campaign_manifest_sha256
            != current_campaign_manifest_sha256
            or preservation.analysis_sha256
            != hashlib.sha256(analysis_payload).hexdigest()
        ):
            raise ProcessChannelQualificationBindingError(
                "live process qualification sources disagree with preservation"
            )
        parsed_analysis = json.loads(analysis_payload)
        if _canonical(parsed_analysis) != analysis_payload:
            raise ProcessChannelQualificationBindingError(
                "boundary analysis must be canonical"
            )
        published = read_process_boundary_analysis(analysis_path)
        recomputed = analyze_process_boundary_campaign(campaign)
    except ProcessChannelQualificationBindingError:
        raise
    except (
        OSError,
        ValueError,
        ProcessChannelPreservationError,
        ProcessSensorBoundaryAnalysisError,
    ) as exc:
        raise ProcessChannelQualificationBindingError(
            "boundary qualification failed validation"
        ) from exc
    if published != recomputed:
        raise ProcessChannelQualificationBindingError(
            "boundary analysis disagrees with sealed campaign"
        )
    selected = recomputed.selected_setting
    if (
        selected is None
        or selected.ring_capacity_bytes != PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01
        or selected.drain_interval_microseconds
        != PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
        or len(recomputed.runs) != 180
    ):
        raise ProcessChannelQualificationBindingError(
            "boundary campaign did not select the frozen production profile"
        )

    collector_sha = _sha256(implementation.collector, "collector")
    bpf_sha = _sha256(implementation.bpf_object, "bpf-object")
    nodes: set[str] = set()
    boots: set[str] = set()
    for row in recomputed.runs:
        path = campaign / "runs" / row.run_id / "raw/provenance.json"
        try:
            provenance = read_calibration_provenance(path)
        except (OSError, ValueError) as exc:
            raise ProcessChannelQualificationBindingError(
                f"run provenance is invalid: {row.run_id}"
            ) from exc
        if provenance.run_id != row.run_id:
            raise ProcessChannelQualificationBindingError(
                f"run provenance identity disagrees: {row.run_id}"
            )
        if provenance.collector_sha256 != collector_sha:
            raise ProcessChannelQualificationBindingError(
                "collector does not match campaign provenance"
            )
        if provenance.bpf_object_sha256 != bpf_sha:
            raise ProcessChannelQualificationBindingError(
                "BPF object does not match campaign provenance"
            )
        if provenance.cluster_name != "white-lion":
            raise ProcessChannelQualificationBindingError(
                "campaign cluster is outside the qualified scope"
            )
        if (
            provenance.node_name != "white-lion-node3"
            or provenance.kernel_release != "5.15.0-194-generic"
        ):
            raise ProcessChannelQualificationBindingError(
                "campaign platform is outside the qualified scope"
            )
        nodes.add(provenance.node_name)
        boots.add(provenance.boot_id)

    implementation_components = {
        "collector": implementation.collector,
        "bpf-object": implementation.bpf_object,
        "record-schema": implementation.record_schema,
        "jsonl-codec": implementation.jsonl_codec,
        "capture-materializer": implementation.capture_materializer,
        "runtime-coordinator": implementation.runtime_coordinator,
        "runtime-linux": implementation.runtime_linux,
        "outcome-codec": implementation.outcome_codec,
    }
    validator_components = {
        "boundary-analyzer": validator.boundary_analyzer,
        "boundary-validator": validator.boundary_validator,
        "calibration-codec": validator.calibration_codec,
        "campaign-codec": validator.campaign_codec,
    }
    assert tuple(sorted(implementation_components)) == _IMPLEMENTATION_ROLES
    assert tuple(sorted(validator_components)) == _VALIDATOR_ROLES
    configuration_payload = process_channel_configuration_v01()
    implementation_payload = _component_manifest(
        PROCESS_CHANNEL_IMPLEMENTATION_SCHEMA_V02,
        PROCESS_CHANNEL_PRODUCER_V01,
        implementation_components,
    )
    validator_payload = _component_manifest(
        PROCESS_CHANNEL_VALIDATOR_SCHEMA_V01,
        PROCESS_CHANNEL_VALIDATOR_V01,
        validator_components,
    )
    source_payload = _canonical(
        {
            "schema_version": PROCESS_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V02,
            "campaign_id": recomputed.campaign_id,
            "campaign_plan_sha256": recomputed.campaign_plan_sha256,
            "boundary_selection_sha256": recomputed.boundary_selection_sha256,
            "boundary_outcome_sha256": recomputed.boundary_outcome_sha256,
            "analysis_sha256": hashlib.sha256(analysis_payload).hexdigest(),
            "preservation_archive_sha256": preservation.archive_sha256,
            "preservation_campaign_manifest_sha256": (
                preservation.campaign_manifest_sha256
            ),
            "preservation_manifest_sha256": (
                preservation.preservation_manifest_sha256
            ),
            "collector_sha256": collector_sha,
            "bpf_object_sha256": bpf_sha,
            "runs": len(recomputed.runs),
            "nodes": sorted(nodes),
            "boot_ids": sorted(boots),
            "selected_setting": {
                "ring_capacity_bytes": selected.ring_capacity_bytes,
                "drain_interval_microseconds": (
                    selected.drain_interval_microseconds
                ),
            },
        }
    )
    binding = ChannelQualificationBinding(
        channel=SensorChannel.PROCESS_LIFECYCLE,
        producer=PROCESS_CHANNEL_PRODUCER_V01,
        implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
        raw_schema=PROCESS_SENSOR_JSONL_SCHEMA_V01,
        configuration_sha256=hashlib.sha256(configuration_payload).hexdigest(),
        scope=PROCESS_CHANNEL_SCOPE_V01,
        qualification_run_id=recomputed.campaign_id,
        validator=PROCESS_CHANNEL_VALIDATOR_V01,
        validator_implementation_sha256=hashlib.sha256(validator_payload).hexdigest(),
        source_evidence_sha256=hashlib.sha256(source_payload).hexdigest(),
        qualified=True,
        failure_codes=(),
    )
    staging = Path(
        tempfile.mkdtemp(
            dir=output.parent, prefix=f".{output.name}.", suffix=".partial"
        )
    )
    os.chmod(staging, 0o700)
    payloads = {
        "process-channel-configuration.json": configuration_payload,
        "process-channel-implementation.json": implementation_payload,
        "process-channel-qualification-source.json": source_payload,
        "process-channel-validator.json": validator_payload,
    }
    try:
        for name, payload in payloads.items():
            _write(staging / name, payload)
        qualification_path = staging / "process-channel-qualification.json"
        write_channel_qualification_binding(qualification_path, binding)
        names = tuple(payloads) + (qualification_path.name,)
        manifest = "".join(
            f"{_sha256(staging / name, name)}  {name}\n"
            for name in sorted(names)
        ).encode("ascii")
        _write(staging / "SHA256SUMS", manifest)
        os.rename(staging, output)
    except BaseException:
        for path in staging.iterdir():
            path.unlink(missing_ok=True)
        staging.rmdir()
        raise
    return ProcessChannelBindingResult(
        configuration_path=output / "process-channel-configuration.json",
        implementation_path=output / "process-channel-implementation.json",
        validator_path=output / "process-channel-validator.json",
        qualification_binding_path=output / "process-channel-qualification.json",
        source_evidence_path=output / "process-channel-qualification-source.json",
        package_manifest_path=output / "SHA256SUMS",
        binding=binding,
    )
