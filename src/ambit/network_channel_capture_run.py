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
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_FILE_BYTES = 268_435_456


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
        or not value["run_id"].strip()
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
    manifest_bytes = _read(source / "manifest.json", "capture manifest")
    run_id, bindings = _manifest(manifest_bytes)
    source_payloads = {
        name: _bound(source, bindings, name) for name in sorted(_SOURCE_FILES)
    }
    try:
        context = decode_network_sensor_record(source_payloads["context.jsonl"])
        if not isinstance(context, NetworkSensorContext):
            raise ValueError("context record")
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
    return NetworkChannelCaptureRun(
        output_directory=destination,
        run_id=run_id,
        event_count=event_count,
        lost_record_count=outcome.lost_records or 0,
        disposition=outcome.disposition,
        manifest_sha256=_sha256(package_manifest_bytes),
    )
