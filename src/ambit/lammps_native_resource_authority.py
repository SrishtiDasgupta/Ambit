"""Derive topology-generic filesystem/network authority from native LAMMPS streams."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
from collections.abc import Iterable
from pathlib import Path

from .native_step_derivation_context import NativeStepDerivationContext

from .authority_observation_projection import (
    project_filesystem_authority_observations_for_task_vertices,
    project_network_authority_observations_for_task_vertices,
)
from .filesystem_operation_normalizer import normalize_filesystem_open_operations
from .filesystem_process_binding import bind_filesystem_operations_to_processes
from .lammps_native_rank_process_binding import (
    LammpsNativeRankProcessBindingError,
    verify_lammps_native_rank_process_binding,
)
from .lammps_native_stream_canonicalization import (
    LammpsNativeStreamCanonicalizationError,
    verify_lammps_native_stream_canonicalization,
)
from .network_operation_normalizer import normalize_network_operations
from .network_process_binding import bind_network_operations_to_processes
from .schemas.task_authority import AuthorityObservation
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
)
from .storage.json_task_authority import (
    decode_authority_observations,
    encode_authority_observations,
)
from .storage.jsonl_filesystem_operations import encode_filesystem_operation_record
from .storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_stream
from .storage.jsonl_network_operations import encode_network_operation_record
from .storage.jsonl_network_sensor_records import decode_network_sensor_stream
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream


SCHEMA = "ambit.lammps-native-resource-authority/v0.2"
STATUS = "native-resource-authority-observations-qualified"
AUTHORITY_COVERAGE = "resource-policy-and-execution-observations-pending"
TASK_ID = "task:lammps-lj-recovery:v2"
_SHA = re.compile(r"^[0-9a-f]{64}$")
_FILES = {
    "SHA256SUMS",
    "authority-observations.jsonl",
    "qualification.json",
    "source-binding.json",
    "normalized-operations",
}
_MAX_BYTES = 2 * 1024 * 1024 * 1024


class LammpsNativeResourceAuthorityError(ValueError):
    """Raised when native resource observations cannot be replayed exactly."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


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
            or before.st_mode & stat.S_IWOTH
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsNativeResourceAuthorityError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsNativeResourceAuthorityError(f"{field} changed while read")
    return payload


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha_chunks(chunks: Iterable[bytes]) -> str:
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(chunk)
    return digest.hexdigest()


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _stable_file_sha256(path: Path, field: str) -> str:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_mode & stat.S_IWOTH:
            raise OSError("unsafe")
        digest = hashlib.sha256()
        size = 0
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsNativeResourceAuthorityError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or size != before.st_size:
        raise LammpsNativeResourceAuthorityError(f"{field} changed while read")
    return digest.hexdigest()


