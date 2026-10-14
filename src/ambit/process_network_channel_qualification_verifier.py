"""Independent verification of a sealed process/network co-collection cell."""

from __future__ import annotations

import hashlib
import json
import stat
from dataclasses import dataclass
from pathlib import Path

from .network_channel_qualification import (
    decode_network_channel_qualification_workload,
)
from .network_channel_qualification_verifier import _subject
from .process_network_channel_qualification import (
    ProcessNetworkChannelQualificationDisposition,
    encode_process_network_channel_qualification_result,
    validate_process_network_channel_qualification,
)
from .process_network_channel_qualification_linux import (
    PROCESS_NETWORK_CHANNEL_ADMISSION_SCHEMA_V01,
    PROCESS_NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01,
    PROCESS_NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01,
)
from .storage.json_sensor_bundle import decode_sensor_channel_outcome
from .storage.jsonl_network_sensor_records import read_network_sensor_stream
from .storage.jsonl_process_sensor_records import read_process_sensor_stream


class ProcessNetworkChannelQualificationVerificationError(ValueError):
    """Raised when retained joint evidence is incomplete or contradictory."""


@dataclass(frozen=True)
class VerifiedProcessNetworkChannelQualification:
    run_id: str
    process_events: int
    network_events: int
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
        metadata = path.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISREG(metadata.st_mode)
            or (metadata.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe file")
        payload = path.read_bytes()
    except OSError as exc:
        raise ProcessNetworkChannelQualificationVerificationError(
            f"qualification artifact is unsafe: {path.name}"
        ) from exc
    if len(payload) != metadata.st_size:
        raise ProcessNetworkChannelQualificationVerificationError(
            f"qualification artifact changed: {path.name}"
        )
    return payload


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _json(payload: bytes, fields: set[str], label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProcessNetworkChannelQualificationVerificationError(
            f"{label} is invalid"
        ) from exc
    if not isinstance(value, dict) or set(value) != fields or _canonical(value) != payload:
        raise ProcessNetworkChannelQualificationVerificationError(
            f"{label} is invalid"
        )
    return value


def _files(root: Path) -> list[dict[str, object]]:
    result = []
    for path in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root))):
        relative = str(path.relative_to(root))
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProcessNetworkChannelQualificationVerificationError(
                "qualification evidence contains an unsafe entry"
            )
        if stat.S_ISDIR(metadata.st_mode):
            continue
        if not stat.S_ISREG(metadata.st_mode):
            raise ProcessNetworkChannelQualificationVerificationError(
                "qualification evidence contains an unsafe entry"
            )
        if relative in {"manifest.json", "SHA256SUMS"}:
            continue
        payload = _read(path, allow_empty=True)
        result.append(
            {
                "name": relative,
                "sha256": _sha256(payload),
                "size_bytes": len(payload),
            }
        )
    return result


