"""Source-bound materialization of the production network-service channel."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .network_channel_capture import (
    NetworkChannelCaptureError,
    NetworkChannelComponent,
    NetworkChannelComponentRole,
    build_production_network_channel_stream,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorStatus,
)
from .schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from .storage.json_sensor_bundle import encode_sensor_channel_outcome
from .storage.jsonl_network_sensor_records import (
    decode_network_sensor_record,
    encode_network_sensor_record,
)


NETWORK_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01 = (
    "ambit.network-channel-native-capture-manifest/v0.1"
)
NETWORK_CHANNEL_FINALIZATION_REPORT_SCHEMA_V01 = (
    "ambit.network-channel-finalization-report/v0.1"
)
NETWORK_CHANNEL_PACKAGE_MANIFEST_SCHEMA_V01 = (
    "ambit.network-channel-package-manifest/v0.1"
)
NETWORK_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01 = (
    "network-context",
    "network-dns-raw",
    "network-dns-terminal",
    "network-jsonl",
    "network-socket-connect-shutdown-raw",
    "network-socket-connect-shutdown-terminal",
    "network-socket-lifecycle-transfer-raw",
    "network-socket-lifecycle-transfer-terminal",
    "network-terminal-outcome",
    "network-runtime-provenance",
    "network-native-collector-diagnostics",
)
_SOURCE_FILES = {
    "context.jsonl",
    "dns.raw",
    "dns.stderr",
    "dns.terminal.json",
    "runtime-provenance.json",
    "socket-connect-shutdown.raw",
    "socket-connect-shutdown.stderr",
    "socket-connect-shutdown.terminal.json",
    "socket-lifecycle-transfer.raw",
    "socket-lifecycle-transfer.stderr",
    "socket-lifecycle-transfer.terminal.json",
}
_PACKAGE_FILES = _SOURCE_FILES | {
    "finalization-report.json",
    "native-capture-manifest.json",
    "network-channel-outcome.json",
    "network.jsonl",
}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAXIMUM_FILE_BYTES = 268_435_456
_RUNTIME_INPUT_ROLES = (
    "socket-lifecycle-transfer-collector",
    "socket-lifecycle-transfer-bpf",
    "socket-connect-shutdown-collector",
    "socket-connect-shutdown-bpf",
    "dns-collector",
    "dns-bpf",
)


class NetworkChannelCaptureRunError(RuntimeError):
    """Raised when native evidence cannot form a production channel package."""


@dataclass(frozen=True)
class NetworkChannelCaptureRun:
    output_directory: Path
    run_id: str
    event_count: int
    lost_record_count: int
    disposition: SensorTerminalDisposition
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _real_directory_chain(path: Path, label: str) -> None:
    current = path
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise NetworkChannelCaptureRunError(f"{label} is unavailable") from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise NetworkChannelCaptureRunError(
                f"{label} contains an unsafe directory"
            )
        if current.parent == current:
            return
        current = current.parent


def _read(path: Path, label: str, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAXIMUM_FILE_BYTES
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
        raise NetworkChannelCaptureRunError(f"cannot read {label}") from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise NetworkChannelCaptureRunError(f"{label} changed while reading")
    return payload


def _manifest(payload: bytes) -> tuple[str, dict[str, tuple[str, int]]]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelCaptureRunError("capture manifest is invalid") from exc
    if (
        not isinstance(value, dict)
        or set(value) != {"schema_version", "run_id", "files"}
        or value["schema_version"]
        != NETWORK_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01
        or not isinstance(value["run_id"], str)
        or _SAFE_RUN_ID.fullmatch(value["run_id"]) is None
        or not isinstance(value["files"], list)
        or _canonical(value) != payload
    ):
        raise NetworkChannelCaptureRunError("capture manifest is invalid")
    bindings: dict[str, tuple[str, int]] = {}
    for item in value["files"]:
        if not isinstance(item, dict) or set(item) != {
            "name",
            "sha256",
            "size_bytes",
        }:
            raise NetworkChannelCaptureRunError("capture manifest binding is invalid")
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if (
            not isinstance(name, str)
            or name not in _SOURCE_FILES
            or name in bindings
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
        ):
            raise NetworkChannelCaptureRunError("capture manifest binding is invalid")
        bindings[name] = (digest, size)
    if set(bindings) != _SOURCE_FILES:
        raise NetworkChannelCaptureRunError("capture manifest file set is incomplete")
    return value["run_id"], bindings


def _package_manifest(
    payload: bytes,
) -> tuple[str, str, dict[str, tuple[str, int]]]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelCaptureRunError("package manifest is invalid") from exc
    if (
        not isinstance(value, dict)
        or set(value)
        != {"schema_version", "run_id", "source_capture_manifest_sha256", "files"}
        or value["schema_version"] != NETWORK_CHANNEL_PACKAGE_MANIFEST_SCHEMA_V01
        or not isinstance(value["run_id"], str)
        or _SAFE_RUN_ID.fullmatch(value["run_id"]) is None
        or not isinstance(value["source_capture_manifest_sha256"], str)
        or _SHA256.fullmatch(value["source_capture_manifest_sha256"]) is None
        or not isinstance(value["files"], list)
        or _canonical(value) != payload
    ):
        raise NetworkChannelCaptureRunError("package manifest is invalid")
    bindings: dict[str, tuple[str, int]] = {}
    for item in value["files"]:
        if not isinstance(item, dict) or set(item) != {
            "name",
            "sha256",
            "size_bytes",
        }:
            raise NetworkChannelCaptureRunError(
                "package manifest binding is invalid"
            )
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if (
            not isinstance(name, str)
            or name not in _PACKAGE_FILES
            or name in bindings
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
            or size > _MAXIMUM_FILE_BYTES
        ):
            raise NetworkChannelCaptureRunError(
                "package manifest binding is invalid"
            )
        bindings[name] = (digest, size)
    if set(bindings) != _PACKAGE_FILES:
        raise NetworkChannelCaptureRunError("package manifest file set is incomplete")
    return value["run_id"], value["source_capture_manifest_sha256"], bindings


def _runtime_provenance(
    payload: bytes,
    run_id: str,
    context: NetworkSensorContext,
) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkChannelCaptureRunError("runtime provenance is invalid") from exc
    scope = value.get("scope") if isinstance(value, dict) else None
    subject = value.get("dns_subject") if isinstance(value, dict) else None
    inputs = value.get("inputs") if isinstance(value, dict) else None
    subject_fields = {
        "pid",
        "tgid",
        "uid",
        "gid",
        "comm",
        "network_namespace_inode",
        "server_port",
        "process_start_ticks",
    }
    if (
        not isinstance(value, dict)
        or set(value)
        != {"schema_version", "run_id", "scope", "dns_subject", "inputs"}
        or value["schema_version"]
        != "ambit.network-channel-runtime-provenance/v0.1"
        or value["run_id"] != run_id
        or scope
        != {
            "match": context.scope_match.value,
            "target_cgroup_id": context.target_cgroup_id,
            "target_cgroup_path": context.target_cgroup_path,
        }
        or not isinstance(subject, dict)
        or set(subject) != subject_fields
        or any(
            isinstance(subject[name], bool)
            or not isinstance(subject[name], int)
            or subject[name] < (0 if name in {"uid", "gid"} else 1)
            for name in subject_fields - {"comm"}
        )
        or not isinstance(subject["comm"], str)
        or not subject["comm"]
        or not subject["comm"].isascii()
        or len(subject["comm"].encode("ascii")) > 16
        or not 1 <= subject["server_port"] <= 65_535
        or not isinstance(inputs, list)
        or len(inputs) != len(_RUNTIME_INPUT_ROLES)
        or [item.get("role") for item in inputs if isinstance(item, dict)]
        != list(_RUNTIME_INPUT_ROLES)
        or any(
            not isinstance(item, dict)
            or set(item) != {"role", "path", "sha256"}
            or not isinstance(item["path"], str)
            or not item["path"].startswith("/")
            or not isinstance(item["sha256"], str)
            or _SHA256.fullmatch(item["sha256"]) is None
            for item in inputs
        )
        or _canonical(value) != payload
    ):
        raise NetworkChannelCaptureRunError("runtime provenance is invalid")


def _bound(
    root: Path,
    bindings: dict[str, tuple[str, int]],
    name: str,
) -> bytes:
    payload = _read(
        root / name,
        name,
        allow_empty=name.endswith((".raw", ".stderr")),
    )
    digest, size = bindings[name]
    if _sha256(payload) != digest or len(payload) != size:
        raise NetworkChannelCaptureRunError(f"capture artifact {name} disagrees")
    return payload


def _publish(path: Path, payload: bytes, mode: int) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _outcome(terminal: NetworkSensorHealth, event_count: int) -> SensorChannelOutcome:
    lost = (
        terminal.pending_socket_operations
        + terminal.ring_reservation_failures
        + terminal.abi_records_rejected
        + terminal.userspace_write_failures
    )
    if terminal.status is NetworkSensorStatus.FAILED:
        disposition = SensorTerminalDisposition.FAILED
        reason = terminal.error_code or "network-terminal-failed"
    elif event_count:
        disposition = SensorTerminalDisposition.COLLECTED
        reason = None
    else:
        disposition = SensorTerminalDisposition.COLLECTED_EMPTY
        reason = None
    return SensorChannelOutcome(
        channel=SensorChannel.NETWORK_SERVICE,
        disposition=disposition,
        evidence_artifact_ids=NETWORK_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=event_count,
        lost_records=lost,
        reason_code=reason,
    )


def verify_network_channel_capture(
    package_directory: Path,
) -> NetworkChannelCaptureRun:
    """Independently replay one sealed network-service channel package."""

    root = Path(package_directory)
    if not root.is_absolute():
        raise NetworkChannelCaptureRunError("package path must be absolute")
    _real_directory_chain(root, "network channel package")
    try:
        entries = {path.name for path in root.iterdir()}
    except OSError as exc:
        raise NetworkChannelCaptureRunError("package cannot be read") from exc
    if entries != _PACKAGE_FILES | {"manifest.json"}:
        raise NetworkChannelCaptureRunError("package file set is invalid")
    package_manifest_bytes = _read(root / "manifest.json", "package manifest")
    run_id, source_manifest_sha256, bindings = _package_manifest(
        package_manifest_bytes
    )
    payloads: dict[str, bytes] = {}
    for name in sorted(_PACKAGE_FILES):
        payload = _read(
            root / name,
            f"package artifact {name}",
            allow_empty=name.endswith((".raw", ".stderr")),
        )
        digest, size = bindings[name]
        if _sha256(payload) != digest or len(payload) != size:
            raise NetworkChannelCaptureRunError(
                f"package artifact {name} disagrees"
            )
        payloads[name] = payload
    native_manifest = payloads["native-capture-manifest.json"]
    if _sha256(native_manifest) != source_manifest_sha256:
        raise NetworkChannelCaptureRunError("native capture manifest disagrees")
    native_run_id, native_bindings = _manifest(native_manifest)
    if native_run_id != run_id:
        raise NetworkChannelCaptureRunError("package run identity disagrees")
    for name in _SOURCE_FILES:
        digest, size = native_bindings[name]
        if _sha256(payloads[name]) != digest or len(payloads[name]) != size:
            raise NetworkChannelCaptureRunError(
                f"native capture artifact {name} disagrees"
            )
    try:
        context = decode_network_sensor_record(payloads["context.jsonl"])
        if not isinstance(context, NetworkSensorContext):
            raise ValueError("context record")
        _runtime_provenance(payloads["runtime-provenance.json"], run_id, context)
        components = tuple(
            NetworkChannelComponent(
                role,
                payloads[f"{role.value}.raw"],
                payloads[f"{role.value}.terminal.json"],
            )
            for role in NetworkChannelComponentRole
        )
        records = build_production_network_channel_stream(context, components)
    except (ValueError, NetworkChannelCaptureError) as exc:
        raise NetworkChannelCaptureRunError(
            "native capture cannot form a production network channel"
        ) from exc
    terminal = records[-1]
    if not isinstance(terminal, NetworkSensorHealth):
        raise NetworkChannelCaptureRunError("network terminal health is missing")
    event_count = len(records) - 3
    outcome = _outcome(terminal, event_count)
    stream_bytes = b"".join(encode_network_sensor_record(item) for item in records)
    if payloads["network.jsonl"] != stream_bytes:
        raise NetworkChannelCaptureRunError("derived stream disagrees")
    outcome_bytes = encode_sensor_channel_outcome(outcome)
    if payloads["network-channel-outcome.json"] != outcome_bytes:
        raise NetworkChannelCaptureRunError("derived outcome disagrees")
    report_bytes = _canonical(
        {
            "schema_version": NETWORK_CHANNEL_FINALIZATION_REPORT_SCHEMA_V01,
            "run_id": run_id,
            "source_capture_manifest_sha256": source_manifest_sha256,
            "network_jsonl_sha256": _sha256(stream_bytes),
            "channel_outcome_sha256": _sha256(outcome_bytes),
            "event_count": event_count,
            "lost_record_count": outcome.lost_records,
            "disposition": outcome.disposition.value,
            "failure_code": outcome.reason_code,
        }
    )
    if payloads["finalization-report.json"] != report_bytes:
        raise NetworkChannelCaptureRunError(
            "derived finalization report disagrees"
        )
    return NetworkChannelCaptureRun(
        output_directory=root,
        run_id=run_id,
        event_count=event_count,
        lost_record_count=outcome.lost_records or 0,
        disposition=outcome.disposition,
        manifest_sha256=_sha256(package_manifest_bytes),
    )


def materialize_network_channel_capture(
    native_capture_directory: Path,
    output_directory: Path,
) -> NetworkChannelCaptureRun:
    """Verify native evidence and atomically publish a self-contained channel."""

    source = Path(native_capture_directory)
    destination = Path(output_directory)
    if not source.is_absolute() or not destination.is_absolute():
        raise NetworkChannelCaptureRunError("all paths must be absolute")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    _real_directory_chain(source, "native capture directory")
    _real_directory_chain(destination.parent, "output parent")
    try:
        entries = {path.name for path in source.iterdir()}
    except OSError as exc:
        raise NetworkChannelCaptureRunError(
            "native capture directory cannot be read"
        ) from exc
    if entries != _SOURCE_FILES | {"manifest.json"}:
        raise NetworkChannelCaptureRunError("native capture file set is invalid")
    manifest_bytes = _read(source / "manifest.json", "capture manifest")
    run_id, bindings = _manifest(manifest_bytes)
    source_payloads = {
        name: _bound(source, bindings, name) for name in sorted(_SOURCE_FILES)
    }
    try:
        context = decode_network_sensor_record(source_payloads["context.jsonl"])
        if not isinstance(context, NetworkSensorContext):
            raise ValueError("context record")
        _runtime_provenance(source_payloads["runtime-provenance.json"], run_id, context)
        components = tuple(
            NetworkChannelComponent(
                role,
                source_payloads[f"{role.value}.raw"],
                source_payloads[f"{role.value}.terminal.json"],
            )
            for role in NetworkChannelComponentRole
        )
        records = build_production_network_channel_stream(context, components)
    except (ValueError, NetworkChannelCaptureError) as exc:
        raise NetworkChannelCaptureRunError(
            "native capture cannot form a production network channel"
        ) from exc
    terminal = records[-1]
    if not isinstance(terminal, NetworkSensorHealth):
        raise NetworkChannelCaptureRunError("network terminal health is missing")
    event_count = len(records) - 3
    outcome = _outcome(terminal, event_count)
    stream_bytes = b"".join(encode_network_sensor_record(item) for item in records)
    outcome_bytes = encode_sensor_channel_outcome(outcome)
    report_bytes = _canonical(
        {
            "schema_version": NETWORK_CHANNEL_FINALIZATION_REPORT_SCHEMA_V01,
            "run_id": run_id,
            "source_capture_manifest_sha256": _sha256(manifest_bytes),
            "network_jsonl_sha256": _sha256(stream_bytes),
            "channel_outcome_sha256": _sha256(outcome_bytes),
            "event_count": event_count,
            "lost_record_count": outcome.lost_records,
            "disposition": outcome.disposition.value,
            "failure_code": outcome.reason_code,
        }
    )
    artifacts = {
        **source_payloads,
        "native-capture-manifest.json": manifest_bytes,
        "network.jsonl": stream_bytes,
        "network-channel-outcome.json": outcome_bytes,
        "finalization-report.json": report_bytes,
    }
    package_manifest_bytes = _canonical(
        {
            "schema_version": NETWORK_CHANNEL_PACKAGE_MANIFEST_SCHEMA_V01,
            "run_id": run_id,
            "source_capture_manifest_sha256": _sha256(manifest_bytes),
            "files": [
                {
                    "name": name,
                    "sha256": _sha256(payload),
                    "size_bytes": len(payload),
                }
                for name, payload in sorted(artifacts.items())
            ],
        }
    )
    partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    partial.mkdir(mode=0o700)
    try:
        for name, payload in sorted(artifacts.items()):
            _publish(partial / name, payload, 0o400 if name.endswith(".raw") else 0o600)
        _publish(partial / "manifest.json", package_manifest_bytes, 0o400)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        os.rename(partial, destination)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return verify_network_channel_capture(destination)
