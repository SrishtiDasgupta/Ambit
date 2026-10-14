"""Bind qualified production-network evidence to its exact implementation stack."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass, fields
from pathlib import Path, PurePosixPath

from .compatibility_manifest_materializer import (
    ChannelQualificationBinding,
    write_channel_qualification_binding,
)
from .network_channel_lifecycle_campaign import (
    NetworkChannelLifecycleCampaignError,
    verify_network_channel_lifecycle_campaign,
)
from .network_channel_preservation import (
    NetworkChannelPreservationError,
    verify_network_channel_preservation,
)
from .network_channel_qualification_verifier import (
    NetworkChannelQualificationVerificationError,
    verify_network_channel_qualification,
)
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorChannel
from .storage.jsonl_network_sensor_records import NETWORK_SENSOR_JSONL_SCHEMA_V02


NETWORK_CHANNEL_CONFIGURATION_SCHEMA_V01 = "ambit.network-channel-configuration/v0.1"
NETWORK_CHANNEL_IMPLEMENTATION_SCHEMA_V01 = "ambit.network-channel-implementation/v0.1"
NETWORK_CHANNEL_VALIDATOR_SCHEMA_V01 = "ambit.network-channel-validator/v0.1"
NETWORK_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01 = (
    "ambit.network-channel-qualification-source/v0.1"
)
NETWORK_CHANNEL_PRODUCER_V01 = VersionedReference("ambit-network-channel", "0.1")
NETWORK_CHANNEL_SCOPE_V01 = VersionedReference(
    "ambit-cgroup-v2-exact-and-dns-subject", "0.1"
)
NETWORK_CHANNEL_VALIDATOR_V01 = VersionedReference(
    "ambit-network-channel-qualification-validator", "0.1"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_NATIVE_BINDINGS = {
    "lifecycle-collector": "ambit-network-lifecycle-transfer-collector-v01",
    "lifecycle-bpf": "network_socket_transfer_v03.bpf.o",
    "connect-collector": "ambit-network-connect-shutdown-collector-v01",
    "connect-bpf": "network_socket_shutdown_v03.bpf.o",
    "dns-collector": "ambit-network-dns-collector-v01",
    "dns-bpf": "network_dns_calibration_v01.bpf.o",
}
_SOURCE_BINDINGS = {
    "capture-finalizer": "src/ambit/network_channel_capture.py",
    "capture-materializer": "src/ambit/network_channel_capture_run.py",
    "runtime-coordinator": "src/ambit/network_channel_runtime.py",
    "runtime-linux": "src/ambit/network_channel_runtime_linux.py",
    "socket-decoder": "src/ambit/network_socket_operation_v03.py",
    "dns-decoder": "src/ambit/network_dns_calibration_capture.py",
    "dns-projector": "src/ambit/network_dns_packet_projection.py",
    "record-schema": "src/ambit/schemas/network_sensor_records.py",
    "jsonl-codec": "src/ambit/storage/jsonl_network_sensor_records.py",
    "outcome-codec": "src/ambit/storage/json_sensor_bundle.py",
}
_VALIDATOR_BINDINGS = {
    "qualification-semantics": "src/ambit/network_channel_qualification.py",
    "qualification-verifier": "src/ambit/network_channel_qualification_verifier.py",
    "lifecycle-semantics": "src/ambit/network_channel_lifecycle_qualification.py",
    "lifecycle-campaign-verifier": "src/ambit/network_channel_lifecycle_campaign.py",
    "preservation-verifier": "src/ambit/network_channel_preservation.py",
}


class NetworkChannelQualificationBindingError(ValueError):
    """Raised when evidence cannot bind the complete production network stack."""


@dataclass(frozen=True)
class NetworkChannelImplementationSources:
    lifecycle_collector: Path
    lifecycle_bpf: Path
    connect_collector: Path
    connect_bpf: Path
    dns_collector: Path
    dns_bpf: Path
    capture_finalizer: Path
    capture_materializer: Path
    runtime_coordinator: Path
    runtime_linux: Path
    socket_decoder: Path
    dns_decoder: Path
    dns_projector: Path
    record_schema: Path
    jsonl_codec: Path
    outcome_codec: Path


@dataclass(frozen=True)
class NetworkChannelValidatorSources:
    qualification_semantics: Path
    qualification_verifier: Path
    lifecycle_semantics: Path
    lifecycle_campaign_verifier: Path
    preservation_verifier: Path


@dataclass(frozen=True)
class NetworkChannelBindingResult:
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
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _stable_file(path: Path, field: str) -> bytes:
    source = Path(path)
    if not source.is_absolute():
        raise NetworkChannelQualificationBindingError(f"{field} must be absolute")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
        try:
            before = os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
                raise OSError("unsafe source")
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelQualificationBindingError(
            f"{field} must be a readable non-empty regular file"
        ) from exc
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
        raise NetworkChannelQualificationBindingError(f"{field} changed while read")
    return payload


def _sha256(path: Path, field: str) -> str:
    return hashlib.sha256(_stable_file(path, field)).hexdigest()


def _directory(path: Path, field: str) -> Path:
    value = Path(path)
    if not value.is_absolute() or value.is_symlink() or not value.is_dir():
        raise NetworkChannelQualificationBindingError(
            f"{field} must be an absolute real directory"
        )
    return value


def _key_values(payload: bytes, field: str) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise NetworkChannelQualificationBindingError(f"{field} must be ASCII") from exc
    values: dict[str, str] = {}
    for line in lines:
        parts = line.split("=", 1)
        if len(parts) != 2 or not parts[0] or not parts[1] or parts[0] in values:
            raise NetworkChannelQualificationBindingError(f"{field} is invalid")
        values[parts[0]] = parts[1]
    return values


def _source_manifest(payload: bytes) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise NetworkChannelQualificationBindingError(
            "runtime source manifest must be ASCII"
        ) from exc
    values: dict[str, str] = {}
    for line in lines:
        parts = line.split("  ", 1)
        if len(parts) != 2 or _DIGEST.fullmatch(parts[0]) is None:
            raise NetworkChannelQualificationBindingError(
                "runtime source manifest is invalid"
            )
        name = parts[1][2:] if parts[1].startswith("./") else parts[1]
        relative = PurePosixPath(name)
        if (
            not name
            or relative.is_absolute()
            or ".." in relative.parts
            or "." in relative.parts
            or str(relative) != name
            or name in values
        ):
            raise NetworkChannelQualificationBindingError(
                "runtime source manifest path is unsafe"
            )
        values[name] = parts[0]
    return values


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
                {"role": role, "sha256": _sha256(path, role)}
                for role, path in sorted(components.items())
            ],
        }
    )


def _write_once(path: Path, payload: bytes) -> None:
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    descriptor, name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".partial"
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


def network_channel_configuration_v01() -> bytes:
    """Return the exact combined-network configuration admitted by this binding."""

    return _canonical(
        {
            "schema_version": NETWORK_CHANNEL_CONFIGURATION_SCHEMA_V01,
            "component_roles": [
                "dns",
                "socket-connect-shutdown",
                "socket-lifecycle-transfer",
            ],
            "operation_kinds": [
                "accept",
                "bind",
                "connect",
                "listen",
                "name-resolution",
                "receive",
                "send",
                "shutdown",
            ],
            "scope_match": "exact",
            "dns_attribution": "exact-subject",
            "readiness_gate": "all-components-ready",
            "shutdown_gate": "signal-drain-wait",
        }
    )


def materialize_network_channel_qualification_binding(
    *,
    clean_root: Path,
    lifecycle_root: Path,
    clean_preservation_root: Path,
    lifecycle_preservation_root: Path,
    lifecycle_run_id: str,
    implementation: NetworkChannelImplementationSources,
    validator: NetworkChannelValidatorSources,
    destination: Path,
) -> NetworkChannelBindingResult:
    """Verify and atomically bind clean, lifecycle, and preservation evidence."""

    clean = _directory(clean_root, "clean_root")
    lifecycle = _directory(lifecycle_root, "lifecycle_root")
    clean_preservation = _directory(clean_preservation_root, "clean_preservation_root")
    lifecycle_preservation = _directory(
        lifecycle_preservation_root, "lifecycle_preservation_root"
    )
    output = Path(destination)
    if not output.is_absolute():
        raise NetworkChannelQualificationBindingError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise NetworkChannelQualificationBindingError(
            "destination parent must be a real directory"
        )
    if not isinstance(lifecycle_run_id, str) or not lifecycle_run_id.strip():
        raise NetworkChannelQualificationBindingError("lifecycle run ID is invalid")

    try:
        clean_verified = verify_network_channel_qualification(clean)
        lifecycle_verified = verify_network_channel_lifecycle_campaign(
            lifecycle, lifecycle_run_id
        )
        clean_preserved = verify_network_channel_preservation(
            clean_preservation, "clean", clean_verified.run_id
        )
        lifecycle_preserved = verify_network_channel_preservation(
            lifecycle_preservation, "lifecycle", lifecycle_run_id
        )
    except (
        NetworkChannelQualificationVerificationError,
        NetworkChannelLifecycleCampaignError,
        NetworkChannelPreservationError,
    ) as exc:
        raise NetworkChannelQualificationBindingError(
            "network qualification source verification failed"
        ) from exc
    if (
        clean_preserved.run_id != clean_verified.run_id
        or clean_preserved.kind != "clean"
        or lifecycle_preserved.run_id != lifecycle_verified.run_id
        or lifecycle_preserved.kind != "lifecycle"
        or clean_preserved.source_manifest_sha256
        != _sha256(clean / "SHA256SUMS", "clean SHA256SUMS")
        or lifecycle_preserved.source_manifest_sha256
        != _sha256(lifecycle / "SHA256SUMS", "lifecycle SHA256SUMS")
        or clean_preserved.node_name != lifecycle_verified.node_name
        or lifecycle_preserved.node_name != lifecycle_verified.node_name
    ):
        raise NetworkChannelQualificationBindingError(
            "qualification and preservation identity disagree"
        )

    native_components = {
        name.replace("_", "-"): getattr(implementation, name)
        for name in (
            "lifecycle_collector",
            "lifecycle_bpf",
            "connect_collector",
            "connect_bpf",
            "dns_collector",
            "dns_bpf",
        )
    }
    source_components = {
        name.replace("_", "-"): getattr(implementation, name)
        for name in (
            "capture_finalizer",
            "capture_materializer",
            "runtime_coordinator",
            "runtime_linux",
            "socket_decoder",
            "dns_decoder",
            "dns_projector",
            "record_schema",
            "jsonl_codec",
            "outcome_codec",
        )
    }
    validator_components = {
        item.name.replace("_", "-"): getattr(validator, item.name)
        for item in fields(validator)
    }
    build_values = _key_values(
        _stable_file(clean / "build-provenance.txt", "build provenance"),
        "build provenance",
    )
    for role, artifact_name in _NATIVE_BINDINGS.items():
        expected = build_values.get(f"{artifact_name}_sha256")
        if expected != _sha256(native_components[role], role):
            raise NetworkChannelQualificationBindingError(
                f"{role} does not match build provenance"
            )
    source_values = _source_manifest(
        _stable_file(clean / "runtime-source-SHA256SUMS", "runtime source manifest")
    )
    for role, expected_name in {**_SOURCE_BINDINGS, **_VALIDATOR_BINDINGS}.items():
        path = (source_components | validator_components)[role]
        if source_values.get(expected_name) != _sha256(path, role):
            raise NetworkChannelQualificationBindingError(
                f"{role} does not match runtime source manifest"
            )

    implementation_payload = _component_manifest(
        NETWORK_CHANNEL_IMPLEMENTATION_SCHEMA_V01,
        NETWORK_CHANNEL_PRODUCER_V01,
        native_components | source_components,
    )
    validator_payload = _component_manifest(
        NETWORK_CHANNEL_VALIDATOR_SCHEMA_V01,
        NETWORK_CHANNEL_VALIDATOR_V01,
        validator_components,
    )
    configuration_payload = network_channel_configuration_v01()
    source_payload = _canonical(
        {
            "schema_version": NETWORK_CHANNEL_QUALIFICATION_SOURCE_SCHEMA_V01,
            "clean": {
                "run_id": clean_verified.run_id,
                "events": clean_verified.event_count,
                "manifest_sha256": clean_verified.manifest_sha256,
                "outer_manifest_sha256": clean_preserved.source_manifest_sha256,
                "qualification_result_sha256": _sha256(
                    clean / "qualification-result.json", "clean qualification result"
                ),
                "build_provenance_sha256": _sha256(
                    clean / "build-provenance.txt", "build provenance"
                ),
                "runtime_source_manifest_sha256": _sha256(
                    clean / "runtime-source-SHA256SUMS", "runtime source manifest"
                ),
            },
            "lifecycle": {
                "run_id": lifecycle_verified.run_id,
                "node_name": lifecycle_verified.node_name,
                "scenarios": len(lifecycle_verified.scenarios),
                "manifest_sha256": lifecycle_verified.manifest_sha256,
                "provenance_sha256": _sha256(
                    lifecycle / "campaign-provenance.txt", "lifecycle provenance"
                ),
            },
            "preservation": {
                "clean": {
                    "archive_sha256": clean_preserved.archive_sha256,
                    "source_manifest_sha256": clean_preserved.source_manifest_sha256,
                    "manifest_sha256": clean_preserved.preservation_manifest_sha256,
                    "archived_files": clean_preserved.archived_files,
                },
                "lifecycle": {
                    "archive_sha256": lifecycle_preserved.archive_sha256,
                    "source_manifest_sha256": lifecycle_preserved.source_manifest_sha256,
                    "manifest_sha256": lifecycle_preserved.preservation_manifest_sha256,
                    "archived_files": lifecycle_preserved.archived_files,
                },
            },
        }
    )
    binding = ChannelQualificationBinding(
        channel=SensorChannel.NETWORK_SERVICE,
        producer=NETWORK_CHANNEL_PRODUCER_V01,
        implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
        raw_schema=NETWORK_SENSOR_JSONL_SCHEMA_V02,
        configuration_sha256=hashlib.sha256(configuration_payload).hexdigest(),
        scope=NETWORK_CHANNEL_SCOPE_V01,
        qualification_run_id=clean_verified.run_id,
        validator=NETWORK_CHANNEL_VALIDATOR_V01,
        validator_implementation_sha256=hashlib.sha256(validator_payload).hexdigest(),
        source_evidence_sha256=hashlib.sha256(source_payload).hexdigest(),
        qualified=True,
        failure_codes=(),
    )

    staging = Path(
        tempfile.mkdtemp(dir=output.parent, prefix=f".{output.name}.", suffix=".partial")
    )
    os.chmod(staging, 0o700)
    payloads = {
        "network-channel-configuration.json": configuration_payload,
        "network-channel-implementation.json": implementation_payload,
        "network-channel-qualification-source.json": source_payload,
        "network-channel-validator.json": validator_payload,
    }
    qualification_name = "network-channel-qualification.json"
    try:
        for name, payload in payloads.items():
            _write_once(staging / name, payload)
        write_channel_qualification_binding(staging / qualification_name, binding)
        artifact_names = tuple(payloads) + (qualification_name,)
        package_manifest = "".join(
            f"{_sha256(staging / name, name)}  {name}\n"
            for name in sorted(artifact_names)
        ).encode("ascii")
        _write_once(staging / "SHA256SUMS", package_manifest)
        os.rename(staging, output)
    except BaseException:
        for path in staging.iterdir():
            path.unlink(missing_ok=True)
        staging.rmdir()
        raise
    return NetworkChannelBindingResult(
        output / "network-channel-configuration.json",
        output / "network-channel-implementation.json",
        output / "network-channel-validator.json",
        output / qualification_name,
        output / "network-channel-qualification-source.json",
        output / "SHA256SUMS",
        binding,
    )
