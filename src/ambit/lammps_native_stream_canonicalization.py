"""Replay native LAMMPS captures into canonical, loss-accounted channel packages."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from .filesystem_channel_capture_run import (
    materialize_filesystem_channel_capture,
    verify_filesystem_channel_capture,
)
from .lammps_native_evidence_import import verify_lammps_native_evidence_import
from .network_channel_capture_run import (
    materialize_network_channel_capture,
    verify_network_channel_capture,
)
from .process_channel_capture_run import (
    materialize_process_channel_capture,
    verify_process_channel_capture,
)


SCHEMA = "ambit.lammps-native-stream-canonicalization/v0.1"
STATUS = "native-streams-canonicalized-binding-pending"
AUTHORITY_COVERAGE = "process-binding-and-applicability-pending"
IMPORT_IDENTITIES = {
    (
        "ambit.lammps-native-evidence-import/v0.3",
        "native-evidence-imported-rank-bound-not-measured",
    ),
    (
        "ambit.lammps-native-evidence-import/v0.4",
        "native-evidence-imported-invocation-preregistered-not-measured",
    ),
    (
        "ambit.lammps-native-evidence-import/v0.5",
        "native-evidence-imported-live-applicability-not-measured",
    ),
    (
        "ambit.lammps-native-evidence-import/v0.6",
        "native-evidence-imported-live-applicability-not-measured",
    ),
}
CHANNELS = ("process-lifecycle", "filesystem", "network-service")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_MAX_BYTES = 2 * 1024 * 1024 * 1024


class LammpsNativeStreamCanonicalizationError(ValueError):
    """Raised when native channel evidence cannot be canonicalized exactly."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _read(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_BYTES
            or (before.st_size < 1 and not allow_empty)
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsNativeStreamCanonicalizationError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsNativeStreamCanonicalizationError(f"{field} changed while read")
    return payload