class _AuthorityObservationSpool:
    """Disk-backed canonical ordering and uniqueness for large observation sets."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._connection = sqlite3.connect(path)
        os.chmod(path, 0o600)
        self._connection.execute("PRAGMA journal_mode=OFF")
        self._connection.execute("PRAGMA synchronous=OFF")
        self._connection.execute("PRAGMA temp_store=FILE")
        self._connection.execute(
            "CREATE TABLE observations ("
            "record_id TEXT PRIMARY KEY, "
            "source_operation_record_id TEXT NOT NULL UNIQUE, "
            "payload BLOB NOT NULL)"
        )
        self._count = 0

    @property
    def count(self) -> int:
        return self._count

    def add(self, values: tuple[AuthorityObservation, ...]) -> None:
        try:
            self._connection.executemany(
                "INSERT INTO observations VALUES (?, ?, ?)",
                (
                    (
                        item.record_id,
                        item.source_operation_record_id,
                        encode_authority_observations((item,)),
                    )
                    for item in values
                ),
            )
            self._connection.commit()
        except sqlite3.IntegrityError as exc:
            raise LammpsNativeResourceAuthorityError(
                "resource observations are duplicated or invalid"
            ) from exc
        self._count += len(values)

    def write(self, path: Path) -> None:
        descriptor = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o400,
        )
        try:
            for (payload,) in self._connection.execute(
                "SELECT payload FROM observations ORDER BY record_id"
            ):
                view = memoryview(payload)
                while view:
                    written = os.write(descriptor, view)
                    if written < 1:
                        raise OSError("short write")
                    view = view[written:]
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def matches(self, path: Path) -> bool:
        descriptor = -1
        try:
            descriptor = os.open(
                path,
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
            )
            before = os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode) or before.st_mode & stat.S_IWOTH:
                return False
            for (payload,) in self._connection.execute(
                "SELECT payload FROM observations ORDER BY record_id"
            ):
                remaining = len(payload)
                chunks: list[bytes] = []
                while remaining:
                    chunk = os.read(descriptor, remaining)
                    if not chunk:
                        return False
                    chunks.append(chunk)
                    remaining -= len(chunk)
                if b"".join(chunks) != payload:
                    return False
            if os.read(descriptor, 1):
                return False
            after = os.fstat(descriptor)
        except OSError as exc:
            raise LammpsNativeResourceAuthorityError(
                "authority observations is unavailable or unsafe"
            ) from exc
        finally:
            if descriptor >= 0:
                os.close(descriptor)
        identity = lambda item: (  # noqa: E731
            item.st_dev,
            item.st_ino,
            item.st_mode,
            item.st_size,
            item.st_mtime_ns,
            item.st_ctime_ns,
        )
        return identity(before) == identity(after)

    def close(self) -> None:
        self._connection.close()


def _manifest(root: Path) -> bytes:
    names = []
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        relative = path.relative_to(root).as_posix()
        if stat.S_ISLNK(metadata.st_mode):
            raise LammpsNativeResourceAuthorityError(
                "resource authority package contains a symlink"
            )
        if stat.S_ISREG(metadata.st_mode) and relative != "SHA256SUMS":
            names.append(relative)
        elif not stat.S_ISREG(metadata.st_mode) and not stat.S_ISDIR(metadata.st_mode):
            raise LammpsNativeResourceAuthorityError(
                "resource authority package contains a special file"
            )
    return "".join(
        f"{_stable_file_sha256(root / name, name)}  {name}\n"
        for name in names
    ).encode("ascii")


def _rank_nodes(index: dict[str, object]) -> dict[str, dict[str, object]]:
    nodes = index.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise LammpsNativeResourceAuthorityError("rank node set is invalid")
    result = {
        str(item.get("node_name")): item
        for item in nodes
        if isinstance(item, dict) and isinstance(item.get("node_name"), str)
    }
    if len(result) != len(nodes):
        raise LammpsNativeResourceAuthorityError("rank node set is invalid")
    return result


def _derive(
    canonicalization: Path,
    rank_process_binding: Path,
    *,
    observation_spool: _AuthorityObservationSpool | None = None,
    operation_root: Path | None = None,
    _context: NativeStepDerivationContext | None = None,
) -> tuple[dict[str, object], tuple[AuthorityObservation, ...] | None]:
    try:
        if _context is None:
            canonical = verify_lammps_native_stream_canonicalization(canonicalization)
            ranks = verify_lammps_native_rank_process_binding(rank_process_binding)
        else:
            _context.require_paths(canonicalization, rank_process_binding)
            canonical, ranks = _context.canonical, _context.ranks
    except (
        LammpsNativeStreamCanonicalizationError,
        LammpsNativeRankProcessBindingError,
    ) as exc:
        raise LammpsNativeResourceAuthorityError("upstream replay failed") from exc
    if (
        canonical.get("status") != "native-streams-canonicalized-binding-pending"
        or ranks.get("status")
        != "native-rank-processes-bound-applicability-pending"
        or any(
            canonical.get(field) != ranks.get(field)
            for field in (
                "run_id",
                "job_id",
                "step_number",
                "node_count",
                "rank_count",
            )
            if field in canonical and field in ranks
        )
    ):
        raise LammpsNativeResourceAuthorityError("upstream identities disagree")
    run_id = str(canonical["run_id"])
    task_id = TASK_ID if _context is None else _context.task_id
    rank_nodes = _rank_nodes(ranks)
    canonical_channels = canonical.get("channels")
    canonical_nodes = {
        str(item.get("node_name"))
        for item in canonical_channels
        if isinstance(item, dict) and isinstance(item.get("node_name"), str)
    } if isinstance(canonical_channels, list) else set()
    if (
        canonical_nodes != set(rank_nodes)
        or canonical.get("task_identity_count") != ranks.get("rank_count")
    ):
        raise LammpsNativeResourceAuthorityError("upstream topology disagrees")
    observations: list[AuthorityObservation] = []
    filesystem_count = 0
    network_count = 0
    rank_count = 0
    unresolved = 0
    operation_streams: list[dict[str, object]] = []

    def retain_operations(
        *,
        channel: str,
        node_name: str,
        local_task_id: int | None,
        relative_path: str,
        payload: bytes,
        count: int,
    ) -> None:
        if operation_root is not None:
            _write(operation_root / relative_path, payload)
        operation_streams.append(
            {
                "channel": channel,
                "node_name": node_name,
                "local_task_id": local_task_id,
                "path": relative_path,
                "sha256": _sha(payload),
                "operation_count": count,
            }
        )

    def retain(projected: tuple[AuthorityObservation, ...]) -> None:
        nonlocal unresolved
        unresolved += sum(
            item.task_id is None
            or item.initiator_canonical_identity is None
            or item.resource_canonical_identity is None
            for item in projected
        )
        if observation_spool is None:
            observations.extend(projected)
        else:
            observation_spool.add(projected)

    for node_name in sorted(rank_nodes):
        node = rank_nodes[node_name]
        process_payload = _read(
            canonicalization
            / "nodes"
            / node_name
            / "process-lifecycle"
            / "process.jsonl",
            "canonical process stream",
        )
        projection_payload = _read(
            rank_process_binding
            / "nodes"
            / node_name
            / "task-process-projection.json",
            "task process projection",
        )
        try:
            process_records = decode_process_sensor_stream(process_payload)
            projection = decode_pilot_task_process_projection(projection_payload)
        except (TypeError, ValueError) as exc:
            raise LammpsNativeResourceAuthorityError(
                "process authority source is invalid"
            ) from exc
        task_vertices = tuple(
            sorted(item.task_vertex_id for item in projection.task_vertices)
        )
        if projection.run_id != run_id or not task_vertices:
            raise LammpsNativeResourceAuthorityError(
                "process authority source disagrees"
            )
        filesystem_payload = _read(
            canonicalization / "nodes" / node_name / "filesystem" / "filesystem.jsonl",
            "canonical filesystem stream",
        )
        try:
            filesystem_operations = normalize_filesystem_open_operations(
                run_id=run_id,
                artifact_id=f"{node_name}/filesystem.jsonl",
                records=decode_filesystem_sensor_stream(filesystem_payload),
            )
            filesystem_bindings = bind_filesystem_operations_to_processes(
                operations=filesystem_operations,
                process_projection=projection,
                process_records=process_records,
                source_operation_stream_sha256=_sha_chunks(
                    encode_filesystem_operation_record(item)
                    for item in filesystem_operations
                ),
                source_process_projection_sha256=_sha(projection_payload),
                source_process_stream_sha256=_sha(process_payload),
            )
            projected = project_filesystem_authority_observations_for_task_vertices(
                operations=filesystem_operations,
                bindings=filesystem_bindings,
                contract_task_id=task_id,
                task_vertex_ids=task_vertices,
            )
            filesystem_operation_payload = b"".join(
                encode_filesystem_operation_record(item)
                for item in filesystem_operations
            )
        except (TypeError, ValueError) as exc:
            raise LammpsNativeResourceAuthorityError(
                "filesystem authority derivation failed"
            ) from exc
        retain(projected)
        retain_operations(
            channel="filesystem",
            node_name=node_name,
            local_task_id=None,
            relative_path=f"nodes/{node_name}/filesystem.jsonl",
            payload=filesystem_operation_payload,
            count=len(filesystem_operations),
        )
        filesystem_count += len(projected)
        del filesystem_payload, filesystem_operations, filesystem_bindings, projected
        rank_bindings = node.get("rank_bindings")
        if not isinstance(rank_bindings, list) or not rank_bindings:
            raise LammpsNativeResourceAuthorityError("rank coverage is invalid")
        local_ids = sorted(
            int(item["local_task_id"])
            for item in rank_bindings
            if isinstance(item, dict)
            and isinstance(item.get("local_task_id"), int)
            and not isinstance(item.get("local_task_id"), bool)
        )
        if len(local_ids) != len(rank_bindings) or local_ids != list(
            range(len(local_ids))
        ):
            raise LammpsNativeResourceAuthorityError("rank coverage is invalid")
        rank_count += len(local_ids)
        for local_task_id in local_ids:
            network_payload = _read(
                canonicalization
                / "nodes"
                / node_name
                / "network-service"
                / f"rank-{local_task_id}"
                / "network.jsonl",
                "canonical network stream",
            )
            try:
                network_operations = normalize_network_operations(
                    run_id=run_id,
                    artifact_id=(
                        f"{node_name}/rank-{local_task_id}/network.jsonl"
                    ),
                    records=decode_network_sensor_stream(network_payload),
                )
                network_bindings = bind_network_operations_to_processes(
                    operations=network_operations,
                    process_projection=projection,
                    process_records=process_records,
                    source_operation_stream_sha256=_sha_chunks(
                        encode_network_operation_record(item)
                        for item in network_operations
                    ),
                    source_process_projection_sha256=_sha(projection_payload),
                    source_process_stream_sha256=_sha(process_payload),
                )
                projected = project_network_authority_observations_for_task_vertices(
                    operations=network_operations,
                    bindings=network_bindings,
                    contract_task_id=task_id,
                    task_vertex_ids=task_vertices,
                )
                network_operation_payload = b"".join(
                    encode_network_operation_record(item)
                    for item in network_operations
                )
            except (TypeError, ValueError) as exc:
                raise LammpsNativeResourceAuthorityError(
                    "network authority derivation failed"
                ) from exc
            retain(projected)
            retain_operations(
                channel="network",
                node_name=node_name,
                local_task_id=local_task_id,
                relative_path=(
                    f"nodes/{node_name}/network/rank-{local_task_id}.jsonl"
                ),
                payload=network_operation_payload,
                count=len(network_operations),
            )
            network_count += len(projected)
            del network_payload, network_operations, network_bindings, projected
        del process_payload, projection_payload, process_records, projection
    canonical_observations: tuple[AuthorityObservation, ...] | None
    if observation_spool is None:
        try:
            canonical_observations = decode_authority_observations(
                encode_authority_observations(tuple(observations))
            )
        except (TypeError, ValueError) as exc:
            raise LammpsNativeResourceAuthorityError(
                "resource observations are duplicated or invalid"
            ) from exc
        observation_count = len(canonical_observations)
    else:
        canonical_observations = None
        observation_count = observation_spool.count
    summary: dict[str, object] = {
        "schema_version": SCHEMA if _context is None else "ambit.native-step-resource-observations/v0.1",
        "status": STATUS,
        "run_id": run_id,
        "job_id": canonical["job_id"],
        "step_number": canonical["step_number"],
        "node_count": len(rank_nodes),
        "rank_count": rank_count,
        "filesystem_operation_count": filesystem_count,
        "network_operation_count": network_count,
        "observation_count": observation_count,
        "unresolved_observation_count": unresolved,
        "normalized_operation_stream_count": len(operation_streams),
        "authority_coverage": AUTHORITY_COVERAGE,
        "verification": "pass",
    }
    if operation_root is not None:
        _write(
            operation_root / "index.json",
            _canonical(
                {
                    "schema_version": (
                        "ambit.normalized-resource-operation-set/v0.1"
                    ),
                    "run_id": run_id,
                    "task_id": task_id,
                    "streams": operation_streams,
                }
            ),
        )
        _write(operation_root / "SHA256SUMS", _manifest(operation_root))
    return summary, canonical_observations


def create_lammps_native_resource_authority(
    *,
    canonicalization: Path,
    rank_process_binding: Path,
    destination: Path,
    canonicalization_manifest_sha256: str,
    rank_process_binding_manifest_sha256: str,
    runtime_zipapp_sha256: str,
) -> dict[str, object]:
    """Replay sources and atomically publish native resource observations."""

    for value in (
        canonicalization_manifest_sha256,
        rank_process_binding_manifest_sha256,
        runtime_zipapp_sha256,
    ):
        if not isinstance(value, str) or _SHA.fullmatch(value) is None:
            raise LammpsNativeResourceAuthorityError("source digest is invalid")
    if (
        not canonicalization.is_absolute()
        or not rank_process_binding.is_absolute()
        or not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
    ):
        raise LammpsNativeResourceAuthorityError("destination is invalid")
    actual_canonical = _sha(
        _read(canonicalization / "SHA256SUMS", "canonicalization manifest")
    )
    actual_ranks = _sha(
        _read(rank_process_binding / "SHA256SUMS", "rank binding manifest")
    )
    if (
        actual_canonical != canonicalization_manifest_sha256
        or actual_ranks != rank_process_binding_manifest_sha256
    ):
        raise LammpsNativeResourceAuthorityError("source selector disagrees")
    binding = {
        "schema_version": "ambit.lammps-native-resource-authority-source-binding/v0.2",
        "canonicalization": str(canonicalization),
        "canonicalization_manifest_sha256": actual_canonical,
        "rank_process_binding": str(rank_process_binding),
        "rank_process_binding_manifest_sha256": actual_ranks,
        "runtime_zipapp_sha256": runtime_zipapp_sha256,
    }
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise LammpsNativeResourceAuthorityError("partial destination exists")
    spool: _AuthorityObservationSpool | None = None
    try:
        partial.mkdir(mode=0o700)
        spool_path = partial / ".authority-observations.sqlite3"
        spool = _AuthorityObservationSpool(spool_path)
        summary, observations = _derive(
            canonicalization,
            rank_process_binding,
            observation_spool=spool,
            operation_root=partial / "normalized-operations",
        )
        if observations is not None:
            raise LammpsNativeResourceAuthorityError("spooled derivation disagrees")
        _write(partial / "source-binding.json", _canonical(binding))
        _write(partial / "qualification.json", _canonical(summary))
        spool.write(partial / "authority-observations.jsonl")
        spool.close()
        spool = None
        spool_path.unlink()
        _write(partial / "SHA256SUMS", _manifest(partial))
        partial.rename(destination)
    except BaseException:
        if spool is not None:
            spool.close()
        if partial.exists() and not partial.is_symlink():
            shutil.rmtree(partial)
        raise
    return summary


def verify_lammps_native_resource_authority(directory: Path) -> dict[str, object]:
    """Independently replay one native resource-authority package."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise LammpsNativeResourceAuthorityError("package root is invalid")
    if {item.name for item in root.iterdir()} != _FILES:
        raise LammpsNativeResourceAuthorityError("package file set is invalid")
    if _read(root / "SHA256SUMS", "SHA256SUMS") != _manifest(root):
        raise LammpsNativeResourceAuthorityError("package manifest disagrees")
    try:
        binding = json.loads(_read(root / "source-binding.json", "source binding"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsNativeResourceAuthorityError("source binding is invalid") from exc
    if (
        not isinstance(binding, dict)
        or _canonical(binding) != _read(root / "source-binding.json", "source binding")
        or binding.get("schema_version")
        != "ambit.lammps-native-resource-authority-source-binding/v0.2"
        or _SHA.fullmatch(str(binding.get("runtime_zipapp_sha256", ""))) is None
    ):
        raise LammpsNativeResourceAuthorityError("source binding is invalid")
    canonicalization = Path(str(binding.get("canonicalization", "")))
    rank_binding = Path(str(binding.get("rank_process_binding", "")))
    if (
        not canonicalization.is_absolute()
        or not rank_binding.is_absolute()
        or _SHA.fullmatch(
            str(binding.get("canonicalization_manifest_sha256", ""))
        )
        is None
        or _SHA.fullmatch(
            str(binding.get("rank_process_binding_manifest_sha256", ""))
        )
        is None
    ):
        raise LammpsNativeResourceAuthorityError("source binding is invalid")
    if (
        _sha(_read(canonicalization / "SHA256SUMS", "canonicalization manifest"))
        != binding.get("canonicalization_manifest_sha256")
        or _sha(_read(rank_binding / "SHA256SUMS", "rank binding manifest"))
        != binding.get("rank_process_binding_manifest_sha256")
    ):
        raise LammpsNativeResourceAuthorityError("source manifest changed")
    with tempfile.TemporaryDirectory(
        prefix=f".{root.name}.verify-", dir=root.parent
    ) as temporary:
        spool = _AuthorityObservationSpool(Path(temporary) / "observations.sqlite3")
        try:
            summary, observations = _derive(
                canonicalization,
                rank_binding,
                observation_spool=spool,
                operation_root=Path(temporary) / "normalized-operations",
            )
            if (
                observations is not None
                or _read(root / "qualification.json", "qualification")
                != _canonical(summary)
                or not spool.matches(root / "authority-observations.jsonl")
                or _manifest(Path(temporary) / "normalized-operations")
                != _manifest(root / "normalized-operations")
            ):
                raise LammpsNativeResourceAuthorityError("package replay disagrees")
        finally:
            spool.close()
    return summary

