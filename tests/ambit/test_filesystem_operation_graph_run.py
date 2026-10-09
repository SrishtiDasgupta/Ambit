from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.filesystem_operation_graph_cli import main
from src.ambit.filesystem_operation_graph_run import (
    FilesystemOperationGraphRunError,
    materialize_filesystem_operation_graph,
)
from src.ambit.filesystem_process_binding_run import (
    materialize_filesystem_process_bindings,
)
from tests.ambit.test_filesystem_process_binding_run import sources


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packages(tmp_path: Path) -> tuple[Path, Path]:
    operation_root, process_root, source_root = sources(tmp_path)
    binding_root = tmp_path / "bindings"
    materialize_filesystem_process_bindings(
        operation_root, process_root, source_root, binding_root
    )
    return operation_root, binding_root


def test_source_bound_graph_package_is_deterministic(tmp_path: Path) -> None:
    operation_root, binding_root = packages(tmp_path)
    first = tmp_path / "graph-first"
    second = tmp_path / "graph-second"

    result = materialize_filesystem_operation_graph(
        operation_root, binding_root, first
    )
    materialize_filesystem_operation_graph(operation_root, binding_root, second)

    assert result.operation_assertion_count == 1
    assert result.resource_vertex_count == 1
    for name in (
        "filesystem-operation-graph.json",
        "projection-report.json",
        "manifest.json",
    ):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    report = json.loads((first / "projection-report.json").read_bytes())
    assert report["disposition"] == "projected"
    assert report["operation_assertion_count"] == 1
    assert sha(first / "manifest.json") == result.manifest_sha256
    assert (first / "manifest.json").stat().st_mode & 0o777 == 0o400


def test_substituted_binding_set_is_rejected(tmp_path: Path) -> None:
    operation_root, binding_root = packages(tmp_path)
    with (binding_root / "filesystem-process-bindings.json").open("ab") as stream:
        stream.write(b"\n")

    with pytest.raises(FilesystemOperationGraphRunError, match="disagrees"):
        materialize_filesystem_operation_graph(
            operation_root, binding_root, tmp_path / "graph"
        )


def test_operation_manifest_substitution_is_rejected(tmp_path: Path) -> None:
    operation_root, binding_root = packages(tmp_path)
    manifest = json.loads((operation_root / "manifest.json").read_bytes())
    manifest["source_terminal_set_sha256"] = "f" * 64
    (operation_root / "manifest.json").write_bytes(
        (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )

    with pytest.raises(FilesystemOperationGraphRunError, match="identities disagree"):
        materialize_filesystem_operation_graph(
            operation_root, binding_root, tmp_path / "graph"
        )


def test_cli_prints_bounded_projection_summary(tmp_path: Path, capsys) -> None:
    operation_root, binding_root = packages(tmp_path)
    destination = tmp_path / "graph"

    assert main([str(operation_root), str(binding_root), str(destination)]) == 0
    output = capsys.readouterr().out
    assert "operation_assertions=1" in output
    assert "resource_vertices=1" in output
