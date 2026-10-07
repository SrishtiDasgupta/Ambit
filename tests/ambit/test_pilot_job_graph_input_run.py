from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.pilot_job_graph_input_cli import main
from src.ambit.pilot_job_graph_input_run import (
    PilotJobGraphInputRunError,
    build_pilot_job_graph_input_from_directory,
)
from src.ambit.storage.json_pilot_job_graph_input import read_pilot_job_graph_input
from src.ambit.storage.json_pilot_process_parent_reconciliation import (
    encode_pilot_process_parent_reconciliation,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from tests.ambit.test_pilot_job_graph_input import _inputs


def _source(tmp_path: Path) -> Path:
    manifest, _, projection, _, reconciliation, _ = _inputs()
    source = tmp_path / "identity"
    source.mkdir()
    projection_payload = encode_pilot_task_process_projection(projection)
    reconciliation_payload = encode_pilot_process_parent_reconciliation(reconciliation)
    (source / "task-process-projection.json").write_bytes(projection_payload)
    (source / "process-parent-reconciliation.json").write_bytes(reconciliation_payload)
    manifest["artifacts"][0]["size_bytes"] = len(projection_payload)
    manifest["artifacts"][1]["size_bytes"] = len(reconciliation_payload)
    (source / "identity-derivation-manifest.json").write_bytes(
        (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    return source


def test_directory_run_verifies_sources_and_publishes_canonical_output(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path)
    destination = tmp_path / "pilot-job-graph-input.json"

    result = build_pilot_job_graph_input_from_directory(source, destination)

    assert result.output_path == destination
    assert read_pilot_job_graph_input(destination) == result.graph_input
    assert destination.stat().st_mode & 0o777 == 0o600
    assert len(result.graph_input.vertices) == 8
    assert len(result.graph_input.relationships) == 10


def test_changed_derived_artifact_is_rejected_without_output(tmp_path: Path) -> None:
    source = _source(tmp_path)
    destination = tmp_path / "pilot-job-graph-input.json"
    path = source / "task-process-projection.json"
    path.write_bytes(path.read_bytes() + b" ")

    with pytest.raises(PilotJobGraphInputRunError, match="projection"):
        build_pilot_job_graph_input_from_directory(source, destination)

    assert not destination.exists()


def test_cli_prints_short_auditable_summary(tmp_path: Path, capsys) -> None:
    source = _source(tmp_path)
    destination = tmp_path / "pilot-job-graph-input.json"

    assert main([str(source), str(destination)]) == 0

    output = capsys.readouterr().out.splitlines()
    assert output == [
        f"output={destination}",
        "vertices=8",
        "relationships=10",
        "processes=5",
        "parent-relationships=3",
        "deferred=3",
        f"sha256={hashlib.sha256(destination.read_bytes()).hexdigest()}",
    ]
