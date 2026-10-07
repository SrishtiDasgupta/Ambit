"""Atomic publication of a pilot job graph and complete build report."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .pilot_job_graph_build import PilotJobGraphBuild, build_pilot_job_graph
from .storage.json_pilot_job_graph import (
    encode_pilot_job_graph,
    encode_pilot_job_graph_build_report,
)
from .storage.json_pilot_job_graph_input import read_pilot_job_graph_input


PILOT_JOB_GRAPH_BUILD_MANIFEST_SCHEMA_V01 = (
    "ambit.pilot-job-graph-build-manifest/v0.1"
)


@dataclass(frozen=True)
class PilotJobGraphDirectoryBuild:
    output_directory: Path
    build: PilotJobGraphBuild


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def build_pilot_job_graph_directory(
    graph_input_path: Path, output_directory: Path
) -> PilotJobGraphDirectoryBuild:
    source = Path(graph_input_path)
    destination = Path(output_directory)
    if destination.exists():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    if source.is_symlink() or not source.is_file():
        raise ValueError("graph input must be a regular file")
    source_payload = source.read_bytes()
    graph_input = read_pilot_job_graph_input(source)
    build = build_pilot_job_graph(graph_input)
    graph_payload = encode_pilot_job_graph(build.graph)
    report_payload = encode_pilot_job_graph_build_report(build.report)
    manifest_payload = (
        json.dumps({
            "schema_version": PILOT_JOB_GRAPH_BUILD_MANIFEST_SCHEMA_V01,
            "run_id": graph_input.run_id,
            "source_graph_input_sha256": hashlib.sha256(source_payload).hexdigest(),
            "artifacts": [
                {
                    "name": "pilot-job-graph.json",
                    "sha256": hashlib.sha256(graph_payload).hexdigest(),
                    "size_bytes": len(graph_payload),
                },
                {
                    "name": "pilot-job-graph-build-report.json",
                    "sha256": hashlib.sha256(report_payload).hexdigest(),
                    "size_bytes": len(report_payload),
                },
            ],
        }, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()
    temporary = Path(tempfile.mkdtemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    ))
    try:
        os.chmod(temporary, 0o700)
        _write(temporary / "pilot-job-graph.json", graph_payload)
        _write(temporary / "pilot-job-graph-build-report.json", report_payload)
        _write(temporary / "pilot-job-graph-build-manifest.json", manifest_payload)
        if destination.exists():
            raise FileExistsError(destination)
        os.rename(temporary, destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return PilotJobGraphDirectoryBuild(destination, build)
