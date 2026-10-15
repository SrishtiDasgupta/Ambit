"""Source-bound finalization of one production filesystem capture."""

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

from .filesystem_channel_bundle_adapter import (
    FILESYSTEM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
)
from .filesystem_sensor_capture import (
    FilesystemCaptureFinalizationError,
    build_filesystem_sensor_stream_from_bytes,
)
from .schemas.filesystem_sensor_records import (
    FilesystemOperationEvent,
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorStatus,
)
from .schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from .storage.json_sensor_bundle import encode_sensor_channel_outcome
from .storage.jsonl_filesystem_sensor_records import (
    FilesystemSensorRecordDecodeError,
    decode_filesystem_sensor_record,
    encode_filesystem_sensor_record,
)


FILESYSTEM_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01 = (
    "ambit.filesystem-channel-native-capture-manifest/v0.1"
)
FILESYSTEM_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01 = (
    "ambit.filesystem-channel-runtime-provenance/v0.1"
)
FILESYSTEM_CHANNEL_FINALIZATION_REPORT_SCHEMA_V01 = (
    "ambit.filesystem-channel-finalization-report/v0.1"
)
FILESYSTEM_CHANNEL_PACKAGE_MANIFEST_SCHEMA_V01 = (
    "ambit.filesystem-channel-package-manifest/v0.1"
)
_SOURCE_FILES = {
    "collector-terminal.json",
    "collector.stderr",
    "context.jsonl",
    "filesystem.raw",
    "runtime-provenance.json",
}
_PACKAGE_FILES = _SOURCE_FILES | {
    "filesystem-channel-outcome.json",
    "filesystem.jsonl",
    "finalization-report.json",
    "native-capture-manifest.json",
}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAXIMUM_FILE_BYTES = 2 * 1024 * 1024 * 1024


class FilesystemChannelCaptureRunError(RuntimeError):
    """Raised when native filesystem evidence cannot form a channel package."""


@dataclass(frozen=True)
class FilesystemChannelCaptureRun:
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
            raise FilesystemChannelCaptureRunError(f"{label} is unavailable") from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise FilesystemChannelCaptureRunError(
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
        raise FilesystemChannelCaptureRunError(f"cannot read {label}") from exc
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
        raise FilesystemChannelCaptureRunError(f"{label} changed while reading")
    return payload


def _manifest(payload: bytes) -> tuple[str, dict[str, tuple[str, int]]]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemChannelCaptureRunError("capture manifest is invalid") from exc
    if (
        not isinstance(value, dict)
        or set(value) != {"schema_version", "run_id", "files"}
        or value["schema_version"]
        != FILESYSTEM_CHANNEL_NATIVE_CAPTURE_MANIFEST_SCHEMA_V01
        or not isinstance(value["run_id"], str)
        or _SAFE_RUN_ID.fullmatch(value["run_id"]) is None
        or not isinstance(value["files"], list)
        or _canonical(value) != payload
    ):
        raise FilesystemChannelCaptureRunError("capture manifest is invalid")
    bindings: dict[str, tuple[str, int]] = {}
    for item in value["files"]:
        if not isinstance(item, dict) or set(item) != {
            "name",
            "sha256",
            "size_bytes",
        }:
            raise FilesystemChannelCaptureRunError("capture manifest binding is invalid")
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
            or size > _MAXIMUM_FILE_BYTES
        ):
            raise FilesystemChannelCaptureRunError("capture manifest binding is invalid")
        bindings[name] = (digest, size)
    if set(bindings) != _SOURCE_FILES:
        raise FilesystemChannelCaptureRunError("capture manifest file set is incomplete")
    return value["run_id"], bindings


