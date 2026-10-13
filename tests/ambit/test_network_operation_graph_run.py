from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.network_operation_graph_cli import main
from src.ambit.network_operation_graph_run import (
    NetworkOperationGraphRunError,
    materialize_network_operation_graph,
)
from src.ambit.network_process_binding_run import (
    materialize_network_process_bindings,
)
from tests.ambit.test_network_process_binding_run import sources


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packages(tmp_path: Path, *, empty: bool = False) -> tuple[Path, Path]:
    operation_root, process_root, process_path = sources(tmp_path, empty=empty)
    binding_root = tmp_path / "bindings"
    materialize_network_process_bindings(
        operation_root, process_root, process_path, binding_root
    )
    return operation_root, binding_root


def test_source_bound_network_graph_package_is_deterministic(tmp_path: Path) -> None:
    operation_root, binding_root = packages(tmp_path)
    first = tmp_path / "graph-first"
    second = tmp_path / "graph-second"

    result = materialize_network_operation_graph(operation_root, binding_root, first)
    materialize_network_operation_graph(operation_root, binding_root, second)

    assert result.operation_assertion_count == 1
    assert result.resource_vertex_count == 2
    for name in (
        "network-operation-graph.json",
        "projection-report.json",
        "manifest.json",
    ):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    report = json.loads((first / "projection-report.json").read_bytes())
    assert report["disposition"] == "projected"
    assert report["operation_assertion_count"] == 1
    assert sha(first / "manifest.json") == result.manifest_sha256


def test_source_bound_network_graph_supports_collected_empty(tmp_path: Path) -> None:
    operation_root, binding_root = packages(tmp_path, empty=True)
    result = materialize_network_operation_graph(
        operation_root, binding_root, tmp_path / "graph"
    )
    assert result.operation_assertion_count == 0
    assert result.resource_vertex_count == 0


def test_substituted_network_binding_set_is_rejected(tmp_path: Path) -> None:
    operation_root, binding_root = packages(tmp_path)
    with (binding_root / "network-process-bindings.json").open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(NetworkOperationGraphRunError, match="disagrees"):
        materialize_network_operation_graph(
            operation_root, binding_root, tmp_path / "graph"
        )


def test_network_operation_manifest_substitution_is_rejected(tmp_path: Path) -> None:
    operation_root, binding_root = packages(tmp_path)
    manifest_path = operation_root / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["source_stream_sha256"] = "f" * 64
    manifest["source_artifact_id"] = "network-stream-sha256:" + "f" * 64
    manifest_path.write_bytes(
        (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    with pytest.raises(NetworkOperationGraphRunError, match="identities disagree"):
        materialize_network_operation_graph(
            operation_root, binding_root, tmp_path / "graph"
        )


def test_network_graph_cli_prints_bounded_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    operation_root, binding_root = packages(tmp_path)
    destination = tmp_path / "graph"
    assert main([str(operation_root), str(binding_root), str(destination)]) == 0
    output = capsys.readouterr().out
    assert "operation_assertions=1" in output
    assert "resource_vertices=2" in output
