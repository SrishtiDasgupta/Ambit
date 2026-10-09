from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.filesystem_process_binding_cli import main
from src.ambit.filesystem_process_binding_run import (
    FilesystemProcessBindingRunError,
    materialize_filesystem_process_bindings,
)
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from src.ambit.storage.jsonl_filesystem_operations import (
    write_filesystem_operation_stream,
)
from src.ambit.storage.jsonl_process_sensor_records import write_process_sensor_stream
from tests.ambit.test_filesystem_process_binding import (
    BOOT_ID,
    operations,
    process_stream,
    projection,
)
from tests.ambit.test_filesystem_operation_normalizer import RUN_ID
from tests.ambit.test_pilot_process_scope_normalizer import event


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sources(tmp_path: Path) -> tuple[Path, Path, Path]:
    operation_root = tmp_path / "operations"
    process_root = tmp_path / "process-derived"
    source_root = tmp_path / "source"
    operation_root.mkdir()
    process_root.mkdir()
    (source_root / "collector-terminal").mkdir(parents=True)

    operation_path = operation_root / "filesystem-operations.jsonl"
    write_filesystem_operation_stream(
        operation_path, operations(), expected_run_id=RUN_ID
    )
    report = canonical({"disposition": "normalized"})
    (operation_root / "normalization-report.json").write_bytes(report)
    completed = canonical({"phase": "completed", "run_id": RUN_ID})
    outcome = canonical({"run_id": RUN_ID})
    terminal_set = canonical({"run_id": RUN_ID, "status": "sealed"})
    (source_root / "journal").mkdir()
    (source_root / "journal/000010-completed.json").write_bytes(completed)
    (source_root / "run-outcome.json").write_bytes(outcome)
    (source_root / "collector-terminal-set.json").write_bytes(terminal_set)
    outcome_sha = sha(outcome)
    operation_manifest = canonical(
        {
            "schema_version": "ambit.filesystem-operation-normalization-manifest/v0.1",
            "run_id": RUN_ID,
            "source_completed_transition_sha256": sha(completed),
            "source_run_outcome_sha256": outcome_sha,
            "source_terminal_set_sha256": sha(terminal_set),
            "files": [
                {
                    "name": "filesystem-operations.jsonl",
                    "sha256": sha(operation_path.read_bytes()),
                    "size_bytes": operation_path.stat().st_size,
                },
                {
                    "name": "normalization-report.json",
                    "sha256": sha(report),
                    "size_bytes": len(report),
                },
            ],
        }
    )
    (operation_root / "manifest.json").write_bytes(operation_manifest)

    process_event = event(1, 23_741, kind=ProcessEventKind.EXEC)
    process_event = replace(
        process_event,
        common=replace(
            process_event.common, pid=1001, tgid=1001, boot_ns=105
        ),
    )
    process_records = process_stream(process_event)
    process_stream_path = source_root / "collector-terminal/process.jsonl"
    write_process_sensor_stream(process_stream_path, process_records)
    projection_bytes = encode_pilot_task_process_projection(projection())
    (process_root / "task-process-projection.json").write_bytes(projection_bytes)
    process_manifest = canonical(
        {
            "schema_version": "ambit.pilot-identity-derivation-manifest/v0.3",
            "run_id": RUN_ID,
            "boot_id": BOOT_ID,
            "cluster_name": "white-lion",
            "node_name": "white-lion-node1",
            "job_id": 1,
            "step_id": "1.0",
            "source_run_outcome_sha256": outcome_sha,
            "source_process_stream_sha256": sha(process_stream_path.read_bytes()),
            "verified_anchor_count": 1,
            "verified_parent_link_count": 0,
            "artifacts": [
                {
                    "name": "task-process-projection.json",
                    "sha256": sha(projection_bytes),
                    "size_bytes": len(projection_bytes),
                }
            ],
        }
    )
    (process_root / "identity-derivation-manifest.json").write_bytes(
        process_manifest
    )
    return operation_root, process_root, source_root


def test_source_bound_run_materializes_complete_join(tmp_path: Path) -> None:
    operation_root, process_root, source_root = sources(tmp_path)
    destination = tmp_path / "bindings"

    result = materialize_filesystem_process_bindings(
        operation_root, process_root, source_root, destination
    )

    assert result.operation_count == 1
    assert result.confirmed_process_count == 1
    report = json.loads((destination / "binding-report.json").read_bytes())
    assert report["disposition"] == "complete"
    assert report["status_counts"]["confirmed-task-and-process"] == 1
    assert (destination / "manifest.json").is_file()


def test_substituted_process_stream_is_rejected(tmp_path: Path) -> None:
    operation_root, process_root, source_root = sources(tmp_path)
    with (source_root / "collector-terminal/process.jsonl").open("ab") as stream:
        stream.write(b"\n")

    with pytest.raises(FilesystemProcessBindingRunError, match="disagrees"):
        materialize_filesystem_process_bindings(
            operation_root, process_root, source_root, tmp_path / "bindings"
        )


def test_substituted_source_outcome_is_rejected(tmp_path: Path) -> None:
    operation_root, process_root, source_root = sources(tmp_path)
    (source_root / "run-outcome.json").write_bytes(
        canonical({"run_id": RUN_ID, "substituted": True})
    )

    with pytest.raises(FilesystemProcessBindingRunError, match="sealed source run"):
        materialize_filesystem_process_bindings(
            operation_root, process_root, source_root, tmp_path / "bindings"
        )


def test_cli_prints_bounded_join_summary(tmp_path: Path, capsys) -> None:
    operation_root, process_root, source_root = sources(tmp_path)
    destination = tmp_path / "bindings"

    assert main(
        [
            str(operation_root),
            str(process_root),
            str(source_root),
            str(destination),
        ]
    ) == 0
    output = capsys.readouterr().out
    assert "operations=1" in output
    assert "confirmed_processes=1" in output
