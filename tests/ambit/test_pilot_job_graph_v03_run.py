from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from src.ambit.network_operation_graph_run import materialize_network_operation_graph
from src.ambit.network_process_binding_run import materialize_network_process_bindings
from src.ambit.pilot_job_graph_v03_cli import main
from src.ambit.pilot_job_graph_v03_run import (
    PilotJobGraphV03RunError,
    materialize_pilot_job_graph_v03,
)
from src.ambit.storage.json_pilot_job_graph_v03 import decode_pilot_job_graph_v03
from tests.ambit.test_network_process_binding_run import sources as network_sources
from tests.ambit.test_pilot_job_graph_v02_run import packages as v02_packages


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packages(tmp_path: Path) -> tuple[Path, Path, Path]:
    structural_root, filesystem_root = v02_packages(tmp_path)
    operation_root, process_root, process_path = network_sources(tmp_path)
    binding_root = tmp_path / "network-bindings"
    network_root = tmp_path / "network-graph"
    materialize_network_process_bindings(
        operation_root, process_root, process_path, binding_root
    )
    materialize_network_operation_graph(operation_root, binding_root, network_root)
    return structural_root, filesystem_root, network_root


def test_sealed_v03_composed_graph_package_is_deterministic(tmp_path: Path) -> None:
    structural_root, filesystem_root, network_root = packages(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"
    result = materialize_pilot_job_graph_v03(
        structural_root, filesystem_root, network_root, first
    )
    materialize_pilot_job_graph_v03(
        structural_root, filesystem_root, network_root, second
    )

    assert result.filesystem_operation_count == 1
    assert result.network_operation_count == 1
    assert result.network_resource_count == 2
    assert result.process_endpoint_binding_count == 1
    for name in (
        "pilot-job-graph-v03.json",
        "pilot-job-graph-v03-build-report.json",
        "pilot-job-graph-v03-build-manifest.json",
    ):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    graph = decode_pilot_job_graph_v03(
        (first / "pilot-job-graph-v03.json").read_bytes()
    )
    assert len(graph.network_projection.assertions) == 1
    assert sha(first / "pilot-job-graph-v03-build-manifest.json") == result.manifest_sha256


def test_tampered_network_projection_is_rejected(tmp_path: Path) -> None:
    structural_root, filesystem_root, network_root = packages(tmp_path)
    with (network_root / "network-operation-graph.json").open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(PilotJobGraphV03RunError, match="disagrees"):
        materialize_pilot_job_graph_v03(
            structural_root, filesystem_root, network_root, tmp_path / "output"
        )


def test_network_report_semantic_disagreement_is_rejected(tmp_path: Path) -> None:
    structural_root, filesystem_root, network_root = packages(tmp_path)
    report_path = network_root / "projection-report.json"
    report = json.loads(report_path.read_bytes())
    report["operation_assertion_count"] = 2
    report_bytes = (
        json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    report_path.write_bytes(report_bytes)
    manifest_path = network_root / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for item in manifest["files"]:
        if item["name"] == "projection-report.json":
            item["sha256"] = hashlib.sha256(report_bytes).hexdigest()
            item["size_bytes"] = len(report_bytes)
    os.chmod(manifest_path, 0o600)
    manifest_path.write_bytes(
        (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    with pytest.raises(PilotJobGraphV03RunError, match="cannot be composed"):
        materialize_pilot_job_graph_v03(
            structural_root, filesystem_root, network_root, tmp_path / "output"
        )


def test_v03_cli_prints_all_channel_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    structural_root, filesystem_root, network_root = packages(tmp_path)
    destination = tmp_path / "output"
    assert main([
        str(structural_root), str(filesystem_root), str(network_root), str(destination)
    ]) == 0
    output = capsys.readouterr().out
    assert "filesystem_operations=1" in output
    assert "network_operations=1" in output
    assert "process_endpoint_bindings=1" in output
