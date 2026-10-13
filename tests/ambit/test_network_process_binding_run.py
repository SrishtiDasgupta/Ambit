from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.network_process_binding_cli import main
from src.ambit.network_process_binding_run import (
    NetworkProcessBindingRunError,
    materialize_network_process_bindings,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.jsonl_network_operations import (
    write_network_operation_stream,
)
from src.ambit.storage.jsonl_process_sensor_records import write_process_sensor_stream
from tests.ambit.test_filesystem_process_binding import process_stream, projection
from tests.ambit.test_network_process_binding import operations


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sources(tmp_path: Path, *, empty: bool = False) -> tuple[Path, Path, Path]:
    operation_root = tmp_path / "network-operations"
    process_root = tmp_path / "process-derived"
    process_path = tmp_path / "process.jsonl"
    operation_root.mkdir()
    process_root.mkdir()
    run_id = projection().run_id

    operation_path = operation_root / "network-operations.jsonl"
    write_network_operation_stream(
        operation_path, () if empty else operations(), expected_run_id=run_id
    )
    operation_bytes = operation_path.read_bytes()
    report = canonical({
        "schema_version": "ambit.network-operation-normalization-report/v0.1",
        "run_id": run_id,
        "source_artifact_id": "network-stream-sha256:" + "a" * 64,
        "source_stream_sha256": "a" * 64,
        "source_stream_size_bytes": 100,
        "operation_stream_sha256": sha(operation_bytes),
        "operation_stream_size_bytes": len(operation_bytes),
        "operation_count": 0 if empty else 1,
        "disposition": "normalized",
        "failures": [],
    })
    (operation_root / "normalization-report.json").write_bytes(report)
    (operation_root / "manifest.json").write_bytes(canonical({
        "schema_version": "ambit.network-operation-normalization-manifest/v0.1",
        "run_id": run_id,
        "source_artifact_id": "network-stream-sha256:" + "a" * 64,
        "source_stream_sha256": "a" * 64,
        "source_stream_size_bytes": 100,
        "files": [
            {
                "name": "network-operations.jsonl",
                "sha256": sha(operation_bytes),
                "size_bytes": len(operation_bytes),
            },
            {
                "name": "normalization-report.json",
                "sha256": sha(report),
                "size_bytes": len(report),
            },
        ],
    }))

    projection_bytes = encode_pilot_task_process_projection(projection())
    (process_root / "task-process-projection.json").write_bytes(projection_bytes)
    write_process_sensor_stream(process_path, process_stream())
    process_bytes = process_path.read_bytes()
    (process_root / "identity-derivation-manifest.json").write_bytes(canonical({
        "schema_version": "ambit.pilot-identity-derivation-manifest/v0.3",
        "run_id": run_id,
        "boot_id": projection().boot_id,
        "source_process_stream_sha256": sha(process_bytes),
        "artifacts": [
            {
                "name": "task-process-projection.json",
                "sha256": sha(projection_bytes),
                "size_bytes": len(projection_bytes),
            }
        ],
    }))
    return operation_root, process_root, process_path


def test_source_bound_network_process_run_materializes_complete_join(
    tmp_path: Path,
) -> None:
    operation_root, process_root, process_path = sources(tmp_path)
    destination = tmp_path / "bindings"

    result = materialize_network_process_bindings(
        operation_root, process_root, process_path, destination
    )

    assert result.operation_count == 1
    assert result.confirmed_process_count == 1
    report = json.loads((destination / "binding-report.json").read_bytes())
    assert report["disposition"] == "complete"
    assert report["status_counts"]["confirmed-task-and-process"] == 1
    assert (destination / "manifest.json").is_file()


def test_source_bound_network_process_run_supports_collected_empty(
    tmp_path: Path,
) -> None:
    operation_root, process_root, process_path = sources(tmp_path, empty=True)
    destination = tmp_path / "bindings"

    result = materialize_network_process_bindings(
        operation_root, process_root, process_path, destination
    )

    assert result.operation_count == 0
    assert result.confirmed_process_count == 0
    report = json.loads((destination / "binding-report.json").read_bytes())
    assert report["disposition"] == "complete"


def test_substituted_network_process_stream_is_rejected(tmp_path: Path) -> None:
    operation_root, process_root, process_path = sources(tmp_path)
    process_path.write_bytes(process_path.read_bytes() + b"\n")

    with pytest.raises(NetworkProcessBindingRunError, match="disagrees"):
        materialize_network_process_bindings(
            operation_root, process_root, process_path, tmp_path / "bindings"
        )


def test_substituted_network_operation_stream_is_rejected(tmp_path: Path) -> None:
    operation_root, process_root, process_path = sources(tmp_path)
    (operation_root / "network-operations.jsonl").write_bytes(b"substituted\n")

    with pytest.raises(NetworkProcessBindingRunError, match="disagrees"):
        materialize_network_process_bindings(
            operation_root, process_root, process_path, tmp_path / "bindings"
        )


def test_semantically_inconsistent_normalization_report_is_rejected(
    tmp_path: Path,
) -> None:
    operation_root, process_root, process_path = sources(tmp_path)
    report_path = operation_root / "normalization-report.json"
    report = json.loads(report_path.read_bytes())
    report["run_id"] = "different-run"
    report_bytes = canonical(report)
    report_path.write_bytes(report_bytes)
    manifest_path = operation_root / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for item in manifest["files"]:
        if item["name"] == "normalization-report.json":
            item["sha256"] = sha(report_bytes)
            item["size_bytes"] = len(report_bytes)
    manifest_path.write_bytes(canonical(manifest))

    with pytest.raises(NetworkProcessBindingRunError, match="normalization report"):
        materialize_network_process_bindings(
            operation_root, process_root, process_path, tmp_path / "bindings"
        )


def test_network_process_binding_cli_prints_bounded_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    operation_root, process_root, process_path = sources(tmp_path)
    destination = tmp_path / "bindings"

    assert main([
        str(operation_root), str(process_root), str(process_path), str(destination)
    ]) == 0
    output = capsys.readouterr().out
    assert "operations=1" in output
    assert "confirmed_processes=1" in output
