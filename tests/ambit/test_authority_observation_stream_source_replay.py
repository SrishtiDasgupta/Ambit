from __future__ import annotations

import hashlib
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
