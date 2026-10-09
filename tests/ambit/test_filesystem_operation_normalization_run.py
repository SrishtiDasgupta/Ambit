from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.filesystem_operation_normalization_cli import main
from src.ambit.filesystem_operation_normalization_run import (
    FilesystemOperationNormalizationRunError,
    materialize_filesystem_operation_normalization,
)
from src.ambit.storage.jsonl_filesystem_operations import (
    read_filesystem_operation_stream,
)
from src.ambit.storage.jsonl_filesystem_sensor_records import (
    write_filesystem_sensor_stream,
)
from tests.ambit.test_filesystem_operation_normalizer import RUN_ID, stream


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def source_run(tmp_path: Path) -> Path:
    root = tmp_path / "source-run"
    filesystem = root / "filesystem-collector"
    journal = root / "journal"
    filesystem.mkdir(parents=True)
    journal.mkdir()
    stream_path = filesystem / "filesystem.jsonl"
    write_filesystem_sensor_stream(stream_path, stream())
    payloads = {
        "active-context.jsonl": b"context\nstarted\n",
        "active-context-manifest.json": b"{}\n",
        "filesystem.raw": b"raw",
        "collector-terminal.json": b"{}\n",
        "filesystem.jsonl": stream_path.read_bytes(),
        "collector.stderr": b"",
        "workload-finished-transition.json": b"{}\n",
    }
    terminal_result = canonical(
        {
            "collector_returncode": 0,
            "disposition": "sealed",
            "event_count": 1,
            "failures": [],
            "filesystem_stream_sha256": sha(payloads["filesystem.jsonl"]),
            "filesystem_stream_size_bytes": len(payloads["filesystem.jsonl"]),
            "terminal_health_sha256": "a" * 64,
        }
    )
    payloads["terminal-result.json"] = terminal_result
    for name, payload in payloads.items():
        (filesystem / name).write_bytes(payload)
    terminal_manifest = canonical(
        {
            "schema_version": "ambit.pilot-filesystem-collector-terminal-manifest/v0.1",
            "run_id": RUN_ID,
            "job_id": 14143,
            "channel_plan_sha256": "b" * 64,
            "deployment_plan_sha256": "c" * 64,
            "files": [
                {"name": name, "sha256": sha(payload), "size_bytes": len(payload)}
                for name, payload in sorted(payloads.items())
            ],
        }
    )
    (filesystem / "terminal-manifest.json").write_bytes(terminal_manifest)
    terminal_set = canonical(
        {
            "schema_version": "ambit.pilot-harness-dual-collector-terminal/v0.1",
            "run_id": RUN_ID,
            "deployment_plan_sha256": "c" * 64,
            "process_terminal_sha256": "d" * 64,
            "filesystem_terminal_sha256": sha(terminal_manifest),
        }
    )
    (root / "collector-terminal-set.json").write_bytes(terminal_set)
    outcome = canonical(
        {
            "schema_version": "ambit.pilot-harness-outcome/v0.2",
            "run_id": RUN_ID,
            "deployment_plan_sha256": "c" * 64,
            "job_id": 14143,
            "step_id": "14143.0",
            "node_name": "white-lion-node1",
            "collector_terminal_sha256": sha(terminal_set),
        }
    )
    (root / "run-outcome.json").write_bytes(outcome)
    completed = canonical(
        {
            "schema_version": "ambit.pilot-harness-transition/v0.2",
            "run_id": RUN_ID,
            "phase": "completed",
            "sequence_number": 10,
            "failure_code": None,
            "plan_sha256": "c" * 64,
            "job_id": 14143,
            "step_id": "14143.0",
            "node_name": "white-lion-node1",
            "collector_terminal_sha256": sha(terminal_set),
            "run_outcome_sha256": sha(outcome),
        }
    )
    (journal / "000010-completed.json").write_bytes(completed)
    return root


