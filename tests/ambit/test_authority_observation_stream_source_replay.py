from __future__ import annotations

import hashlib
import os
import time
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.authority_observation_stream_source_replay import (
    AuthoritySourceReplayError,
    AuthoritySourceRequest,
    ReplayedAuthorityStream,
    federate_replayed_authority_sources,
    verify_replayed_authority_sources,
)
from tests.ambit.test_authority_observation_stream_federation import observation, source


def request(root: Path, label: str) -> AuthoritySourceRequest:
    directory = root / label
    directory.mkdir()
    stream = source(directory, "authority-observations.jsonl", observation(1 if label == "a" else 2))
    payload = f"{stream.sha256}  authority-observations.jsonl\n".encode()
    (directory / "SHA256SUMS").write_bytes(payload)
    return AuthoritySourceRequest(label, "test-adapter", directory,
                                  hashlib.sha256(payload).hexdigest())


def test_replays_sources_before_merging_and_repeats_on_verification(tmp_path: Path) -> None:
    requests = (request(tmp_path, "a"), request(tmp_path, "b"))
    calls = []
    def replay(directory: Path) -> ReplayedAuthorityStream:
        calls.append(directory.name)
        return ReplayedAuthorityStream("run:qualification", 1)
    output = tmp_path / "federated.jsonl"
    result = federate_replayed_authority_sources(
        requests=requests, adapters={"test-adapter": replay},
        run_id="run:qualification", output=output,
    )
    assert calls == ["a", "b"]
    replayed = verify_replayed_authority_sources(
        requests=requests, adapters={"test-adapter": replay},
        run_id="run:qualification", output=output,
        output_sha256=result["output_sha256"],
    )
    assert calls == ["a", "b", "a", "b"]
    assert replayed == result
    assert result["upstream_sources"][0]["manifest_sha256"] == requests[0].manifest_sha256


@pytest.mark.parametrize("failure", ["adapter", "manifest", "run", "count", "replay"])
def test_upstream_failure_does_not_publish(tmp_path: Path, failure: str) -> None:
    value = request(tmp_path, "a")
    if failure == "manifest":
        value = replace(value, manifest_sha256="0" * 64)
    def replay(directory: Path) -> ReplayedAuthorityStream:
        if failure == "replay":
            raise ValueError("upstream semantic disagreement")
        return ReplayedAuthorityStream("run:other" if failure == "run" else "run:qualification",
                                       2 if failure == "count" else 1)
    with pytest.raises(AuthoritySourceReplayError):
        federate_replayed_authority_sources(
            requests=(value,), adapters={} if failure == "adapter" else {"test-adapter": replay},
            run_id="run:qualification", output=tmp_path / "output",
        )
    assert not (tmp_path / "output").exists()


def test_manifest_change_during_upstream_replay_fails_closed(tmp_path: Path) -> None:
    value = request(tmp_path, "a")
    def replay(directory: Path) -> ReplayedAuthorityStream:
        (directory / "SHA256SUMS").write_bytes(b"substituted\n")
        return ReplayedAuthorityStream("run:qualification", 1)
    with pytest.raises(AuthoritySourceReplayError, match="manifest"):
        federate_replayed_authority_sources(
            requests=(value,), adapters={"test-adapter": replay},
            run_id="run:qualification", output=tmp_path / "output",
        )


def _parallel_replay(directory: Path) -> ReplayedAuthorityStream:
    # Separate worker processes rendezvous outside the immutable fixture sources.
    status = directory.parent / "status"
    (status / directory.name).write_text(str(os.getpid()))
    deadline = time.monotonic() + 15
    while not all((status / name).exists() for name in ("a", "b")):
        if time.monotonic() >= deadline:
            raise ValueError("source workers did not overlap")
        time.sleep(0.01)
    return ReplayedAuthorityStream("run:qualification", 1)


def _simple_replay(directory: Path) -> ReplayedAuthorityStream:
    return ReplayedAuthorityStream("run:qualification", 1)


def test_bounded_process_workers_overlap_and_preserve_serial_result(tmp_path: Path) -> None:
    requests = (request(tmp_path, "b"), request(tmp_path, "a"))
    (tmp_path / "status").mkdir()
    output = tmp_path / "parallel.jsonl"
    parallel = federate_replayed_authority_sources(
        requests=requests, adapters={"test-adapter": _parallel_replay},
        run_id="run:qualification", output=output, max_workers=2,
    )
    pids = {int((tmp_path / "status" / name).read_text()) for name in ("a", "b")}
    assert len(pids) == 2 and os.getpid() not in pids
    serial = federate_replayed_authority_sources(
        requests=requests, adapters={"test-adapter": _simple_replay},
        run_id="run:qualification", output=tmp_path / "serial.jsonl", max_workers=1,
    )
    assert parallel == serial
    assert output.read_bytes() == (tmp_path / "serial.jsonl").read_bytes()
    assert verify_replayed_authority_sources(
        requests=requests, adapters={"test-adapter": _simple_replay},
        run_id="run:qualification", output=output,
        output_sha256=parallel["output_sha256"], max_workers=2,
    ) == parallel


@pytest.mark.parametrize("workers", [0, -1, True, 1.5, 65])
def test_invalid_parallelism_fails_before_replaying(tmp_path: Path, workers: object) -> None:
    value = request(tmp_path, "a")
    with pytest.raises(AuthoritySourceReplayError, match="worker"):
        federate_replayed_authority_sources(
            requests=(value,), adapters={"test-adapter": _simple_replay},
            run_id="run:qualification", output=tmp_path / "out", max_workers=workers,
        )
    assert not (tmp_path / "out").exists()


def _rejecting_replay(directory: Path) -> ReplayedAuthorityStream:
    if directory.name == "a":
        raise ValueError("deliberate upstream failure")
    return ReplayedAuthorityStream("run:qualification", 1)


def test_parallel_source_failure_cannot_publish_partial_success(tmp_path: Path) -> None:
    requests = (request(tmp_path, "a"), request(tmp_path, "b"))
    with pytest.raises(AuthoritySourceReplayError, match="parallel upstream"):
        federate_replayed_authority_sources(
            requests=requests, adapters={"test-adapter": _rejecting_replay},
            run_id="run:qualification", output=tmp_path / "out", max_workers=2,
        )
    assert not (tmp_path / "out").exists()