def _document(payload: bytes, field: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsNativeStreamCanonicalizationError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise LammpsNativeStreamCanonicalizationError(f"{field} is noncanonical")
    return value


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _manifest(root: Path) -> bytes:
    lines = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise LammpsNativeStreamCanonicalizationError(
                "canonicalization contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode):
            name = path.relative_to(root).as_posix()
            if name != "SHA256SUMS":
                lines.append(f"{_sha(_read(path, name, allow_empty=True))}  {name}\n")
        elif not stat.S_ISDIR(metadata.st_mode):
            raise LammpsNativeStreamCanonicalizationError(
                "canonicalization contains a special file"
            )
    return "".join(lines).encode("ascii")


def _parse_manifest(payload: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise LammpsNativeStreamCanonicalizationError(
            "outer manifest is invalid"
        ) from exc
    for line in lines:
        fields = line.split("  ", 1)
        if (
            len(fields) != 2
            or _SHA.fullmatch(fields[0]) is None
            or not fields[1]
            or fields[1].startswith("/")
            or ".." in Path(fields[1]).parts
            or fields[1] in result
        ):
            raise LammpsNativeStreamCanonicalizationError(
                "outer manifest is invalid"
            )
        result[fields[1]] = fields[0]
    if not result:
        raise LammpsNativeStreamCanonicalizationError("outer manifest is empty")
    return result


def _channel_functions(channel: str):
    return {
        "process-lifecycle": (
            materialize_process_channel_capture,
            verify_process_channel_capture,
        ),
        "filesystem": (
            materialize_filesystem_channel_capture,
            verify_filesystem_channel_capture,
        ),
        "network-service": (
            materialize_network_channel_capture,
            verify_network_channel_capture,
        ),
    }[channel]


def _channel_result(
    node: str,
    channel: str,
    result: object,
    *,
    local_task_id: int | None = None,
) -> dict[str, object]:
    disposition = getattr(getattr(result, "disposition", None), "value", None)
    lost = getattr(result, "lost_record_count", None)
    if (
        getattr(result, "run_id", None) is None
        or not isinstance(lost, int)
        or lost != 0
        or disposition not in {"collected", "collected-empty"}
    ):
        raise LammpsNativeStreamCanonicalizationError(
            "canonical native streams must be qualified and loss-free"
        )
    value = {
        "node_name": node,
        "channel": channel,
        "event_count": getattr(result, "event_count"),
        "lost_record_count": lost,
        "disposition": disposition,
        "manifest_sha256": getattr(result, "manifest_sha256"),
    }
    if local_task_id is not None:
        value["local_task_id"] = local_task_id
    return value


def create_lammps_native_stream_canonicalization(
    *,
    native_import: Path,
    expected_native_import_manifest_sha256: str,
    runtime_zipapp_sha256: str,
    destination: Path,
) -> dict[str, object]:
    """Replay every native node stream and publish canonical channel packages."""

    source = Path(native_import)
    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if (
        not source.is_absolute()
        or not output.is_absolute()
        or _SHA.fullmatch(expected_native_import_manifest_sha256) is None
        or _SHA.fullmatch(runtime_zipapp_sha256) is None
        or output.exists()
        or output.is_symlink()
        or partial.exists()
        or partial.is_symlink()
        or not output.parent.is_dir()
        or output.parent.is_symlink()
    ):
        raise LammpsNativeStreamCanonicalizationError(
            "canonicalization request is invalid"
        )
    import_manifest = _read(source / "SHA256SUMS", "native import manifest")
    if _sha(import_manifest) != expected_native_import_manifest_sha256:
        raise LammpsNativeStreamCanonicalizationError(
            "native import manifest digest disagrees"
        )
    imported = verify_lammps_native_evidence_import(source)
    nodes = imported.get("nodes")
    if (
        (imported.get("schema_version"), imported.get("status"))
        not in IMPORT_IDENTITIES
        or imported.get("verification") != "pass"
        or not isinstance(nodes, list)
        or not nodes
    ):
        raise LammpsNativeStreamCanonicalizationError(
            "rank-bound native import is required"
        )
    node_names = [item.get("node_name") for item in nodes if isinstance(item, dict)]
    if (
        len(node_names) != len(nodes)
        or any(not isinstance(item, str) or not item for item in node_names)
        or len(set(node_names)) != len(node_names)
    ):
        raise LammpsNativeStreamCanonicalizationError("native import nodes are invalid")
    try:
        partial.mkdir(mode=0o700)
        results: list[dict[str, object]] = []
        for node in node_names:
            assert isinstance(node, str)
            node_root = partial / "nodes" / node
            node_root.mkdir(mode=0o700, parents=True)
            for channel in CHANNELS[:2]:
                materialize, _verify = _channel_functions(channel)
                result = materialize(
                    source / "nodes" / node / "streams" / channel,
                    node_root / channel,
                )
                if getattr(result, "run_id", None) != imported.get("run_id"):
                    raise LammpsNativeStreamCanonicalizationError(
                        "canonical stream run identity disagrees"
                    )
                results.append(_channel_result(node, channel, result))
            network_source = source / "nodes" / node / "streams" / "network-service"
            rank_roots = sorted(
                (
                    path
                    for path in network_source.iterdir()
                    if path.is_dir() and re.fullmatch(r"rank-(0|[1-9][0-9]*)", path.name)
                ),
                key=lambda path: int(path.name.removeprefix("rank-")),
            ) if network_source.is_dir() else []
            if rank_roots:
                if [int(path.name.removeprefix("rank-")) for path in rank_roots] != list(
                    range(len(rank_roots))
                ):
                    raise LammpsNativeStreamCanonicalizationError(
                        "network rank stream coverage is incomplete"
                    )
                (node_root / "network-service").mkdir(mode=0o700)
                for rank_root in rank_roots:
                    local_task_id = int(rank_root.name.removeprefix("rank-"))
                    result = materialize_network_channel_capture(
                        rank_root,
                        node_root / "network-service" / rank_root.name,
                    )
                    results.append(
                        _channel_result(
                            node,
                            "network-service",
                            result,
                            local_task_id=local_task_id,
                        )
                    )
            else:
                result = materialize_network_channel_capture(
                    network_source, node_root / "network-service"
                )
                results.append(_channel_result(node, "network-service", result))
        source_binding = {
            "schema_version": "ambit.lammps-native-stream-source-binding/v0.1",
            "native_import": str(source),
            "native_import_manifest_sha256": expected_native_import_manifest_sha256,
            "runtime_zipapp_sha256": runtime_zipapp_sha256,
        }
        index: dict[str, object] = {
            "schema_version": SCHEMA,
            "status": STATUS,
            "run_id": imported["run_id"],
            "job_id": imported["job_id"],
            "step_number": imported["step_number"],
            "task_identity_count": imported["task_identity_count"],
            "node_count": len(node_names),
            "channel_count": len(results),
            "channels": results,
            "authority_coverage": AUTHORITY_COVERAGE,
            "verification": "pass",
        }
        _write(partial / "source-binding.json", _canonical(source_binding))
        _write(partial / "canonicalization-index.json", _canonical(index))
        _write(partial / "SHA256SUMS", _manifest(partial))
        if verify_lammps_native_stream_canonicalization(partial) != index:
            raise LammpsNativeStreamCanonicalizationError(
                "created canonicalization replay disagrees"
            )
        partial.rename(output)
        return index
    except Exception:
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise


def verify_lammps_native_stream_canonicalization(
    directory: Path,
) -> dict[str, object]:
    """Replay a sealed native-stream canonicalization package."""

    root = Path(directory)
    bindings = _parse_manifest(_read(root / "SHA256SUMS", "outer manifest"))
    observed = {
        item.relative_to(root).as_posix()
        for item in root.rglob("*")
        if item.is_file() and item.name != "SHA256SUMS"
    }
    if set(bindings) != observed:
        raise LammpsNativeStreamCanonicalizationError(
            "outer manifest membership disagrees"
        )
    for name, digest in bindings.items():
        if _sha(_read(root / name, name, allow_empty=True)) != digest:
            raise LammpsNativeStreamCanonicalizationError(
                "outer manifest digest disagrees"
            )
    source_binding = _document(
        _read(root / "source-binding.json", "source binding"), "source binding"
    )
    source = Path(str(source_binding.get("native_import")))
    expected_source_digest = source_binding.get("native_import_manifest_sha256")
    runtime_zipapp_sha256 = source_binding.get("runtime_zipapp_sha256")
    if (
        source_binding.get("schema_version")
        != "ambit.lammps-native-stream-source-binding/v0.1"
        or not source.is_absolute()
        or not isinstance(expected_source_digest, str)
        or _SHA.fullmatch(expected_source_digest) is None
        or not isinstance(runtime_zipapp_sha256, str)
        or _SHA.fullmatch(runtime_zipapp_sha256) is None
        or _sha(_read(source / "SHA256SUMS", "native import manifest"))
        != expected_source_digest
    ):
        raise LammpsNativeStreamCanonicalizationError("source binding disagrees")
    imported = verify_lammps_native_evidence_import(source)
    index = _document(
        _read(root / "canonicalization-index.json", "canonicalization index"),
        "canonicalization index",
    )
    channels = index.get("channels")
    if (
        index.get("schema_version") != SCHEMA
        or index.get("status") != STATUS
        or index.get("authority_coverage") != AUTHORITY_COVERAGE
        or index.get("verification") != "pass"
        or index.get("run_id") != imported.get("run_id")
        or index.get("job_id") != imported.get("job_id")
        or index.get("step_number") != imported.get("step_number")
        or index.get("task_identity_count") != imported.get("task_identity_count")
        or not isinstance(channels, list)
        or index.get("channel_count") != len(channels)
    ):
        raise LammpsNativeStreamCanonicalizationError(
            "canonicalization index is invalid"
        )
    replayed = []
    for item in channels:
        if not isinstance(item, dict):
            raise LammpsNativeStreamCanonicalizationError(
                "canonical channel entry is invalid"
            )
        node = item.get("node_name")
        channel = item.get("channel")
        local_task_id = item.get("local_task_id")
        if not isinstance(node, str) or channel not in CHANNELS:
            raise LammpsNativeStreamCanonicalizationError(
                "canonical channel identity is invalid"
            )
        _materialize, verify = _channel_functions(str(channel))
        if local_task_id is not None:
            if (
                channel != "network-service"
                or isinstance(local_task_id, bool)
                or not isinstance(local_task_id, int)
                or local_task_id < 0
            ):
                raise LammpsNativeStreamCanonicalizationError(
                    "canonical channel rank identity is invalid"
                )
            channel_root = root / "nodes" / node / str(channel) / f"rank-{local_task_id}"
        else:
            channel_root = root / "nodes" / node / str(channel)
        result = verify(channel_root)
        replayed.append(
            _channel_result(
                node, str(channel), result, local_task_id=local_task_id
            )
        )
    if replayed != channels:
        raise LammpsNativeStreamCanonicalizationError(
            "canonical channel replay disagrees"
        )
    nodes = {item["node_name"] for item in channels}
    if (
        index.get("node_count") != len(nodes)
        or any(
            {item["channel"] for item in channels if item["node_name"] == node}
            != set(CHANNELS)
            for node in nodes
        )
    ):
        raise LammpsNativeStreamCanonicalizationError(
            "canonical channel coverage is incomplete"
        )
    return index
