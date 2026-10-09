from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.pilot_job_graph_build import (
    PilotGraphBuildDisposition,
    PilotGraphBuildEntry,
    PilotGraphBuildSourceKind,
    PilotJobGraphBuildReport,
)
from src.ambit.pilot_job_graph_v02_cli import main
from src.ambit.pilot_job_graph_v02_run import (
    PilotJobGraphV02RunError,
    materialize_pilot_job_graph_v02,
)
from src.ambit.storage.json_filesystem_operation_graph import (
    encode_filesystem_operation_graph_projection,
)
from src.ambit.storage.json_pilot_job_graph import (
    encode_pilot_job_graph,
    encode_pilot_job_graph_build_report,
)
from src.ambit.storage.json_pilot_job_graph_v02 import decode_pilot_job_graph_v02
from tests.ambit.test_pilot_job_graph_v02 import components


def canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def binding(name: str, payload: bytes) -> dict[str, object]:
    return {"name": name, "sha256": sha(payload), "size_bytes": len(payload)}


def packages(tmp_path: Path) -> tuple[Path, Path]:
    structural, projection = components()
    structural_root = tmp_path / "structural"
    structural_root.mkdir()
    graph_bytes = encode_pilot_job_graph(structural)
    report = PilotJobGraphBuildReport(
        structural.run_id,
        structural.graph_builder,
        structural.source_graph_input_sha256,
        sha(graph_bytes),
        tuple(
            PilotGraphBuildEntry(
                PilotGraphBuildSourceKind.VERTEX_ASSERTION,
                item.vertex_id,
                PilotGraphBuildDisposition.INCLUDED,
                item.vertex_id,
                "copied without semantic strengthening",
            )
            for item in structural.vertices
        ),
    )
    report_bytes = encode_pilot_job_graph_build_report(report)
    structural_manifest = canonical(
        {
            "schema_version": "ambit.pilot-job-graph-build-manifest/v0.1",
            "run_id": structural.run_id,
            "source_graph_input_sha256": structural.source_graph_input_sha256,
            "artifacts": [
                binding("pilot-job-graph.json", graph_bytes),
                binding("pilot-job-graph-build-report.json", report_bytes),
            ],
        }
    )
    (structural_root / "pilot-job-graph.json").write_bytes(graph_bytes)
    (structural_root / "pilot-job-graph-build-report.json").write_bytes(
        report_bytes
    )
    (structural_root / "pilot-job-graph-build-manifest.json").write_bytes(
        structural_manifest
    )

    filesystem_root = tmp_path / "filesystem"
    filesystem_root.mkdir()
    projection_bytes = encode_filesystem_operation_graph_projection(projection)
    operation_manifest_sha = "c" * 64
    binding_manifest_sha = "d" * 64
    projection_report = canonical(
        {
            "schema_version": "ambit.job-graph-filesystem-projection-report/v0.1",
            "run_id": projection.run_id,
            "operation_assertion_count": len(projection.assertions),
            "resource_vertex_count": len(projection.resources),
            "resource_identity_strength_counts": {"kernel-object": 1},
            "initiator_binding_status_counts": {
                "confirmed-task-and-process": 1
            },
            "source_operation_manifest_sha256": operation_manifest_sha,
            "source_binding_manifest_sha256": binding_manifest_sha,
            "projection_sha256": sha(projection_bytes),
            "disposition": "projected",
            "failures": [],
        }
    )
    filesystem_manifest = canonical(
        {
            "schema_version": "ambit.job-graph-filesystem-projection-manifest/v0.1",
            "run_id": projection.run_id,
            "source_operation_manifest_sha256": operation_manifest_sha,
            "source_binding_manifest_sha256": binding_manifest_sha,
            "source_run_outcome_sha256": "e" * 64,
            "files": [
                binding("filesystem-operation-graph.json", projection_bytes),
                binding("projection-report.json", projection_report),
            ],
        }
    )
    (filesystem_root / "filesystem-operation-graph.json").write_bytes(
        projection_bytes
    )
    (filesystem_root / "projection-report.json").write_bytes(projection_report)
    (filesystem_root / "manifest.json").write_bytes(filesystem_manifest)
    return structural_root, filesystem_root


