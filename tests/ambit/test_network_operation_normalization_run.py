from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.network_operation_normalization_cli import main
from src.ambit.network_operation_normalization_run import (
    NetworkOperationNormalizationRunError,
    materialize_network_operation_normalization,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkSocketEvent,
)
from src.ambit.storage.jsonl_network_operations import read_network_operation_stream
from src.ambit.storage.jsonl_network_sensor_records import encode_network_sensor_record
from tests.ambit.test_network_operation_normalizer import (
    _common,
    _context,
    _endpoint,
    _health,
    _started,
)


RUN_ID = "network-run-001"


def _source(path: Path) -> str:
    event = NetworkSocketEvent(
        _common(1), 7, 99, NetworkOperation.CONNECT,
        NetworkOperationOutcome.SUCCEEDED, 0, None,
        _endpoint(b"192.0.2.10", 443), None, "sys_connect",
    )
    payload = b"".join(
        encode_network_sensor_record(item)
        for item in (_context(), _started(), event, _health(1))
    )
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def test_materialization_is_source_bound_canonical_and_atomic(tmp_path: Path) -> None:
    source = tmp_path / "network.jsonl"
    digest = _source(source)
    destination = tmp_path / "normalized"

    result = materialize_network_operation_normalization(
        source, destination, run_id=RUN_ID, source_sha256=digest,
    )

    assert result.operation_count == 1
    assert result.output_directory == destination
    assert len(read_network_operation_stream(
        destination / "network-operations.jsonl", expected_run_id=RUN_ID
    )) == 1
    report = json.loads((destination / "normalization-report.json").read_bytes())
    manifest = json.loads((destination / "manifest.json").read_bytes())
    assert report["source_stream_sha256"] == digest
    assert report["operation_counts"] == {"network.connect": 1}
    assert manifest["source_stream_sha256"] == digest
    assert len(manifest["files"]) == 2
    assert not tuple(tmp_path.glob(".normalized.*.partial"))


def test_materialization_rejects_wrong_digest_symlink_and_existing_output(
    tmp_path: Path,
) -> None:
    source = tmp_path / "network.jsonl"
    digest = _source(source)
    with pytest.raises(NetworkOperationNormalizationRunError, match="digest"):
        materialize_network_operation_normalization(
            source, tmp_path / "wrong", run_id=RUN_ID, source_sha256="0" * 64,
        )
    link = tmp_path / "link.jsonl"
    link.symlink_to(source)
    with pytest.raises(NetworkOperationNormalizationRunError, match="safe regular"):
        materialize_network_operation_normalization(
            link, tmp_path / "linked", run_id=RUN_ID, source_sha256=digest,
        )
    destination = tmp_path / "exists"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_network_operation_normalization(
            source, destination, run_id=RUN_ID, source_sha256=digest,
        )


def test_cli_materializes_and_reports_manifest_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "network.jsonl"
    digest = _source(source)
    destination = tmp_path / "normalized"
    assert main([
        str(source), str(destination), "--run-id", RUN_ID,
        "--source-sha256", digest,
    ]) == 0
    output = capsys.readouterr().out
    assert f"output={destination}" in output
    assert "operations=1" in output


def test_clean_empty_source_materializes_collected_empty_output(tmp_path: Path) -> None:
    source = tmp_path / "network.jsonl"
    payload = b"".join(
        encode_network_sensor_record(item)
        for item in (_context(), _started(), _health(0))
    )
    source.write_bytes(payload)
    destination = tmp_path / "empty-normalized"

    result = materialize_network_operation_normalization(
        source,
        destination,
        run_id=RUN_ID,
        source_sha256=hashlib.sha256(payload).hexdigest(),
    )

    assert result.operation_count == 0
    assert (destination / "network-operations.jsonl").read_bytes() == b""
    report = json.loads((destination / "normalization-report.json").read_bytes())
    assert report["operation_count"] == 0
    assert report["operation_counts"] == {}
