"""Independent verification of sealed process/network/filesystem evidence."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .network_channel_qualification import decode_network_channel_qualification_workload
from .network_channel_qualification_verifier import _subject
from .process_network_filesystem_channel_qualification import (
    ProcessNetworkFilesystemChannelQualificationDisposition,
    encode_process_network_filesystem_channel_qualification_result,
    validate_process_network_filesystem_channel_qualification,
)
from .process_network_filesystem_channel_qualification_linux import (
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01,
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01,
    PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01,
)
from .storage.json_sensor_bundle import decode_sensor_channel_outcome
from .storage.jsonl_filesystem_sensor_records import read_filesystem_sensor_stream
from .storage.jsonl_network_sensor_records import read_network_sensor_stream
from .storage.jsonl_process_sensor_records import read_process_sensor_stream


class ProcessNetworkFilesystemChannelQualificationVerificationError(ValueError):
    """Raised when retained three-channel evidence is incomplete or contradictory."""


@dataclass(frozen=True)
class VerifiedProcessNetworkFilesystemChannelQualification:
    run_id: str
    process_events: int
    network_events: int
    filesystem_events: int
    manifest_sha256: str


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


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe file")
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
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            f"qualification artifact is unsafe: {path.name}"
        ) from exc
    if (
        (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        )
        != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        )
        or len(payload) != before.st_size
    ):
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            f"qualification artifact changed: {path.name}"
        )
    return payload


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _json(payload: bytes, fields: set[str], label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            f"{label} is invalid"
        ) from exc
    if not isinstance(value, dict) or set(value) != fields or _canonical(value) != payload:
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            f"{label} is invalid"
        )
    return value


def _files(root: Path) -> list[dict[str, object]]:
    result = []
    for path in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root))):
        relative = str(path.relative_to(root))
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or (
            not stat.S_ISDIR(metadata.st_mode)
            and not stat.S_ISREG(metadata.st_mode)
        ):
            raise ProcessNetworkFilesystemChannelQualificationVerificationError(
                "qualification evidence contains an unsafe entry"
            )
        if stat.S_ISDIR(metadata.st_mode):
            continue
        if relative in {"manifest.json", "SHA256SUMS"}:
            continue
        payload = _read(path, allow_empty=True)
        result.append(
            {"name": relative, "sha256": _sha(payload), "size_bytes": len(payload)}
        )
    return result


def _admission(payload: bytes) -> None:
    value = _json(
        payload,
        {
            "schema_version",
            "process_qualification_run_id",
            "network_qualification_run_id",
            "filesystem_qualification_run_id",
            "process_binding_manifest_sha256",
            "network_binding_manifest_sha256",
            "filesystem_binding_manifest_sha256",
            "components",
        },
        "three-channel admission",
    )
    components = value["components"]
    if (
        value["schema_version"]
        != PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01
        or any(
            not isinstance(value[field], str) or not value[field]
            for field in (
                "process_qualification_run_id",
                "network_qualification_run_id",
                "filesystem_qualification_run_id",
            )
        )
        or any(
            not isinstance(value[field], str) or len(value[field]) != 64
            for field in (
                "process_binding_manifest_sha256",
                "network_binding_manifest_sha256",
                "filesystem_binding_manifest_sha256",
            )
        )
        or not isinstance(components, dict)
        or set(components)
        != {"process", "network", "filesystem", "qualification"}
    ):
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            "three-channel admission is invalid"
        )
    for rows in components.values():
        if (
            not isinstance(rows, list)
            or not rows
            or any(
                not isinstance(item, dict)
                or set(item) != {"role", "path", "sha256"}
                or not isinstance(item["role"], str)
                or not item["role"]
                or not isinstance(item["path"], str)
                or not item["path"].startswith("/")
                or not isinstance(item["sha256"], str)
                or len(item["sha256"]) != 64
                for item in rows
            )
            or [item["role"] for item in rows]
            != sorted({item["role"] for item in rows})
        ):
            raise ProcessNetworkFilesystemChannelQualificationVerificationError(
                "three-channel admission components are invalid"
            )


def verify_process_network_filesystem_channel_qualification(
    root: Path,
    expected_run_id: str,
) -> VerifiedProcessNetworkFilesystemChannelQualification:
    """Recompute three-channel semantics and every retained digest binding."""

    source = Path(root)
    if source.is_symlink() or not source.is_dir():
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            "qualification root must be a real directory"
        )
    manifest_payload = _read(source / "manifest.json")
    manifest = _json(
        manifest_payload,
        {"schema_version", "run_id", "files"},
        "three-channel manifest",
    )
    if (
        manifest["schema_version"]
        != PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01
        or manifest["run_id"] != expected_run_id
        or manifest["files"] != _files(source)
    ):
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            "three-channel manifest disagrees"
        )
    admission_payload = _read(source / "admission.json")
    _admission(admission_payload)
    workload_payload = _read(source / "workload.json")
    workload = decode_network_channel_qualification_workload(workload_payload)
    subject = _subject(
        _read(source / "network-native" / "runtime-provenance.json"),
        expected_run_id,
    )
    provenance_payload = _read(source / "provenance.json")
    provenance = _json(
        provenance_payload,
        {
            "schema_version",
            "run_id",
            "cgroup_id",
            "cgroup_path",
            "filesystem_truth_path",
            "workload_sha256",
            "admission_sha256",
            "runtime_manifest_sha256",
            "channel_manifest_sha256",
            "runtime_identity_sha256",
            "cgroup_probe_sha256",
            "workload_binary_sha256",
        },
        "three-channel provenance",
    )
    truth_path_value = provenance["filesystem_truth_path"]
    truth_path = (
        PurePosixPath(truth_path_value)
        if isinstance(truth_path_value, str)
        else PurePosixPath(".")
    )
    expected_runtime = {
        channel: _sha(_read(source / f"{channel}-native" / "manifest.json"))
        for channel in ("process", "network", "filesystem")
    }
    expected_channel = {
        channel: _sha(_read(source / f"{channel}-channel" / "manifest.json"))
        for channel in ("process", "network", "filesystem")
    }
    if (
        provenance["schema_version"]
        != PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01
        or provenance["run_id"] != expected_run_id
        or not isinstance(truth_path_value, str)
        or not truth_path.is_absolute()
        or "\x00" in truth_path_value
        or any(part in ("", ".", "..") for part in truth_path.parts[1:])
        or truth_path.parts[-2:]
        != (f"{expected_run_id}.partial", "workload.json")
        or provenance["workload_sha256"] != _sha(workload_payload)
        or provenance["admission_sha256"] != _sha(admission_payload)
        or provenance["runtime_manifest_sha256"] != expected_runtime
        or provenance["channel_manifest_sha256"] != expected_channel
        or not isinstance(provenance["cgroup_path"], str)
        or not provenance["cgroup_path"].startswith("/")
        or any(
            not isinstance(provenance[field], str) or len(provenance[field]) != 64
            for field in (
                "runtime_identity_sha256",
                "cgroup_probe_sha256",
                "workload_binary_sha256",
            )
        )
    ):
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            "three-channel provenance disagrees"
        )
    result = validate_process_network_filesystem_channel_qualification(
        read_process_sensor_stream(source / "process-channel" / "process.jsonl"),
        read_network_sensor_stream(source / "network-channel" / "network.jsonl"),
        read_filesystem_sensor_stream(
            source / "filesystem-channel" / "filesystem.jsonl"
        ),
        workload,
        subject,
        os.fsencode(truth_path_value),
        decode_sensor_channel_outcome(
            _read(source / "process-channel" / "process-channel-outcome.json")
        ),
        decode_sensor_channel_outcome(
            _read(source / "network-channel" / "network-channel-outcome.json")
        ),
        decode_sensor_channel_outcome(
            _read(
                source
                / "filesystem-channel"
                / "filesystem-channel-outcome.json"
            )
        ),
    )
    if (
        result.disposition
        is not ProcessNetworkFilesystemChannelQualificationDisposition.PASS
        or provenance["cgroup_id"] != result.target_cgroup_id
        or _read(source / "qualification-result.json")
        != encode_process_network_filesystem_channel_qualification_result(result)
    ):
        raise ProcessNetworkFilesystemChannelQualificationVerificationError(
            "three-channel semantic qualification disagrees"
        )
    return VerifiedProcessNetworkFilesystemChannelQualification(
        expected_run_id,
        result.process_events,
        result.network_events,
        result.filesystem_events,
        _sha(manifest_payload),
    )
