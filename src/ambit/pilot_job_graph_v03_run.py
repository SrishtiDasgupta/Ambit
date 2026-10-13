"""Source-bound publication of structural, filesystem, and network graph v0.3."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .pilot_job_graph_build import (
    PilotGraphBuildDisposition,
    PilotGraphBuildSourceKind,
)
from .pilot_job_graph_v03 import compose_pilot_job_graph_v03
from .storage.json_filesystem_operation_graph import (
    decode_filesystem_operation_graph_projection,
)
from .storage.json_network_operation_graph import (
    decode_network_operation_graph_projection,
)
from .storage.json_pilot_job_graph import (
    decode_pilot_job_graph,
    decode_pilot_job_graph_build_report,
)
from .storage.json_pilot_job_graph_v03 import encode_pilot_job_graph_v03


PILOT_JOB_GRAPH_V03_BUILD_REPORT_SCHEMA = (
    "ambit.pilot-job-graph-v0.3-build-report/v0.1"
)
PILOT_JOB_GRAPH_V03_BUILD_MANIFEST_SCHEMA = (
    "ambit.pilot-job-graph-v0.3-build-manifest/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_FILE_BYTES = 268_435_456


class PilotJobGraphV03RunError(RuntimeError):
    """Raised when sealed graph inputs cannot support a v0.3 package."""


@dataclass(frozen=True)
class PilotJobGraphV03Run:
    output_directory: Path
    structural_vertex_count: int
    structural_relationship_count: int
    filesystem_resource_count: int
    filesystem_operation_count: int
    network_resource_count: int
    network_operation_count: int
    process_endpoint_binding_count: int
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _real_directory_chain(path: Path, label: str) -> None:
    current = path
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise PilotJobGraphV03RunError(f"{label} is unavailable") from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise PilotJobGraphV03RunError(f"{label} contains an unsafe directory")
        if current.parent == current:
            return
        current = current.parent


def _read(path: Path, label: str) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAXIMUM_FILE_BYTES
        ):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise PilotJobGraphV03RunError(f"cannot read {label}") from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotJobGraphV03RunError(f"{label} changed while reading")
    return payload


def _mapping(payload: bytes, label: str) -> dict[str, object]:
    try:
        result = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotJobGraphV03RunError(f"{label} is not JSON") from exc
    if not isinstance(result, dict) or _canonical(result) != payload:
        raise PilotJobGraphV03RunError(f"{label} is not canonical JSON")
    return result


def _bindings(
    value: object, label: str, expected: set[str]
) -> dict[str, tuple[str, int]]:
    if not isinstance(value, list):
        raise PilotJobGraphV03RunError(f"{label} files are invalid")
    result: dict[str, tuple[str, int]] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {
            "name",
            "sha256",
            "size_bytes",
        }:
            raise PilotJobGraphV03RunError(f"{label} binding is invalid")
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if (
            not isinstance(name, str)
            or not name
            or "/" in name
            or name in result
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 1
        ):
            raise PilotJobGraphV03RunError(f"{label} binding is invalid")
        result[name] = (digest, size)
    if set(result) != expected:
        raise PilotJobGraphV03RunError(f"{label} file set is incomplete")
    return result


def _bound(
    root: Path,
    bindings: dict[str, tuple[str, int]],
    name: str,
    label: str,
) -> bytes:
    payload = _read(root / name, f"{label} {name}")
    digest, size = bindings[name]
    if _sha256(payload) != digest or len(payload) != size:
        raise PilotJobGraphV03RunError(f"{label} {name} disagrees")
    return payload


def _publish(path: Path, payload: bytes, mode: int) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _structural_accounting_is_complete(graph: object, report: object) -> bool:
    expected = {
        (
            PilotGraphBuildSourceKind.VERTEX_ASSERTION,
            item.vertex_id,
            PilotGraphBuildDisposition.INCLUDED,
            item.vertex_id,
        )
        for item in graph.vertices
    } | {
        (
            PilotGraphBuildSourceKind.RELATIONSHIP_ASSERTION,
            item.relationship_id,
            PilotGraphBuildDisposition.INCLUDED,
            item.relationship_id,
        )
        for item in graph.relationships
    }
    observed = {
        (item.source_kind, item.source_identity, item.disposition, item.graph_identity)
        for item in report.entries
        if item.source_kind
        in (
            PilotGraphBuildSourceKind.VERTEX_ASSERTION,
            PilotGraphBuildSourceKind.RELATIONSHIP_ASSERTION,
        )
    }
    return observed == expected


def _projection_report_agrees(
    report: dict[str, object],
    *,
    schema: str,
    manifest: dict[str, object],
    projection: object,
    projection_bytes: bytes,
) -> bool:
    return (
        report.get("schema_version") == schema
        and report.get("projection_sha256") == _sha256(projection_bytes)
        and report.get("run_id") == projection.run_id
        and report.get("run_id") == manifest.get("run_id")
        and report.get("operation_assertion_count") == len(projection.assertions)
        and report.get("resource_vertex_count") == len(projection.resources)
        and report.get("source_operation_manifest_sha256")
        == manifest.get("source_operation_manifest_sha256")
        and report.get("source_binding_manifest_sha256")
        == manifest.get("source_binding_manifest_sha256")
        and report.get("disposition") == "projected"
        and report.get("failures") == []
    )


def _accounting(graph: object) -> list[dict[str, str]]:
    entries = [
        {
            "source_kind": "structural-vertex",
            "source_identity": item.vertex_id,
            "graph_identity": item.vertex_id,
            "disposition": "included",
        }
        for item in graph.structural_graph.vertices
    ]
    entries.extend(
        {
            "source_kind": "structural-relationship",
            "source_identity": item.relationship_id,
            "graph_identity": item.relationship_id,
            "disposition": "included",
        }
        for item in graph.structural_graph.relationships
    )
    for channel, projection in (
        ("filesystem", graph.filesystem_projection),
        ("network", graph.network_projection),
    ):
        entries.extend(
            {
                "source_kind": f"{channel}-resource",
                "source_identity": item.vertex_id,
                "graph_identity": item.vertex_id,
                "disposition": "included",
            }
            for item in projection.resources
        )
        entries.extend(
            {
                "source_kind": f"{channel}-operation-assertion",
                "source_identity": item.assertion_id,
                "graph_identity": item.assertion_id,
                "disposition": "included",
            }
            for item in projection.assertions
        )
    entries.extend(
        {
            "source_kind": "process-endpoint-binding",
            "source_identity": item.projected_process_vertex_id,
            "graph_identity": item.structural_process_vertex_id,
            "disposition": "included",
        }
        for item in graph.process_endpoint_bindings
    )
    return sorted(entries, key=lambda item: (item["source_kind"], item["source_identity"]))


def materialize_pilot_job_graph_v03(
    structural_graph_directory: Path,
    filesystem_projection_directory: Path,
    network_projection_directory: Path,
    output_directory: Path,
) -> PilotJobGraphV03Run:
    """Verify three graph packages and atomically publish graph v0.3."""

    structural_root = Path(structural_graph_directory)
    filesystem_root = Path(filesystem_projection_directory)
    network_root = Path(network_projection_directory)
    destination = Path(output_directory)
    for path in (structural_root, filesystem_root, network_root, destination):
        if not path.is_absolute():
            raise PilotJobGraphV03RunError("all paths must be absolute")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    _real_directory_chain(structural_root, "structural graph package")
    _real_directory_chain(filesystem_root, "filesystem projection package")
    _real_directory_chain(network_root, "network projection package")
    _real_directory_chain(destination.parent, "output parent")

    structural_manifest_bytes = _read(
        structural_root / "pilot-job-graph-build-manifest.json",
        "structural graph manifest",
    )
    structural_manifest = _mapping(
        structural_manifest_bytes, "structural graph manifest"
    )
    if (
        structural_manifest.get("schema_version")
        != "ambit.pilot-job-graph-build-manifest/v0.1"
        or not isinstance(structural_manifest.get("run_id"), str)
        or not structural_manifest.get("run_id")
        or not isinstance(
            structural_manifest.get("source_graph_input_sha256"), str
        )
        or _SHA256.fullmatch(structural_manifest["source_graph_input_sha256"])
        is None
    ):
        raise PilotJobGraphV03RunError("structural graph manifest schema is invalid")
    structural_files = _bindings(
        structural_manifest.get("artifacts"),
        "structural graph manifest",
        {"pilot-job-graph.json", "pilot-job-graph-build-report.json"},
    )
    structural_graph_bytes = _bound(
        structural_root,
        structural_files,
        "pilot-job-graph.json",
        "structural graph manifest",
    )
    structural_report_bytes = _bound(
        structural_root,
        structural_files,
        "pilot-job-graph-build-report.json",
        "structural graph manifest",
    )

    projection_inputs: list[tuple[str, Path, str, str, str]] = [
        (
            "filesystem",
            filesystem_root,
            "ambit.job-graph-filesystem-projection-manifest/v0.1",
            "filesystem-operation-graph.json",
            "filesystem projection",
        ),
        (
            "network",
            network_root,
            "ambit.job-graph-network-projection-manifest/v0.1",
            "network-operation-graph.json",
            "network projection",
        ),
    ]
    verified: dict[str, tuple[bytes, bytes, dict[str, object], bytes, dict[str, object]]] = {}
    for channel, root, manifest_schema, graph_name, label in projection_inputs:
        manifest_bytes = _read(root / "manifest.json", f"{label} manifest")
        manifest = _mapping(manifest_bytes, f"{label} manifest")
        if (
            manifest.get("schema_version") != manifest_schema
            or manifest.get("run_id") != structural_manifest.get("run_id")
        ):
            raise PilotJobGraphV03RunError("graph package run identities disagree")
        files = _bindings(
            manifest.get("files"),
            f"{label} manifest",
            {graph_name, "projection-report.json"},
        )
        projection_bytes = _bound(root, files, graph_name, f"{label} manifest")
        report_bytes = _bound(
            root, files, "projection-report.json", f"{label} manifest"
        )
        report = _mapping(report_bytes, f"{label} report")
        verified[channel] = (
            manifest_bytes,
            projection_bytes,
            manifest,
            report_bytes,
            report,
        )

    try:
        structural_graph = decode_pilot_job_graph(structural_graph_bytes)
        structural_report = decode_pilot_job_graph_build_report(
            structural_report_bytes
        )
        filesystem_projection = decode_filesystem_operation_graph_projection(
            verified["filesystem"][1]
        )
        network_projection = decode_network_operation_graph_projection(
            verified["network"][1]
        )
        if (
            structural_report.job_graph_sha256 != _sha256(structural_graph_bytes)
            or structural_report.run_id != structural_graph.run_id
            or structural_report.run_id != structural_manifest.get("run_id")
            or structural_report.graph_builder != structural_graph.graph_builder
            or structural_report.source_graph_input_sha256
            != structural_graph.source_graph_input_sha256
            or structural_report.source_graph_input_sha256
            != structural_manifest.get("source_graph_input_sha256")
            or not _structural_accounting_is_complete(
                structural_graph, structural_report
            )
            or not _projection_report_agrees(
                verified["filesystem"][4],
                schema="ambit.job-graph-filesystem-projection-report/v0.1",
                manifest=verified["filesystem"][2],
                projection=filesystem_projection,
                projection_bytes=verified["filesystem"][1],
            )
            or not _projection_report_agrees(
                verified["network"][4],
                schema="ambit.job-graph-network-projection-report/v0.1",
                manifest=verified["network"][2],
                projection=network_projection,
                projection_bytes=verified["network"][1],
            )
        ):
            raise ValueError("source build report")
        graph = compose_pilot_job_graph_v03(
            structural_graph=structural_graph,
            filesystem_projection=filesystem_projection,
            network_projection=network_projection,
            source_structural_graph_sha256=_sha256(structural_graph_bytes),
            source_filesystem_projection_sha256=_sha256(verified["filesystem"][1]),
            source_network_projection_sha256=_sha256(verified["network"][1]),
        )
    except ValueError as exc:
        raise PilotJobGraphV03RunError(
            "verified graph sources cannot be composed"
        ) from exc

    graph_bytes = encode_pilot_job_graph_v03(graph)
    accounting = _accounting(graph)
    expected_count = (
        len(graph.structural_graph.vertices)
        + len(graph.structural_graph.relationships)
        + len(graph.filesystem_projection.resources)
        + len(graph.filesystem_projection.assertions)
        + len(graph.network_projection.resources)
        + len(graph.network_projection.assertions)
        + len(graph.process_endpoint_bindings)
    )
    if len(accounting) != expected_count or any(
        item["disposition"] != "included" for item in accounting
    ):
        raise PilotJobGraphV03RunError("composed graph accounting is incomplete")
    source_structural_manifest_sha256 = _sha256(structural_manifest_bytes)
    source_filesystem_manifest_sha256 = _sha256(verified["filesystem"][0])
    source_network_manifest_sha256 = _sha256(verified["network"][0])
    counts = {
        "structural_vertices": len(graph.structural_graph.vertices),
        "structural_relationships": len(graph.structural_graph.relationships),
        "filesystem_resources": len(graph.filesystem_projection.resources),
        "filesystem_operations": len(graph.filesystem_projection.assertions),
        "network_resources": len(graph.network_projection.resources),
        "network_operations": len(graph.network_projection.assertions),
        "process_endpoint_bindings": len(graph.process_endpoint_bindings),
        "accounting_entries": len(accounting),
    }
    report_bytes = _canonical(
        {
            "schema_version": PILOT_JOB_GRAPH_V03_BUILD_REPORT_SCHEMA,
            "run_id": graph.run_id,
            "source_structural_manifest_sha256": source_structural_manifest_sha256,
            "source_filesystem_manifest_sha256": source_filesystem_manifest_sha256,
            "source_network_manifest_sha256": source_network_manifest_sha256,
            "job_graph_sha256": _sha256(graph_bytes),
            "counts": counts,
            "entries": accounting,
            "disposition": "complete",
            "failures": [],
        }
    )
    manifest_bytes = _canonical(
        {
            "schema_version": PILOT_JOB_GRAPH_V03_BUILD_MANIFEST_SCHEMA,
            "run_id": graph.run_id,
            "source_structural_manifest_sha256": source_structural_manifest_sha256,
            "source_filesystem_manifest_sha256": source_filesystem_manifest_sha256,
            "source_network_manifest_sha256": source_network_manifest_sha256,
            "artifacts": [
                {
                    "name": "pilot-job-graph-v03.json",
                    "sha256": _sha256(graph_bytes),
                    "size_bytes": len(graph_bytes),
                },
                {
                    "name": "pilot-job-graph-v03-build-report.json",
                    "sha256": _sha256(report_bytes),
                    "size_bytes": len(report_bytes),
                },
            ],
        }
    )
    partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    partial.mkdir(mode=0o700)
    try:
        _publish(partial / "pilot-job-graph-v03.json", graph_bytes, 0o600)
        _publish(
            partial / "pilot-job-graph-v03-build-report.json", report_bytes, 0o600
        )
        _publish(
            partial / "pilot-job-graph-v03-build-manifest.json",
            manifest_bytes,
            0o400,
        )
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        os.rename(partial, destination)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return PilotJobGraphV03Run(
        destination,
        counts["structural_vertices"],
        counts["structural_relationships"],
        counts["filesystem_resources"],
        counts["filesystem_operations"],
        counts["network_resources"],
        counts["network_operations"],
        counts["process_endpoint_bindings"],
        _sha256(manifest_bytes),
    )