def _admission(payload: bytes) -> None:
    value = _json(
        payload,
        {
            "schema_version",
            "process_qualification_run_id",
            "network_qualification_run_id",
            "process_binding_manifest_sha256",
            "network_binding_manifest_sha256",
            "components",
        },
        "joint admission",
    )
    components = value["components"]
    if (
        value["schema_version"] != PROCESS_NETWORK_CHANNEL_ADMISSION_SCHEMA_V01
        or not isinstance(value["process_qualification_run_id"], str)
        or not value["process_qualification_run_id"]
        or not isinstance(value["network_qualification_run_id"], str)
        or not value["network_qualification_run_id"]
        or any(
            not isinstance(value[field], str) or len(value[field]) != 64
            for field in (
                "process_binding_manifest_sha256",
                "network_binding_manifest_sha256",
            )
        )
        or not isinstance(components, dict)
        or set(components) != {"process", "network"}
    ):
        raise ProcessNetworkChannelQualificationVerificationError(
            "joint admission is invalid"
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
            raise ProcessNetworkChannelQualificationVerificationError(
                "joint admission components are invalid"
            )


def verify_process_network_channel_qualification(
    root: Path,
    expected_run_id: str,
) -> VerifiedProcessNetworkChannelQualification:
    """Recompute the joint result and every root manifest binding."""

    source = Path(root)
    if source.is_symlink() or not source.is_dir():
        raise ProcessNetworkChannelQualificationVerificationError(
            "qualification root must be a real directory"
        )
    manifest_payload = _read(source / "manifest.json")
    manifest = _json(
        manifest_payload,
        {"schema_version", "run_id", "files"},
        "joint manifest",
    )
    if (
        manifest["schema_version"]
        != PROCESS_NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01
        or manifest["run_id"] != expected_run_id
        or manifest["files"] != _files(source)
    ):
        raise ProcessNetworkChannelQualificationVerificationError(
            "joint manifest disagrees"
        )
    admission_payload = _read(source / "admission.json")
    _admission(admission_payload)
    workload_payload = _read(source / "workload.json")
    workload = decode_network_channel_qualification_workload(workload_payload)
    subject = _subject(
        _read(source / "network-native" / "runtime-provenance.json"),
        expected_run_id,
    )
    result = validate_process_network_channel_qualification(
        read_process_sensor_stream(source / "process-channel" / "process.jsonl"),
        read_network_sensor_stream(source / "network-channel" / "network.jsonl"),
        workload,
        subject,
        decode_sensor_channel_outcome(
            _read(source / "process-channel" / "process-channel-outcome.json")
        ),
        decode_sensor_channel_outcome(
            _read(source / "network-channel" / "network-channel-outcome.json")
        ),
    )
    if (
        result.disposition is not ProcessNetworkChannelQualificationDisposition.PASS
        or _read(source / "qualification-result.json")
        != encode_process_network_channel_qualification_result(result)
    ):
        raise ProcessNetworkChannelQualificationVerificationError(
            "joint semantic qualification disagrees"
        )
    provenance_payload = _read(source / "provenance.json")
    provenance = _json(
        provenance_payload,
        {
            "schema_version",
            "run_id",
            "cgroup_id",
            "cgroup_path",
            "workload_sha256",
            "admission_sha256",
            "process_runtime_manifest_sha256",
            "network_runtime_manifest_sha256",
            "process_channel_manifest_sha256",
            "network_channel_manifest_sha256",
            "runtime_identity_sha256",
            "cgroup_probe_sha256",
            "workload_binary_sha256",
        },
        "joint provenance",
    )
    expected_hashes = {
        "workload_sha256": _sha256(workload_payload),
        "admission_sha256": _sha256(admission_payload),
        "process_runtime_manifest_sha256": _sha256(
            _read(source / "process-native" / "manifest.json")
        ),
        "network_runtime_manifest_sha256": _sha256(
            _read(source / "network-native" / "manifest.json")
        ),
        "process_channel_manifest_sha256": _sha256(
            _read(source / "process-channel" / "manifest.json")
        ),
        "network_channel_manifest_sha256": _sha256(
            _read(source / "network-channel" / "manifest.json")
        ),
    }
    if (
        provenance["schema_version"]
        != PROCESS_NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01
        or provenance["run_id"] != expected_run_id
        or provenance["cgroup_id"] != result.target_cgroup_id
        or not isinstance(provenance["cgroup_path"], str)
        or not provenance["cgroup_path"].startswith("/")
        or any(provenance[field] != digest for field, digest in expected_hashes.items())
        or any(
            not isinstance(provenance[field], str) or len(provenance[field]) != 64
            for field in (
                "runtime_identity_sha256",
                "cgroup_probe_sha256",
                "workload_binary_sha256",
            )
        )
    ):
        raise ProcessNetworkChannelQualificationVerificationError(
            "joint provenance disagrees"
        )
    return VerifiedProcessNetworkChannelQualification(
        expected_run_id,
        result.process_events,
        result.network_events,
        _sha256(manifest_payload),
    )
