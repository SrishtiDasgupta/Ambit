"""Bind one sealed filesystem campaign to the complete channel implementation.

The native collector is not the whole filesystem sensor.  This boundary creates
canonical manifests for the BPF/native producer, strict ABI decoder, finalizer,
JSONL codec, and qualification validator before it emits the generic channel
qualification binding used by the compatibility-manifest materializer.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .compatibility_manifest_materializer import (
    ChannelQualificationBinding,
    write_channel_qualification_binding,
)
from .filesystem_sensor_qualification_campaign import (
    FilesystemQualificationCampaignError,
    verify_filesystem_qualification_campaign,
)
from .schemas.filesystem_sensor_qualification import (
    FilesystemQualificationDisposition,
)
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorChannel
from .storage.json_filesystem_sensor_qualification import (
    read_filesystem_qualification_campaign_outcome,
)
from .storage.jsonl_filesystem_sensor_records import (
    FILESYSTEM_SENSOR_JSONL_SCHEMA_V01,
)


FILESYSTEM_CHANNEL_CONFIGURATION_SCHEMA_V01 = (
    "ambit.filesystem-channel-configuration/v0.1"
)
FILESYSTEM_CHANNEL_IMPLEMENTATION_SCHEMA_V01 = (
    "ambit.filesystem-channel-implementation/v0.1"
)
FILESYSTEM_CHANNEL_IMPLEMENTATION_SCHEMA_V02 = (
    "ambit.filesystem-channel-implementation/v0.2"
)
FILESYSTEM_CHANNEL_VALIDATOR_SCHEMA_V01 = "ambit.filesystem-channel-validator/v0.1"
FILESYSTEM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01 = (
    "ambit.filesystem-channel-qualification-source/v0.1"
)
FILESYSTEM_CHANNEL_PRODUCER_V01 = VersionedReference(
    "ambit-filesystem-open-collector", "0.1"
)
FILESYSTEM_CHANNEL_SCOPE_V01 = VersionedReference(
    "ambit-cgroup-v2-target-and-descendants", "0.1"
)
FILESYSTEM_CHANNEL_VALIDATOR_V01 = VersionedReference(
    "ambit-filesystem-qualification-validator", "0.1"
)
FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01 = 262_144
FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01 = 1_000

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_IMPLEMENTATION_ROLES = (
    "abi-decoder",
    "bpf-object",
    "capture-finalizer",
    "capture-materializer",
    "collector",
    "jsonl-codec",
    "outcome-codec",
    "record-schema",
    "runtime-coordinator",
    "runtime-linux",
)
_VALIDATOR_ROLES = (
    "campaign-verifier",
    "cell-validator",
    "qualification-codec",
    "qualification-schema",
)
_PROVENANCE_FIELDS = {
    "schema",
    "run_id",
    "node",
    "cells",
    "collector_sha256",
    "bpf_object_sha256",
    "workload_sha256",
    "cgroup_probe_sha256",
    "bpftool_sha256",
    "python_sha256",
}


class FilesystemChannelQualificationBindingError(ValueError):
    """Raised when qualified evidence cannot bind the complete channel stack."""


@dataclass(frozen=True)
class FilesystemChannelImplementationSources:
    collector: Path
    bpf_object: Path
    abi_decoder: Path
    capture_finalizer: Path
    capture_materializer: Path
    jsonl_codec: Path
    outcome_codec: Path
    record_schema: Path
    runtime_coordinator: Path
    runtime_linux: Path


@dataclass(frozen=True)
class FilesystemChannelValidatorSources:
    campaign_verifier: Path
    cell_validator: Path
    qualification_schema: Path
    qualification_codec: Path


@dataclass(frozen=True)
class FilesystemChannelBindingResult:
    configuration_path: Path
    implementation_path: Path
    validator_path: Path
    qualification_binding_path: Path
    package_manifest_path: Path
    source_evidence_path: Path
    binding: ChannelQualificationBinding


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


def _stable_file(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    source = Path(path)
    if not source.is_absolute():
        raise FilesystemChannelQualificationBindingError(
            f"{field} must be an absolute path"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
    except OSError as exc:
        raise FilesystemChannelQualificationBindingError(
            f"{field} must be a readable regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise FilesystemChannelQualificationBindingError(
                f"{field} must be a regular file"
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
    ):
        raise FilesystemChannelQualificationBindingError(
            f"{field} changed while it was read"
        )
    if not payload and not allow_empty:
        raise FilesystemChannelQualificationBindingError(f"{field} must not be empty")
    return payload


def _sha256(path: Path, field: str, *, allow_empty: bool = False) -> str:
    return hashlib.sha256(
        _stable_file(path, field, allow_empty=allow_empty)
    ).hexdigest()


def _write_once(path: Path, payload: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    if not path.parent.is_dir() or path.parent.is_symlink():
        raise FilesystemChannelQualificationBindingError(
            "binding destination parent must be a real directory"
        )
    descriptor, name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".partial",
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _manifest_entries(root: Path) -> dict[str, str]:
    manifest_path = root / "SHA256SUMS"
    payload = _stable_file(manifest_path, "campaign SHA256SUMS")
    declared: dict[str, str] = {}
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise FilesystemChannelQualificationBindingError(
            "campaign SHA256SUMS must be ASCII"
        ) from exc
    for line in lines:
        parts = line.split("  ", 1)
        if len(parts) != 2 or not _DIGEST.fullmatch(parts[0]):
            raise FilesystemChannelQualificationBindingError(
                "campaign SHA256SUMS is invalid"
            )
        raw_name = parts[1][2:] if parts[1].startswith("./") else parts[1]
        relative = PurePosixPath(raw_name)
        if (
            not raw_name
            or relative.is_absolute()
            or ".." in relative.parts
            or "." in relative.parts
            or str(relative) != raw_name
            or raw_name in declared
            or raw_name == "SHA256SUMS"
        ):
            raise FilesystemChannelQualificationBindingError(
                "campaign SHA256SUMS contains an unsafe path"
            )
        declared[raw_name] = parts[0]

    observed: dict[str, Path] = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise FilesystemChannelQualificationBindingError(
                "campaign contains a symbolic link"
            )
        if path.name == "SHA256SUMS":
            continue
        if path.is_file():
            observed[path.relative_to(root).as_posix()] = path
        elif not path.is_dir():
            raise FilesystemChannelQualificationBindingError(
                "campaign contains an unsafe entry"
            )
    if set(declared) != set(observed):
        raise FilesystemChannelQualificationBindingError(
            "campaign SHA256SUMS does not cover the complete campaign"
        )
    for name, path in observed.items():
        if (
            _sha256(path, f"campaign artifact {name}", allow_empty=True)
            != declared[name]
        ):
            raise FilesystemChannelQualificationBindingError(
                f"campaign artifact digest disagrees: {name}"
            )
    return declared


def _qualification_source(
    root: Path,
    *,
    campaign_id: str,
    node_name: str,
    matrix_sha256: str,
    cell_ids: tuple[str, ...],
) -> bytes:
    return _canonical(
        {
            "schema_version": FILESYSTEM_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
            "campaign_id": campaign_id,
            "node_name": node_name,
            "matrix_sha256": matrix_sha256,
            "campaign_manifest_sha256": _sha256(
                root / "SHA256SUMS", "campaign SHA256SUMS"
            ),
            "campaign_outcome_sha256": _sha256(
                root / "campaign-outcome.json", "campaign outcome"
            ),
            "cell_manifests": [
                {
                    "cell_id": cell_id,
                    "sha256": _sha256(
                        root / cell_id / "SHA256SUMS",
                        f"{cell_id} SHA256SUMS",
                    ),
                }
                for cell_id in cell_ids
            ],
        }
    )


def _provenance(root: Path) -> dict[str, str]:
    payload = _stable_file(root / "campaign-provenance.txt", "campaign provenance")
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise FilesystemChannelQualificationBindingError(
            "campaign provenance must be ASCII"
        ) from exc
    values: dict[str, str] = {}
    for line in lines:
        parts = line.split("=", 1)
        if len(parts) != 2 or not parts[0] or not parts[1] or parts[0] in values:
            raise FilesystemChannelQualificationBindingError(
                "campaign provenance is invalid"
            )
        values[parts[0]] = parts[1]
    if set(values) != _PROVENANCE_FIELDS:
        raise FilesystemChannelQualificationBindingError(
            "campaign provenance fields are invalid"
        )
    for field in (
        "collector_sha256",
        "bpf_object_sha256",
        "workload_sha256",
        "cgroup_probe_sha256",
        "bpftool_sha256",
        "python_sha256",
    ):
        if not _DIGEST.fullmatch(values[field]):
            raise FilesystemChannelQualificationBindingError(
                f"campaign provenance {field} is invalid"
            )
    if values["cells"] != "29":
        raise FilesystemChannelQualificationBindingError(
            "campaign provenance cell count is invalid"
        )
    return values


def _component_manifest(
    *, schema_version: str, identity: VersionedReference, components: dict[str, Path]
) -> bytes:
    return _canonical(
        {
            "schema_version": schema_version,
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


def filesystem_channel_configuration_v01() -> bytes:
    """Return the canonical job-wide filesystem configuration qualified by v0.1."""

    return _canonical(
        {
            "schema_version": FILESYSTEM_CHANNEL_CONFIGURATION_SCHEMA_V01,
            "operation_kinds": ["openat"],
            "ring_capacity_bytes": FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01,
            "drain_interval_microseconds": (
                FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
            ),
            "scope_match": "target-and-descendants",
        }
    )


def materialize_filesystem_channel_qualification_binding(
    *,
    campaign_root: Path,
    implementation: FilesystemChannelImplementationSources,
    validator: FilesystemChannelValidatorSources,
    destination: Path,
) -> FilesystemChannelBindingResult:
    """Verify a sealed campaign and publish one complete channel binding package."""

    root = Path(campaign_root)
    output = Path(destination)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise FilesystemChannelQualificationBindingError(
            "campaign_root must be an absolute real directory"
        )
    if not output.is_absolute():
        raise FilesystemChannelQualificationBindingError(
            "destination must be an absolute path"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise FilesystemChannelQualificationBindingError(
            "destination parent must be a real directory"
        )

    _manifest_entries(root)
    provenance = _provenance(root)
    campaign_id = provenance["run_id"]
    node_name = provenance["node"]
    observed_outcome = read_filesystem_qualification_campaign_outcome(
        root / "campaign-outcome.json"
    )
    try:
        verified_outcome = verify_filesystem_qualification_campaign(
            campaign_root=root,
            campaign_id=campaign_id,
            node_name=node_name,
        )
    except FilesystemQualificationCampaignError as exc:
        raise FilesystemChannelQualificationBindingError(
            "campaign semantic verification failed"
        ) from exc
    if observed_outcome != verified_outcome:
        raise FilesystemChannelQualificationBindingError(
            "published campaign outcome disagrees with sealed cell evidence"
        )
    if (
        observed_outcome.disposition is not FilesystemQualificationDisposition.PASS
        or observed_outcome.failures
    ):
        raise FilesystemChannelQualificationBindingError(
            "campaign is not qualified"
        )

    implementation_components = {
        "collector": implementation.collector,
        "bpf-object": implementation.bpf_object,
        "abi-decoder": implementation.abi_decoder,
        "capture-finalizer": implementation.capture_finalizer,
        "capture-materializer": implementation.capture_materializer,
        "jsonl-codec": implementation.jsonl_codec,
        "outcome-codec": implementation.outcome_codec,
        "record-schema": implementation.record_schema,
        "runtime-coordinator": implementation.runtime_coordinator,
        "runtime-linux": implementation.runtime_linux,
    }
    if tuple(sorted(implementation_components)) != _IMPLEMENTATION_ROLES:
        raise AssertionError("filesystem implementation role set changed")
    collector_sha256 = _sha256(implementation.collector, "collector")
    bpf_object_sha256 = _sha256(implementation.bpf_object, "bpf-object")
    if collector_sha256 != provenance["collector_sha256"]:
        raise FilesystemChannelQualificationBindingError(
            "collector does not match campaign provenance"
        )
    if bpf_object_sha256 != provenance["bpf_object_sha256"]:
        raise FilesystemChannelQualificationBindingError(
            "BPF object does not match campaign provenance"
        )

    validator_components = {
        "campaign-verifier": validator.campaign_verifier,
        "cell-validator": validator.cell_validator,
        "qualification-schema": validator.qualification_schema,
        "qualification-codec": validator.qualification_codec,
    }
    if tuple(sorted(validator_components)) != _VALIDATOR_ROLES:
        raise AssertionError("filesystem validator role set changed")

    configuration_payload = filesystem_channel_configuration_v01()
    implementation_payload = _component_manifest(
        schema_version=FILESYSTEM_CHANNEL_IMPLEMENTATION_SCHEMA_V02,
        identity=FILESYSTEM_CHANNEL_PRODUCER_V01,
        components=implementation_components,
    )
    validator_payload = _component_manifest(
        schema_version=FILESYSTEM_CHANNEL_VALIDATOR_SCHEMA_V01,
        identity=FILESYSTEM_CHANNEL_VALIDATOR_V01,
        components=validator_components,
    )
    qualification_source_payload = _qualification_source(
        root,
        campaign_id=campaign_id,
        node_name=node_name,
        matrix_sha256=observed_outcome.matrix_sha256,
        cell_ids=tuple(item.cell_id for item in observed_outcome.result_bindings),
    )
    binding = ChannelQualificationBinding(
        channel=SensorChannel.FILESYSTEM,
        producer=FILESYSTEM_CHANNEL_PRODUCER_V01,
        implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
        raw_schema=FILESYSTEM_SENSOR_JSONL_SCHEMA_V01,
        configuration_sha256=hashlib.sha256(configuration_payload).hexdigest(),
        scope=FILESYSTEM_CHANNEL_SCOPE_V01,
        qualification_run_id=campaign_id,
        validator=FILESYSTEM_CHANNEL_VALIDATOR_V01,
        validator_implementation_sha256=hashlib.sha256(
            validator_payload
        ).hexdigest(),
        source_evidence_sha256=hashlib.sha256(
            qualification_source_payload
        ).hexdigest(),
        qualified=True,
        failure_codes=(),
    )
    staging = Path(
        tempfile.mkdtemp(
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".partial",
        )
    )
    os.chmod(staging, 0o700)
    artifact_names = (
        "filesystem-channel-configuration.json",
        "filesystem-channel-implementation.json",
        "filesystem-channel-qualification-source.json",
        "filesystem-channel-validator.json",
        "filesystem-channel-qualification.json",
    )
    names = artifact_names + ("SHA256SUMS",)
    try:
        _write_once(staging / artifact_names[0], configuration_payload)
        _write_once(staging / artifact_names[1], implementation_payload)
        _write_once(staging / artifact_names[2], qualification_source_payload)
        _write_once(staging / artifact_names[3], validator_payload)
        write_channel_qualification_binding(staging / artifact_names[4], binding)
        package_manifest = "".join(
            f"{_sha256(staging / name, name)}  {name}\n"
            for name in sorted(artifact_names)
        ).encode("ascii")
        _write_once(staging / "SHA256SUMS", package_manifest)
        os.rename(staging, output)
    except BaseException:
        for name in names:
            (staging / name).unlink(missing_ok=True)
        try:
            staging.rmdir()
        except FileNotFoundError:
            pass
        raise
    configuration_path = output / artifact_names[0]
    implementation_path = output / artifact_names[1]
    source_evidence_path = output / artifact_names[2]
    validator_path = output / artifact_names[3]
    qualification_path = output / artifact_names[4]
    return FilesystemChannelBindingResult(
        configuration_path=configuration_path,
        implementation_path=implementation_path,
        validator_path=validator_path,
        qualification_binding_path=qualification_path,
        package_manifest_path=output / "SHA256SUMS",
        source_evidence_path=source_evidence_path,
        binding=binding,
    )
