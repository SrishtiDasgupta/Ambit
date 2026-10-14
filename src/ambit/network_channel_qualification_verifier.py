"""Read-only verification of a sealed production network qualification package."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .network_channel_capture import (
    NetworkChannelComponent,
    NetworkChannelComponentRole,
    build_production_network_channel_stream,
)
from .network_channel_qualification import (
    NetworkChannelQualificationDisposition,
    NetworkChannelQualificationResult,
    decode_network_channel_qualification_workload,
    encode_network_channel_qualification_result,
    validate_network_channel_qualification,
)
from .network_channel_qualification_linux import (
    NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01,
    NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01,
)
from .network_channel_runtime import (
    NETWORK_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01,
    NetworkChannelDnsSubject,
)
from .schemas.network_sensor_records import NetworkSensorContext
from .schemas.sensor_bundle import SensorTerminalDisposition
from .storage.json_sensor_bundle import decode_sensor_channel_outcome
from .storage.jsonl_network_sensor_records import (
    decode_network_sensor_record,
    decode_network_sensor_stream,
    encode_network_sensor_record,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_FILE_BYTES = 268_435_456


class NetworkChannelQualificationVerificationError(ValueError):
    """Raised when sealed combined-channel evidence cannot be accepted."""


@dataclass(frozen=True)
class VerifiedNetworkChannelQualification:
    run_id: str
    event_count: int
    manifest_sha256: str
    result: NetworkChannelQualificationResult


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


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _safe_name(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise NetworkChannelQualificationVerificationError(
            "qualification manifest name is invalid"
        )
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise NetworkChannelQualificationVerificationError(
            "qualification manifest name is invalid"
        )
    return value


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAXIMUM_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe evidence file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelQualificationVerificationError(
            "qualification evidence cannot be read"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise NetworkChannelQualificationVerificationError(
            "qualification evidence changed while reading"
        )
    return payload


def _json(payload: bytes, fields: set[str], label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelQualificationVerificationError(
            f"{label} is invalid"
        ) from exc
    if not isinstance(value, dict) or set(value) != fields or _canonical(value) != payload:
        raise NetworkChannelQualificationVerificationError(f"{label} is invalid")
    return value


def _package_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    try:
        for path in root.rglob("*"):
            metadata = path.lstat()
            relative = str(path.relative_to(root))
            if stat.S_ISLNK(metadata.st_mode):
                raise OSError("symlink")
            if stat.S_ISDIR(metadata.st_mode):
                continue
            if not stat.S_ISREG(metadata.st_mode):
                raise OSError("non-regular entry")
            files[relative] = path
    except OSError as exc:
        raise NetworkChannelQualificationVerificationError(
            "qualification package contains an unsafe entry"
        ) from exc
    return files


def _verify_package_manifest(root: Path, files: dict[str, Path]) -> tuple[str, bytes]:
    payload = _read(root / "manifest.json")
    value = _json(payload, {"schema_version", "run_id", "files"}, "manifest")
    if (
        value["schema_version"] != NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01
        or not isinstance(value["run_id"], str)
        or not value["run_id"]
        or not isinstance(value["files"], list)
    ):
        raise NetworkChannelQualificationVerificationError("manifest is invalid")
    bindings: dict[str, tuple[str, int]] = {}
    for item in value["files"]:
        if not isinstance(item, dict) or set(item) != {"name", "sha256", "size_bytes"}:
            raise NetworkChannelQualificationVerificationError("manifest binding is invalid")
        name = _safe_name(item["name"])
        digest = item["sha256"]
        size = item["size_bytes"]
        if (
            name in bindings
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
        ):
            raise NetworkChannelQualificationVerificationError("manifest binding is invalid")
        bindings[name] = (digest, size)
    expected = set(files) - {"manifest.json", "SHA256SUMS"}
    if set(bindings) != expected:
        raise NetworkChannelQualificationVerificationError(
            "manifest does not cover the complete qualification package"
        )
    for name, (digest, size) in bindings.items():
        artifact = _read(files[name], allow_empty=True)
        if len(artifact) != size or _sha256(artifact) != digest:
            raise NetworkChannelQualificationVerificationError(
                "qualification artifact disagrees with manifest"
            )
    return value["run_id"], payload


def _verify_outer_checksums(root: Path, files: dict[str, Path]) -> None:
    if "SHA256SUMS" not in files:
        return
    payload = _read(files["SHA256SUMS"])
    bindings: dict[str, str] = {}
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise NetworkChannelQualificationVerificationError(
            "outer checksum manifest is invalid"
        ) from exc
    for line in lines:
        if len(line) < 68 or line[64:68] != "  ./":
            raise NetworkChannelQualificationVerificationError(
                "outer checksum manifest is invalid"
            )
        digest, name = line[:64], _safe_name(line[68:])
        if _SHA256.fullmatch(digest) is None or name in bindings:
            raise NetworkChannelQualificationVerificationError(
                "outer checksum manifest is invalid"
            )
        bindings[name] = digest
    expected = set(files) - {"SHA256SUMS"}
    if set(bindings) != expected:
        raise NetworkChannelQualificationVerificationError(
            "outer checksum manifest is incomplete"
        )
    for name, digest in bindings.items():
        if _sha256(_read(files[name], allow_empty=True)) != digest:
            raise NetworkChannelQualificationVerificationError(
                "outer checksum binding disagrees"
            )


def _subject(payload: bytes, run_id: str) -> NetworkChannelDnsSubject:
    value = _json(
        payload,
        {"schema_version", "run_id", "scope", "dns_subject", "inputs"},
        "runtime provenance",
    )
    fields = {
        "pid", "tgid", "uid", "gid", "comm", "network_namespace_inode",
        "server_port", "process_start_ticks",
    }
    subject = value["dns_subject"]
    if (
        value["schema_version"] != NETWORK_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01
        or value["run_id"] != run_id
        or not isinstance(subject, dict)
        or set(subject) != fields
    ):
        raise NetworkChannelQualificationVerificationError(
            "runtime provenance is invalid"
        )
    try:
        return NetworkChannelDnsSubject(**subject)
    except (TypeError, ValueError) as exc:
        raise NetworkChannelQualificationVerificationError(
            "runtime subject is invalid"
        ) from exc


def _rebuild_stream(root: Path) -> bytes:
    native = root / "native-capture"
    context = decode_network_sensor_record(_read(native / "context.jsonl"))
    if not isinstance(context, NetworkSensorContext):
        raise NetworkChannelQualificationVerificationError(
            "native context is invalid"
        )
    components = tuple(
        NetworkChannelComponent(
            role,
            _read(native / f"{role.value}.raw", allow_empty=True),
            _read(native / f"{role.value}.terminal.json"),
        )
        for role in NetworkChannelComponentRole
    )
    try:
        records = build_production_network_channel_stream(context, components)
    except ValueError as exc:
        raise NetworkChannelQualificationVerificationError(
            "native records cannot rebuild the channel"
        ) from exc
    return b"".join(encode_network_sensor_record(item) for item in records)


def verify_network_channel_qualification(
    directory: Path,
) -> VerifiedNetworkChannelQualification:
    """Re-hash and independently replay one sealed combined qualification."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise NetworkChannelQualificationVerificationError(
            "qualification directory is unsafe"
        )
    files = _package_files(root)
    run_id, manifest = _verify_package_manifest(root, files)
    _verify_outer_checksums(root, files)
    stream_payload = _read(root / "channel-package" / "network.jsonl")
    if _rebuild_stream(root) != stream_payload:
        raise NetworkChannelQualificationVerificationError(
            "canonical stream disagrees with native evidence"
        )
    subject = _subject(
        _read(root / "native-capture" / "runtime-provenance.json"), run_id
    )
    workload_payload = _read(root / "workload.json")
    workload = decode_network_channel_qualification_workload(workload_payload)
    result = validate_network_channel_qualification(
        decode_network_sensor_stream(stream_payload), workload, subject
    )
    if (
        result.disposition is not NetworkChannelQualificationDisposition.PASS
        or _read(root / "qualification-result.json")
        != encode_network_channel_qualification_result(result)
    ):
        raise NetworkChannelQualificationVerificationError(
            "qualification result does not pass independent replay"
        )
    outcome = decode_sensor_channel_outcome(
        _read(root / "channel-package" / "network-channel-outcome.json")
    )
    if (
        outcome.disposition is not SensorTerminalDisposition.COLLECTED
        or outcome.observed_records != result.observed_events
        or outcome.lost_records != 0
        or outcome.reason_code is not None
    ):
        raise NetworkChannelQualificationVerificationError(
            "channel outcome disagrees with qualification"
        )
    provenance_payload = _read(root / "provenance.json")
    provenance = _json(
        provenance_payload,
        {
            "schema_version", "run_id", "cgroup_id", "cgroup_path", "dns_port",
            "tcp_port", "runtime_manifest_sha256", "channel_manifest_sha256",
            "workload_sha256", "build_provenance_sha256",
            "runtime_source_manifest_sha256", "runtime_identity_sha256",
            "cgroup_probe_sha256",
        },
        "qualification provenance",
    )
    checks = (
        (
            "schema_version",
            provenance["schema_version"]
            == NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01,
        ),
        ("run_id", provenance["run_id"] == run_id),
        ("cgroup_id", provenance["cgroup_id"] == workload.cgroup_id),
        ("dns_port", provenance["dns_port"] == workload.dns_port),
        ("tcp_port", provenance["tcp_port"] == workload.tcp_port),
        (
            "workload_sha256",
            provenance["workload_sha256"] == _sha256(workload_payload),
        ),
        (
            "build_provenance_sha256",
            provenance["build_provenance_sha256"]
            == _sha256(_read(root / "build-provenance.txt")),
        ),
        (
            "runtime_source_manifest_sha256",
            provenance["runtime_source_manifest_sha256"]
            == _sha256(_read(root / "runtime-source-SHA256SUMS")),
        ),
        (
            "runtime_manifest_sha256",
            provenance["runtime_manifest_sha256"]
            == _sha256(_read(root / "native-capture" / "manifest.json")),
        ),
        (
            "channel_manifest_sha256",
            provenance["channel_manifest_sha256"]
            == _sha256(_read(root / "channel-package" / "manifest.json")),
        ),
    )
    mismatches = [name for name, agrees in checks if not agrees]
    if mismatches:
        raise NetworkChannelQualificationVerificationError(
            "qualification provenance disagrees: " + ",".join(mismatches)
        )
    return VerifiedNetworkChannelQualification(
        run_id,
        result.observed_events,
        _sha256(manifest),
        result,
    )
