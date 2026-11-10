from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.authority_observation_stream_federation import (
    AuthorityStreamFederationError,
    AuthorityStreamSource,
    federate_authority_streams,
    verify_authority_stream_federation,
)
from src.ambit.schemas.task_authority import AuthorityObservation
from src.ambit.storage.json_task_authority import encode_authority_observations


def observation(ordinal: int) -> AuthorityObservation:
    return AuthorityObservation(
        record_id=f"record-sha256:{ordinal:064x}",
        source_operation_record_id=f"record-sha256:{ordinal + 100:064x}",
        run_id="run:qualification", task_id="task:rank-0",
        source_host="node-a", clock_domain_id="boot:a",
        observed_monotonic_time_ns=ordinal, operation="process.execute",
        resource_type="executable", initiator_canonical_identity=None,
        resource_canonical_identity=None, attributes=(), attempted=True,
        succeeded=True,
    )


def source(root: Path, name: str, *values: AuthorityObservation) -> AuthorityStreamSource:
    path = root / name
    payload = encode_authority_observations(tuple(values))
    path.write_bytes(payload)
    return AuthorityStreamSource(name, path, hashlib.sha256(payload).hexdigest())


def test_merges_canonically_and_replays_without_inventing_identity(tmp_path: Path) -> None:
    a = observation(1)
    b = replace(observation(2), task_id=None, source_host="login",
                clock_domain_id="boot:login", succeeded=None)
    c = replace(observation(3), source_host="node-b", clock_domain_id="boot:b")
    sources = (source(tmp_path, "execution", c, a), source(tmp_path, "resources", b))
    output = tmp_path / "merged.jsonl"
    result = federate_authority_streams(sources=sources, run_id=a.run_id, output=output)
    assert output.read_bytes() == encode_authority_observations((a, b, c))
    assert result["observation_count"] == 3
    assert result["unresolved_task_count"] == 1
    assert result["unresolved_identity_count"] == 3
    assert result["coverage"] == "stream-integrity-only"
    assert verify_authority_stream_federation(
        sources=sources, run_id=a.run_id, output=output,
        output_sha256=result["output_sha256"],
    ) == result


@pytest.mark.parametrize("conflict", ["record", "operation", "run"])
def test_rejects_cross_source_conflicts_without_publishing(tmp_path: Path, conflict: str) -> None:
    a, b = observation(1), observation(2)
    if conflict == "record":
        b = replace(b, record_id=a.record_id)
    elif conflict == "operation":
        b = replace(b, source_operation_record_id=a.source_operation_record_id)
    else:
        b = replace(b, run_id="run:another")
    sources = (source(tmp_path, "a", a), source(tmp_path, "b", b))
    output = tmp_path / "merged.jsonl"
    with pytest.raises(AuthorityStreamFederationError):
        federate_authority_streams(sources=sources, run_id=a.run_id, output=output)
    assert not output.exists()


def test_rejects_source_tampering_and_noncanonical_stream_order(tmp_path: Path) -> None:
    a = source(tmp_path, "a", observation(1), observation(2))
    b = source(tmp_path, "b", observation(3))
    a.path.write_bytes(b"".join(reversed(a.path.read_bytes().splitlines(keepends=True))))
    a = replace(a, sha256=hashlib.sha256(a.path.read_bytes()).hexdigest())
    with pytest.raises(AuthorityStreamFederationError, match="order"):
        federate_authority_streams(sources=(a, b), run_id="run:qualification",
                                  output=tmp_path / "merged.jsonl")
    b.path.write_bytes(b"changed\n")
    with pytest.raises(AuthorityStreamFederationError):
        federate_authority_streams(sources=(b,), run_id="run:qualification",
                                  output=tmp_path / "merged.jsonl")


def test_replay_rejects_resealed_output_substitution(tmp_path: Path) -> None:
    sources = (source(tmp_path, "a", observation(1)),)
    output = tmp_path / "merged.jsonl"
    federate_authority_streams(sources=sources, run_id="run:qualification", output=output)
    output.chmod(0o600)
    output.write_bytes(encode_authority_observations((observation(2),)))
    with pytest.raises(AuthorityStreamFederationError, match="disagrees"):
        verify_authority_stream_federation(
            sources=sources, run_id="run:qualification", output=output,
            output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        )


def test_refuses_symlinks_duplicate_source_labels_and_existing_output(tmp_path: Path) -> None:
    a = source(tmp_path, "a", observation(1))
    alias = tmp_path / "alias"
    alias.symlink_to(a.path)
    with pytest.raises(AuthorityStreamFederationError):
        federate_authority_streams(sources=(replace(a, path=alias),),
                                  run_id="run:qualification", output=tmp_path / "out")
    with pytest.raises(AuthorityStreamFederationError):
        federate_authority_streams(sources=(a, a), run_id="run:qualification",
                                  output=tmp_path / "out")
    output = tmp_path / "out"
    output.write_bytes(b"owned by user")
    with pytest.raises(FileExistsError):
        federate_authority_streams(sources=(a,), run_id="run:qualification", output=output)
    assert output.read_bytes() == b"owned by user"


def test_replay_rejects_changed_source_with_original_pin(tmp_path: Path) -> None:
    a = source(tmp_path, "a", observation(1))
    output = tmp_path / "out"
    result = federate_authority_streams(sources=(a,), run_id="run:qualification", output=output)
    a.path.write_bytes(encode_authority_observations((observation(2),)))
    with pytest.raises(AuthorityStreamFederationError, match="digest disagrees"):
        verify_authority_stream_federation(
            sources=(a,), run_id="run:qualification", output=output,
            output_sha256=result["output_sha256"],
        )


def test_empty_stream_remains_empty_without_a_coverage_claim(tmp_path: Path) -> None:
    a = source(tmp_path, "empty")
    output = tmp_path / "out"
    result = federate_authority_streams(sources=(a,), run_id="run:qualification", output=output)
    assert result["observation_count"] == 0
    assert result["coverage"] == "stream-integrity-only"
    assert output.read_bytes() == b""


def test_merge_does_not_read_whole_streams(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    values = tuple(observation(i) for i in range(1, 1001))
    a = source(tmp_path, "many", *values)
    def reject_whole_read(*args: object, **kwargs: object) -> bytes:
        raise AssertionError("whole-stream read is forbidden")
    monkeypatch.setattr(Path, "read_bytes", reject_whole_read)
    report = federate_authority_streams(sources=(a,), run_id="run:qualification",
                                       output=tmp_path / "out")
    assert report["observation_count"] == 1000


def test_cli_reports_only_stream_integrity_and_rejects_wrong_pin(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    import json
    from src.ambit.authority_observation_stream_federation_cli import main
    a = source(tmp_path, "execution", observation(1))
    output = tmp_path / "out"
    args = [str(output), "--run-id", "run:qualification",
            "--source", a.label, str(a.path), a.sha256]
    assert main(["create", *args]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["coverage"] == "stream-integrity-only"
    assert main(["verify", *args, "--output-sha256", report["output_sha256"]]) == 0
    capsys.readouterr()
    assert main(["verify", *args, "--output-sha256", "0" * 64]) == 65
    assert "digest disagrees" in capsys.readouterr().err