def test_sealed_composed_graph_package_is_deterministic(tmp_path: Path) -> None:
    structural_root, filesystem_root = packages(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"

    result = materialize_pilot_job_graph_v02(
        structural_root, filesystem_root, first
    )
    materialize_pilot_job_graph_v02(structural_root, filesystem_root, second)

    assert result.structural_vertex_count == 1
    assert result.structural_relationship_count == 0
    assert result.filesystem_resource_count == 1
    assert result.filesystem_operation_count == 1
    assert result.process_endpoint_binding_count == 1
    for name in (
        "pilot-job-graph-v02.json",
        "pilot-job-graph-v02-build-report.json",
        "pilot-job-graph-v02-build-manifest.json",
    ):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    graph = decode_pilot_job_graph_v02(
        (first / "pilot-job-graph-v02.json").read_bytes()
    )
    report = json.loads(
        (first / "pilot-job-graph-v02-build-report.json").read_bytes()
    )
    assert graph.run_id == report["run_id"]
    assert report["disposition"] == "complete"
    assert report["counts"]["accounting_entries"] == 4
    assert len(report["entries"]) == 4
    assert (
        first / "pilot-job-graph-v02-build-manifest.json"
    ).stat().st_mode & 0o777 == 0o400
    assert sha(
        (first / "pilot-job-graph-v02-build-manifest.json").read_bytes()
    ) == result.manifest_sha256


def test_tampered_structural_graph_is_rejected(tmp_path: Path) -> None:
    structural_root, filesystem_root = packages(tmp_path)
    with (structural_root / "pilot-job-graph.json").open("ab") as stream:
        stream.write(b"\n")

    with pytest.raises(PilotJobGraphV02RunError, match="disagrees"):
        materialize_pilot_job_graph_v02(
            structural_root, filesystem_root, tmp_path / "output"
        )


def test_incomplete_structural_build_accounting_is_rejected(tmp_path: Path) -> None:
    structural_root, filesystem_root = packages(tmp_path)
    report_path = structural_root / "pilot-job-graph-build-report.json"
    report = json.loads(report_path.read_bytes())
    report["entries"] = []
    report_bytes = canonical(report)
    report_path.write_bytes(report_bytes)
    manifest_path = structural_root / "pilot-job-graph-build-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for item in manifest["artifacts"]:
        if item["name"] == "pilot-job-graph-build-report.json":
            item.update(binding("pilot-job-graph-build-report.json", report_bytes))
    manifest_path.write_bytes(canonical(manifest))

    with pytest.raises(PilotJobGraphV02RunError, match="cannot be composed"):
        materialize_pilot_job_graph_v02(
            structural_root, filesystem_root, tmp_path / "output"
        )


def test_cross_layer_filesystem_digest_disagreement_is_rejected(
    tmp_path: Path,
) -> None:
    structural_root, filesystem_root = packages(tmp_path)
    report_path = filesystem_root / "projection-report.json"
    report = json.loads(report_path.read_bytes())
    report["source_binding_manifest_sha256"] = "f" * 64
    report_bytes = canonical(report)
    report_path.write_bytes(report_bytes)
    manifest_path = filesystem_root / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for item in manifest["files"]:
        if item["name"] == "projection-report.json":
            item.update(binding("projection-report.json", report_bytes))
    manifest_path.write_bytes(canonical(manifest))

    with pytest.raises(PilotJobGraphV02RunError, match="cannot be composed"):
        materialize_pilot_job_graph_v02(
            structural_root, filesystem_root, tmp_path / "output"
        )


def test_destination_is_never_replaced_and_cli_is_bounded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    structural_root, filesystem_root = packages(tmp_path)
    destination = tmp_path / "output"

    assert main([str(structural_root), str(filesystem_root), str(destination)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"output={destination}",
        "structural_vertices=1",
        "structural_relationships=0",
        "filesystem_resources=1",
        "filesystem_operations=1",
        "process_endpoint_bindings=1",
        "manifest_sha256="
        + sha((destination / "pilot-job-graph-v02-build-manifest.json").read_bytes()),
    ]
    marker = destination / "pilot-job-graph-v02.json"
    original = marker.read_bytes()
    with pytest.raises(FileExistsError):
        materialize_pilot_job_graph_v02(
            structural_root, filesystem_root, destination
        )
    assert marker.read_bytes() == original