def _package_manifest(
    payload: bytes,
) -> tuple[str, str, dict[str, tuple[str, int]]]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemChannelCaptureRunError("package manifest is invalid") from exc
    if (
        not isinstance(value, dict)
        or set(value)
        != {"schema_version", "run_id", "source_capture_manifest_sha256", "files"}
        or value["schema_version"] != FILESYSTEM_CHANNEL_PACKAGE_MANIFEST_SCHEMA_V01
        or not isinstance(value["run_id"], str)
        or _SAFE_RUN_ID.fullmatch(value["run_id"]) is None
        or not isinstance(value["source_capture_manifest_sha256"], str)
        or _SHA256.fullmatch(value["source_capture_manifest_sha256"]) is None
        or not isinstance(value["files"], list)
        or _canonical(value) != payload
    ):
        raise FilesystemChannelCaptureRunError("package manifest is invalid")
    bindings: dict[str, tuple[str, int]] = {}
    for item in value["files"]:
        if not isinstance(item, dict) or set(item) != {
            "name",
            "sha256",
            "size_bytes",
        }:
            raise FilesystemChannelCaptureRunError(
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
            raise FilesystemChannelCaptureRunError(
                "package manifest binding is invalid"
            )
        bindings[name] = (digest, size)
    if set(bindings) != _PACKAGE_FILES:
        raise FilesystemChannelCaptureRunError(
            "package manifest file set is incomplete"
        )
    return value["run_id"], value["source_capture_manifest_sha256"], bindings


def _bound(root: Path, bindings: dict[str, tuple[str, int]], name: str) -> bytes:
    payload = _read(
        root / name,
        name,
        allow_empty=name in {"collector.stderr", "filesystem.raw"},
    )
    digest, size = bindings[name]
    if _sha256(payload) != digest or len(payload) != size:
        raise FilesystemChannelCaptureRunError(f"capture artifact {name} disagrees")
    return payload


def _runtime_provenance(
    payload: bytes, run_id: str, context: FilesystemSensorContext
) -> None:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemChannelCaptureRunError("runtime provenance is invalid") from exc
    scope = value.get("scope") if isinstance(value, dict) else None
    configuration = value.get("configuration") if isinstance(value, dict) else None
    inputs = value.get("inputs") if isinstance(value, dict) else None
    if (
        not isinstance(value, dict)
        or set(value)
        != {"schema_version", "run_id", "scope", "configuration", "inputs"}
        or value["schema_version"]
        != FILESYSTEM_CHANNEL_RUNTIME_PROVENANCE_SCHEMA_V01
        or value["run_id"] != run_id
        or scope
        != {
            "match": context.scope_match.value,
            "target_cgroup_id": context.target_cgroup_id,
            "target_cgroup_path": context.target_cgroup_path,
        }
        or configuration
        != {
            "drain_interval_microseconds": context.drain_interval_microseconds,
            "ring_capacity_bytes": context.ring_buffer_capacity_bytes,
        }
        or not isinstance(inputs, list)
        or len(inputs) != 2
        or [item.get("role") for item in inputs if isinstance(item, dict)]
        != ["bpf-object", "collector"]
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
        raise FilesystemChannelCaptureRunError("runtime provenance is invalid")


def _outcome(
    terminal: FilesystemSensorHealth, event_count: int
) -> SensorChannelOutcome:
    lost = terminal.kernel_operations_observed - terminal.events_written
    if lost < 0:
        raise FilesystemChannelCaptureRunError(
            "filesystem terminal counters are invalid"
        )
    if terminal.status is FilesystemSensorStatus.FAILED:
        disposition = SensorTerminalDisposition.FAILED
        reason = terminal.error_code or "filesystem-terminal-failed"
    elif lost:
        disposition = SensorTerminalDisposition.FAILED
        reason = "filesystem-loss-detected"
    elif event_count:
        disposition = SensorTerminalDisposition.COLLECTED
        reason = None
    else:
        disposition = SensorTerminalDisposition.COLLECTED_EMPTY
        reason = None
    return SensorChannelOutcome(
        channel=SensorChannel.FILESYSTEM,
        disposition=disposition,
        evidence_artifact_ids=FILESYSTEM_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
        observed_records=event_count,
        lost_records=lost,
        reason_code=reason,
    )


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


def verify_filesystem_channel_capture(
    package_directory: Path,
) -> FilesystemChannelCaptureRun:
    """Independently replay one sealed filesystem channel package."""

    root = Path(package_directory)
    if not root.is_absolute():
        raise FilesystemChannelCaptureRunError("package path must be absolute")
    _real_directory_chain(root, "filesystem channel package")
    try:
        entries = {path.name for path in root.iterdir()}
    except OSError as exc:
        raise FilesystemChannelCaptureRunError("package cannot be read") from exc
    if entries != _PACKAGE_FILES | {"manifest.json"}:
        raise FilesystemChannelCaptureRunError("package file set is invalid")
    package_manifest_bytes = _read(root / "manifest.json", "package manifest")
    run_id, source_manifest_sha256, bindings = _package_manifest(
        package_manifest_bytes
    )
    payloads: dict[str, bytes] = {}
    for name in sorted(_PACKAGE_FILES):
        payload = _read(
            root / name,
            f"package artifact {name}",
            allow_empty=name in {"collector.stderr", "filesystem.raw"},
        )
        digest, size = bindings[name]
        if _sha256(payload) != digest or len(payload) != size:
            raise FilesystemChannelCaptureRunError(
                f"package artifact {name} disagrees"
            )
        payloads[name] = payload
    native_manifest = payloads["native-capture-manifest.json"]
    if _sha256(native_manifest) != source_manifest_sha256:
        raise FilesystemChannelCaptureRunError("native capture manifest disagrees")
    native_run_id, native_bindings = _manifest(native_manifest)
    if native_run_id != run_id:
        raise FilesystemChannelCaptureRunError("package run identity disagrees")
    for name in _SOURCE_FILES:
        digest, size = native_bindings[name]
        if _sha256(payloads[name]) != digest or len(payloads[name]) != size:
            raise FilesystemChannelCaptureRunError(
                f"native capture artifact {name} disagrees"
            )
    try:
        context = decode_filesystem_sensor_record(payloads["context.jsonl"])
        if not isinstance(context, FilesystemSensorContext):
            raise ValueError("context record")
        _runtime_provenance(payloads["runtime-provenance.json"], run_id, context)
        records = build_filesystem_sensor_stream_from_bytes(
            payloads["filesystem.raw"],
            payloads["collector-terminal.json"],
            context,
        )
    except (
        FilesystemCaptureFinalizationError,
        FilesystemSensorRecordDecodeError,
        ValueError,
    ) as exc:
        raise FilesystemChannelCaptureRunError(
            "native capture cannot form a production filesystem channel"
        ) from exc
    terminal = records[-1]
    if not isinstance(terminal, FilesystemSensorHealth):
        raise FilesystemChannelCaptureRunError("filesystem terminal health is missing")
    event_count = sum(isinstance(item, FilesystemOperationEvent) for item in records)
    outcome = _outcome(terminal, event_count)
    stream_bytes = b"".join(encode_filesystem_sensor_record(item) for item in records)
    if payloads["filesystem.jsonl"] != stream_bytes:
        raise FilesystemChannelCaptureRunError("derived stream disagrees")
    outcome_bytes = encode_sensor_channel_outcome(outcome)
    if payloads["filesystem-channel-outcome.json"] != outcome_bytes:
        raise FilesystemChannelCaptureRunError("derived outcome disagrees")
    report_bytes = _canonical(
        {
            "schema_version": FILESYSTEM_CHANNEL_FINALIZATION_REPORT_SCHEMA_V01,
            "run_id": run_id,
            "source_capture_manifest_sha256": source_manifest_sha256,
            "filesystem_jsonl_sha256": _sha256(stream_bytes),
            "channel_outcome_sha256": _sha256(outcome_bytes),
            "event_count": event_count,
            "lost_record_count": outcome.lost_records,
            "disposition": outcome.disposition.value,
            "failure_code": outcome.reason_code,
        }
    )
    if payloads["finalization-report.json"] != report_bytes:
        raise FilesystemChannelCaptureRunError(
            "derived finalization report disagrees"
        )
    return FilesystemChannelCaptureRun(
        output_directory=root,
        run_id=run_id,
        event_count=event_count,
        lost_record_count=outcome.lost_records or 0,
        disposition=outcome.disposition,
        manifest_sha256=_sha256(package_manifest_bytes),
    )


def materialize_filesystem_channel_capture(
    native_capture_directory: Path,
    output_directory: Path,
) -> FilesystemChannelCaptureRun:
    """Verify native evidence and atomically publish a filesystem channel."""

    source = Path(native_capture_directory)
    destination = Path(output_directory)
    if not source.is_absolute() or not destination.is_absolute():
        raise FilesystemChannelCaptureRunError("all paths must be absolute")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    _real_directory_chain(source, "native capture directory")
    _real_directory_chain(destination.parent, "output parent")
    try:
        entries = {path.name for path in source.iterdir()}
    except OSError as exc:
        raise FilesystemChannelCaptureRunError(
            "native capture directory cannot be read"
        ) from exc
    if entries != _SOURCE_FILES | {"manifest.json"}:
        raise FilesystemChannelCaptureRunError("native capture file set is invalid")
    manifest_bytes = _read(source / "manifest.json", "capture manifest")
    run_id, bindings = _manifest(manifest_bytes)
    source_payloads = {
        name: _bound(source, bindings, name) for name in sorted(_SOURCE_FILES)
    }
    try:
        context = decode_filesystem_sensor_record(source_payloads["context.jsonl"])
        if not isinstance(context, FilesystemSensorContext):
            raise ValueError("context record")
        _runtime_provenance(
            source_payloads["runtime-provenance.json"], run_id, context
        )
        records = build_filesystem_sensor_stream_from_bytes(
            source_payloads["filesystem.raw"],
            source_payloads["collector-terminal.json"],
            context,
        )
    except (
        FilesystemCaptureFinalizationError,
        FilesystemSensorRecordDecodeError,
        ValueError,
    ) as exc:
        raise FilesystemChannelCaptureRunError(
            "native capture cannot form a production filesystem channel"
        ) from exc
    terminal = records[-1]
    if not isinstance(terminal, FilesystemSensorHealth):
        raise FilesystemChannelCaptureRunError("filesystem terminal health is missing")
    event_count = sum(isinstance(item, FilesystemOperationEvent) for item in records)
    outcome = _outcome(terminal, event_count)
    stream_bytes = b"".join(encode_filesystem_sensor_record(item) for item in records)
    outcome_bytes = encode_sensor_channel_outcome(outcome)
    report_bytes = _canonical(
        {
            "schema_version": FILESYSTEM_CHANNEL_FINALIZATION_REPORT_SCHEMA_V01,
            "run_id": run_id,
            "source_capture_manifest_sha256": _sha256(manifest_bytes),
            "filesystem_jsonl_sha256": _sha256(stream_bytes),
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
        "filesystem.jsonl": stream_bytes,
        "filesystem-channel-outcome.json": outcome_bytes,
        "finalization-report.json": report_bytes,
    }
    package_manifest_bytes = _canonical(
        {
            "schema_version": FILESYSTEM_CHANNEL_PACKAGE_MANIFEST_SCHEMA_V01,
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
    return verify_filesystem_channel_capture(destination)