def test_completed_dual_sensor_run_materializes_source_bound_operations(
    tmp_path: Path,
) -> None:
    source = source_run(tmp_path)
    destination = tmp_path / "normalized"

    result = materialize_filesystem_operation_normalization(source, destination)

    assert result.operation_count == 1
    records = read_filesystem_operation_stream(
        destination / "filesystem-operations.jsonl", expected_run_id=RUN_ID
    )
    assert len(records) == 1
    report = json.loads((destination / "normalization-report.json").read_bytes())
    assert report["disposition"] == "normalized"
    assert report["object_backed_count"] == 1
    assert report["path_only_count"] == 0
    manifest = json.loads((destination / "manifest.json").read_bytes())
    assert manifest["source_terminal_set_sha256"] == sha(
        (source / "collector-terminal-set.json").read_bytes()
    )
    with pytest.raises(FileExistsError):
        materialize_filesystem_operation_normalization(source, destination)


def test_changed_manifest_member_is_rejected(tmp_path: Path) -> None:
    source = source_run(tmp_path)
    with (source / "filesystem-collector/filesystem.jsonl").open("ab") as stream_file:
        stream_file.write(b"\n")

    with pytest.raises(
        FilesystemOperationNormalizationRunError, match="terminal manifest"
    ):
        materialize_filesystem_operation_normalization(
            source, tmp_path / "normalized"
        )


def test_symlinked_source_directory_is_rejected(tmp_path: Path) -> None:
    source = source_run(tmp_path)
    alias = tmp_path / "source-alias"
    alias.symlink_to(source, target_is_directory=True)

    with pytest.raises(
        FilesystemOperationNormalizationRunError, match="unsafe directory"
    ):
        materialize_filesystem_operation_normalization(
            alias, tmp_path / "normalized"
        )


def test_noncanonical_control_json_is_rejected(tmp_path: Path) -> None:
    source = source_run(tmp_path)
    completed_path = source / "journal/000010-completed.json"
    completed = json.loads(completed_path.read_bytes())
    completed_path.write_text(json.dumps(completed, indent=2) + "\n")

    with pytest.raises(
        FilesystemOperationNormalizationRunError, match="not canonical JSON"
    ):
        materialize_filesystem_operation_normalization(
            source, tmp_path / "normalized"
        )


def test_terminal_set_substitution_is_rejected(tmp_path: Path) -> None:
    source = source_run(tmp_path)
    terminal_set_path = source / "collector-terminal-set.json"
    value = json.loads(terminal_set_path.read_bytes())
    value["filesystem_terminal_sha256"] = "e" * 64
    terminal_set_path.write_bytes(canonical(value))

    with pytest.raises(
        FilesystemOperationNormalizationRunError, match="completion chain"
    ):
        materialize_filesystem_operation_normalization(
            source, tmp_path / "normalized"
        )


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("deployment_plan_sha256", "f" * 64),
        ("job_id", 99999),
        ("step_id", "14143.9"),
        ("node_name", "different-node"),
    ],
)
def test_rehashed_outcome_identity_substitution_is_rejected(
    tmp_path: Path,
    field: str,
    replacement: object,
) -> None:
    source = source_run(tmp_path)
    outcome_path = source / "run-outcome.json"
    completed_path = source / "journal/000010-completed.json"
    outcome = json.loads(outcome_path.read_bytes())
    outcome[field] = replacement
    outcome_path.write_bytes(canonical(outcome))
    completed = json.loads(completed_path.read_bytes())
    completed["run_outcome_sha256"] = sha(outcome_path.read_bytes())
    completed_path.write_bytes(canonical(completed))

    with pytest.raises(
        FilesystemOperationNormalizationRunError, match="completion chain"
    ):
        materialize_filesystem_operation_normalization(
            source, tmp_path / "normalized"
        )


def test_cli_reports_bounded_result(tmp_path: Path, capsys) -> None:
    source = source_run(tmp_path)
    destination = tmp_path / "normalized"

    assert main([str(source), str(destination)]) == 0
    output = capsys.readouterr().out
    assert f"output={destination}" in output
    assert "operations=1" in output
    assert "disposition=normalized" in output
