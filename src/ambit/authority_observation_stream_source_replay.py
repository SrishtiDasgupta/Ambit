"""Workload-neutral bridge from upstream semantic replay to stream federation.

Adapters are supplied by trusted application code, never imported from input
documents. An adapter must replay its whole upstream package and return its run
and observation count. The bridge independently binds its manifest and stream.
"""

from __future__ import annotations

import re
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from .authority_observation_stream_federation import (
    AuthorityStreamFederationError,
    AuthorityStreamSource,
    _lines,
    federate_authority_streams,
    verify_authority_stream_federation,
)


class AuthoritySourceReplayError(ValueError):
    """Raised when upstream packages cannot authorize a federated stream."""


@dataclass(frozen=True)
class AuthoritySourceRequest:
    label: str
    adapter_id: str
    directory: Path
    manifest_sha256: str


@dataclass(frozen=True)
class ReplayedAuthorityStream:
    run_id: str
    observation_count: int


AuthoritySourceAdapter = Callable[[Path], ReplayedAuthorityStream]


def _manifest(request: AuthoritySourceRequest) -> bytes:
    if (not request.directory.is_absolute() or request.directory.is_symlink()
            or not request.directory.is_dir()):
        raise AuthoritySourceReplayError("upstream directory is unsafe")
    chunks: list[bytes] = []
    size = 0
    try:
        for line in _lines(request.directory / "SHA256SUMS", request.manifest_sha256):
            size += len(line)
            if size > 4 * 1024 * 1024:
                raise AuthoritySourceReplayError("upstream manifest is oversized")
            chunks.append(line)
    except (OSError, ValueError) as exc:
        raise AuthoritySourceReplayError("upstream manifest is invalid") from exc
    return b"".join(chunks)


def _replay_sources(
    requests: tuple[AuthoritySourceRequest, ...],
    adapters: Mapping[str, AuthoritySourceAdapter], run_id: str,
    max_workers: int,
) -> tuple[tuple[AuthorityStreamSource, ...], list[dict[str, object]]]:
    if (isinstance(max_workers, bool) or not isinstance(max_workers, int)
            or not 1 <= max_workers <= 64):
        raise AuthoritySourceReplayError("replay worker limit must be an integer from 1 to 64")
    if (not isinstance(requests, tuple) or not requests
            or any(not isinstance(item, AuthoritySourceRequest) for item in requests)):
        raise AuthoritySourceReplayError("upstream requests are invalid")
    labels = [item.label for item in requests]
    if any(not isinstance(label, str) or re.fullmatch(r"[a-z][a-z0-9_-]*", label) is None
           for label in labels) or len(set(labels)) != len(labels):
        raise AuthoritySourceReplayError("upstream labels must be unique tokens")
    ordered = sorted(requests, key=lambda item: item.label)
    for request in ordered:
        if request.adapter_id not in adapters:
            raise AuthoritySourceReplayError("upstream adapter is not registered")
        # Reject bad selectors before starting any expensive source replay.
        _manifest(request)
    if max_workers == 1:
        results = [_replay_one(request, adapters[request.adapter_id], run_id)
                   for request in ordered]
    else:
        # Spawned workers provide CPU parallelism without sharing module globals,
        # SQLite connections, or an inherited verification cache. Adapters must
        # be importable top-level callables (or picklable callable objects).
        with ProcessPoolExecutor(
            max_workers=min(max_workers, len(ordered)),
            mp_context=multiprocessing.get_context("spawn"),
        ) as executor:
            futures = [executor.submit(_replay_one, request, adapters[request.adapter_id], run_id)
                       for request in ordered]
            try:
                results = [future.result() for future in futures]
            except Exception as exc:
                for future in futures:
                    future.cancel()
                raise AuthoritySourceReplayError("parallel upstream replay failed") from exc
    return tuple(item[0] for item in results), [item[1] for item in results]


def _replay_one(
    request: AuthoritySourceRequest, adapter: AuthoritySourceAdapter, run_id: str,
) -> tuple[AuthorityStreamSource, dict[str, object]]:
    before = _manifest(request)
    try:
        replay = adapter(request.directory)
    except (OSError, ValueError, TypeError) as exc:
        raise AuthoritySourceReplayError("upstream semantic replay failed") from exc
    if (not isinstance(replay, ReplayedAuthorityStream) or replay.run_id != run_id
            or isinstance(replay.observation_count, bool)
            or not isinstance(replay.observation_count, int)
            or replay.observation_count < 0):
        raise AuthoritySourceReplayError("upstream replay identity or count disagrees")
    if _manifest(request) != before:
        raise AuthoritySourceReplayError("upstream manifest changed during replay")
    matches = [line[:64].decode("ascii") for line in before.splitlines()
               if re.fullmatch(rb"[0-9a-f]{64}  authority-observations\.jsonl", line)]
    if len(matches) != 1:
        raise AuthoritySourceReplayError("manifest must bind exactly one authority stream")
    stream = AuthorityStreamSource(
        request.label, request.directory / "authority-observations.jsonl",
        matches[0], replay.observation_count,
    )
    return stream, {
        "label": request.label, "adapter_id": request.adapter_id,
        "directory": str(request.directory), "manifest_sha256": request.manifest_sha256,
        "observations_sha256": matches[0], "observation_count": replay.observation_count,
    }


def federate_replayed_authority_sources(
    *, requests: tuple[AuthoritySourceRequest, ...],
    adapters: Mapping[str, AuthoritySourceAdapter], run_id: str, output: Path,
    max_workers: int = 1,
) -> dict[str, object]:
    """Replay every upstream source before merging; preserve uncertainty."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    streams, receipts = _replay_sources(requests, adapters, run_id, max_workers)
    try:
        report = federate_authority_streams(sources=streams, run_id=run_id, output=output)
    except AuthorityStreamFederationError as exc:
        raise AuthoritySourceReplayError("federated upstream stream disagrees") from exc
    return {**report, "upstream_sources": receipts}


def verify_replayed_authority_sources(
    *, requests: tuple[AuthoritySourceRequest, ...],
    adapters: Mapping[str, AuthoritySourceAdapter], run_id: str,
    output: Path, output_sha256: str,
    max_workers: int = 1,
) -> dict[str, object]:
    """Repeat upstream semantic replay and reconstruct the exact merged output."""
    streams, receipts = _replay_sources(requests, adapters, run_id, max_workers)
    try:
        report = verify_authority_stream_federation(
            sources=streams, run_id=run_id, output=output, output_sha256=output_sha256,
        )
    except AuthorityStreamFederationError as exc:
        raise AuthoritySourceReplayError("federated upstream stream disagrees") from exc
    return {**report, "upstream_sources": receipts}
