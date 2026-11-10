"""Bounded-memory federation of digest-bound canonical authority streams.

This is a stream integrity primitive. Callers must independently replay upstream
packages before admission; a merge cannot prove attribution or reachability.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from .storage.json_task_authority import decode_authority_observations


class AuthorityStreamFederationError(ValueError):
    """Raised when source streams cannot be federated exactly."""


@dataclass(frozen=True)
class AuthorityStreamSource:
    label: str
    path: Path
    sha256: str
    observation_count: int | None = None


def _identity(value: os.stat_result) -> tuple[int, ...]:
    return (value.st_dev, value.st_ino, value.st_size, value.st_mode,
            value.st_mtime_ns, value.st_ctime_ns)


def _lines(path: Path, digest: str) -> Iterator[bytes]:
    """Verify canonical-line-sized reads and stable descriptor identity."""
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise AuthorityStreamFederationError("source digest is invalid")
    if not path.is_absolute():
        raise AuthorityStreamFederationError("source path must be absolute")
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise AuthorityStreamFederationError("source is unavailable or unsafe") from exc
    hasher = hashlib.sha256()
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_mode & stat.S_IWOTH:
            raise AuthorityStreamFederationError("source is unavailable or unsafe")
        while line := stream.readline(1024 * 1024 + 1):
            if len(line) > 1024 * 1024 or not line.endswith(b"\n"):
                raise AuthorityStreamFederationError("source line is oversized or incomplete")
            hasher.update(line)
            yield line
        after = os.fstat(stream.fileno())
        if _identity(before) != _identity(after) or hasher.hexdigest() != digest:
            raise AuthorityStreamFederationError("source changed or digest disagrees")


def _merge(
    sources: tuple[AuthorityStreamSource, ...], run_id: str, output: Path,
    scratch: Path,
) -> dict[str, object]:
    if not isinstance(run_id, str) or not run_id.strip() or run_id != run_id.strip():
        raise AuthorityStreamFederationError("run identity is invalid")
    if not sources or any(not isinstance(source, AuthorityStreamSource) for source in sources):
        raise AuthorityStreamFederationError("sources are invalid")
    labels = [source.label for source in sources]
    if any(not isinstance(label, str) or re.fullmatch(r"[a-z][a-z0-9_-]*", label) is None
           for label in labels) or len(set(labels)) != len(labels):
        raise AuthorityStreamFederationError("source labels must be unique tokens")
    connection = sqlite3.connect(scratch / "observations.sqlite")
    os.chmod(scratch / "observations.sqlite", 0o600)
    counts: list[dict[str, object]] = []
    unresolved_task_count = unresolved_identity_count = 0
    try:
        connection.execute("PRAGMA cache_size=-8192")
        connection.execute("PRAGMA temp_store=FILE")
        # Disposable scratch is reconstructed on every invocation; durable output
        # is separately fsynced before publication.
        connection.execute("PRAGMA journal_mode=OFF")
        connection.execute("PRAGMA synchronous=OFF")
        connection.execute(
            "CREATE TABLE observations (record_id TEXT PRIMARY KEY, "
            "source_id TEXT NOT NULL UNIQUE, payload BLOB NOT NULL)"
        )
        for source in sorted(sources, key=lambda item: item.label):
            if source.observation_count is not None and (
                isinstance(source.observation_count, bool)
                or not isinstance(source.observation_count, int)
                or source.observation_count < 0
            ):
                raise AuthorityStreamFederationError("source observation count is invalid")
            previous = ""
            count = 0
            for line in _lines(source.path, source.sha256):
                try:
                    decoded = decode_authority_observations(line)
                except (TypeError, ValueError) as exc:
                    raise AuthorityStreamFederationError("source observation is invalid") from exc
                if len(decoded) != 1:
                    raise AuthorityStreamFederationError("source line must contain one observation")
                item = decoded[0]
                if item.run_id != run_id:
                    raise AuthorityStreamFederationError("source run identity disagrees")
                if item.record_id <= previous:
                    raise AuthorityStreamFederationError("source observation order is invalid")
                previous = item.record_id
                try:
                    connection.execute("INSERT INTO observations VALUES (?, ?, ?)",
                                       (item.record_id, item.source_operation_record_id, line))
                except sqlite3.IntegrityError as exc:
                    raise AuthorityStreamFederationError("duplicate record or source operation") from exc
                count += 1
                unresolved_task_count += item.task_id is None
                unresolved_identity_count += (
                    item.initiator_canonical_identity is None
                    or item.resource_canonical_identity is None
                )
            if source.observation_count is not None and count != source.observation_count:
                raise AuthorityStreamFederationError("source observation count disagrees")
            counts.append({"label": source.label, "sha256": source.sha256,
                           "observation_count": count})
        connection.commit()
        digest = hashlib.sha256()
        with output.open("xb") as stream:
            for (payload,) in connection.execute("SELECT payload FROM observations ORDER BY record_id"):
                stream.write(payload)
                digest.update(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(output, 0o400)
        return {
            "run_id": run_id,
            "sources": counts,
            "observation_count": sum(int(entry["observation_count"]) for entry in counts),
            "unresolved_task_count": unresolved_task_count,
            "unresolved_identity_count": unresolved_identity_count,
            "output_sha256": digest.hexdigest(),
            "coverage": "stream-integrity-only",
        }
    finally:
        connection.close()


def federate_authority_streams(
    *, sources: tuple[AuthorityStreamSource, ...], run_id: str, output: Path,
) -> dict[str, object]:
    """Merge into a fresh output, preserving records and all uncertainty exactly.

    Disk scratch follows the host's temporary-directory policy. Publication uses
    a same-filesystem hard link to refuse concurrent replacement atomically.
    """
    if not output.is_absolute() or not output.parent.is_dir():
        raise AuthorityStreamFederationError("output requires an absolute existing parent")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(prefix="ambit-federation-") as scratch:
        with tempfile.TemporaryDirectory(prefix=".ambit-federation-", dir=output.parent) as stage:
            staged = Path(stage) / "authority-observations.jsonl"
            result = _merge(sources, run_id, staged, Path(scratch))
            os.link(staged, output)
            return result


def verify_authority_stream_federation(
    *, sources: tuple[AuthorityStreamSource, ...], run_id: str,
    output: Path, output_sha256: str,
) -> dict[str, object]:
    """Independently reconstruct the merge; a resealed substitute still fails."""
    # Exhaust the stable-read verifier; never load the full output into memory.
    for _ in _lines(output, output_sha256):
        pass
    with tempfile.TemporaryDirectory(prefix="ambit-federation-replay-") as scratch:
        root = Path(scratch)
        result = _merge(sources, run_id, root / "replayed.jsonl", root)
    if result["output_sha256"] != output_sha256:
        raise AuthorityStreamFederationError("replayed federation output disagrees")
    return result
