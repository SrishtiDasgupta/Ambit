from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.pilot_job_graph_cli import main
from src.ambit.pilot_job_graph_run import build_pilot_job_graph_directory
from src.ambit.storage.json_pilot_job_graph import (
    read_pilot_job_graph,
    read_pilot_job_graph_build_report,
)
from src.ambit.storage.json_pilot_job_graph_input import (
    encode_pilot_job_graph_input,
)
from tests.ambit.test_pilot_job_graph_input import _build


def _input(tmp_path: Path) -> Path:
    path = tmp_path / "pilot-job-graph-input.json"
    path.write_bytes(encode_pilot_job_graph_input(_build()))
    return path


def test_run_atomically_publishes_graph_report_and_binding_manifest(tmp_path: Path) -> None:
    input_path = _input(tmp_path)
    destination = tmp_path / "graph-build"

    result = build_pilot_job_graph_directory(input_path, destination)

    assert result.output_directory == destination
    graph = read_pilot_job_graph(destination / "pilot-job-graph.json")
    report = read_pilot_job_graph_build_report(
        destination / "pilot-job-graph-build-report.json"
    )
    manifest = json.loads(
        (destination / "pilot-job-graph-build-manifest.json").read_bytes()
    )
    assert graph == result.build.graph
    assert report == result.build.report
    assert manifest["source_graph_input_sha256"] == hashlib.sha256(
        input_path.read_bytes()
    ).hexdigest()
    assert {item["name"] for item in manifest["artifacts"]} == {
        "pilot-job-graph.json",
        "pilot-job-graph-build-report.json",
    }
    assert destination.stat().st_mode & 0o777 == 0o700
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in destination.iterdir())


def test_existing_destination_is_never_replaced(tmp_path: Path) -> None:
    input_path = _input(tmp_path)
    destination = tmp_path / "graph-build"
    destination.mkdir()
    marker = destination / "keep"
    marker.write_text("unchanged")

    with pytest.raises(FileExistsError):
        build_pilot_job_graph_directory(input_path, destination)

    assert marker.read_text() == "unchanged"


def test_cli_reports_the_complete_small_graph(tmp_path: Path, capsys) -> None:
    input_path = _input(tmp_path)
    destination = tmp_path / "graph-build"

    assert main([str(input_path), str(destination)]) == 0

    assert capsys.readouterr().out.splitlines() == [
        f"output={destination}",
        "vertices=8",
        "relationships=10",
        "included-assertions=18",
        "deferred-identities=3",
    ]
