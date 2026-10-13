"""Canonical JSON storage for composed pilot job graph v0.3."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ..pilot_job_graph_v02 import PilotProcessGraphEndpointBinding
from ..pilot_job_graph_v03 import (
    PILOT_JOB_GRAPH_SCHEMA_V03,
    PilotJobGraphV03,
    PilotJobGraphV03Error,
)
from ..schemas.run_artifacts import VersionedReference
from .json_filesystem_operation_graph import (
    decode_filesystem_operation_graph_projection,
    encode_filesystem_operation_graph_projection,
)
from .json_network_operation_graph import (
    decode_network_operation_graph_projection,
    encode_network_operation_graph_projection,
)
from .json_pilot_job_graph import decode_pilot_job_graph, encode_pilot_job_graph


class PilotJobGraphV03DecodeError(ValueError):
    """Raised when a composed v0.3 graph is invalid or noncanonical."""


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


def encode_pilot_job_graph_v03(value: PilotJobGraphV03) -> bytes:
    if not isinstance(value, PilotJobGraphV03):
        raise TypeError("value must be PilotJobGraphV03")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "graph_composer": {
                "identifier": value.graph_composer.identifier,
                "version": value.graph_composer.version,
            },
            "source_structural_graph_sha256": value.source_structural_graph_sha256,
            "source_filesystem_projection_sha256": (
                value.source_filesystem_projection_sha256
            ),
            "source_network_projection_sha256": (
                value.source_network_projection_sha256
            ),
            "structural_graph": json.loads(encode_pilot_job_graph(value.structural_graph)),
            "filesystem_projection": json.loads(
                encode_filesystem_operation_graph_projection(
                    value.filesystem_projection
                )
            ),
            "network_projection": json.loads(
                encode_network_operation_graph_projection(value.network_projection)
            ),
            "process_endpoint_bindings": [
                {
                    "projected_process_vertex_id": item.projected_process_vertex_id,
                    "structural_process_vertex_id": item.structural_process_vertex_id,
                }
                for item in value.process_endpoint_bindings
            ],
        }
    )


def decode_pilot_job_graph_v03(payload: bytes) -> PilotJobGraphV03:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = json.loads(payload)
        expected = {
            "schema_version",
            "run_id",
            "graph_composer",
            "source_structural_graph_sha256",
            "source_filesystem_projection_sha256",
            "source_network_projection_sha256",
            "structural_graph",
            "filesystem_projection",
            "network_projection",
            "process_endpoint_bindings",
        }
        if (
            not isinstance(root, dict)
            or set(root) != expected
            or root["schema_version"] != PILOT_JOB_GRAPH_SCHEMA_V03
        ):
            raise ValueError("root")
        composer = root["graph_composer"]
        if not isinstance(composer, dict) or set(composer) != {
            "identifier",
            "version",
        }:
            raise ValueError("composer")
        mapping_data = root["process_endpoint_bindings"]
        if not isinstance(mapping_data, list):
            raise ValueError("mappings")
        mappings = []
        for item in mapping_data:
            if not isinstance(item, dict) or set(item) != {
                "projected_process_vertex_id",
                "structural_process_vertex_id",
            }:
                raise ValueError("mapping")
            mappings.append(PilotProcessGraphEndpointBinding(**item))
        result = PilotJobGraphV03(
            run_id=root["run_id"],
            graph_composer=VersionedReference(
                composer["identifier"], composer["version"]
            ),
            source_structural_graph_sha256=root[
                "source_structural_graph_sha256"
            ],
            source_filesystem_projection_sha256=root[
                "source_filesystem_projection_sha256"
            ],
            source_network_projection_sha256=root[
                "source_network_projection_sha256"
            ],
            structural_graph=decode_pilot_job_graph(
                _canonical(root["structural_graph"])
            ),
            filesystem_projection=decode_filesystem_operation_graph_projection(
                _canonical(root["filesystem_projection"])
            ),
            network_projection=decode_network_operation_graph_projection(
                _canonical(root["network_projection"])
            ),
            process_endpoint_bindings=tuple(mappings),
            schema_version=root["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        PilotJobGraphV03Error,
    ) as exc:
        raise PilotJobGraphV03DecodeError("pilot job graph v0.3 is invalid") from exc
    if encode_pilot_job_graph_v03(result) != payload:
        raise PilotJobGraphV03DecodeError("pilot job graph v0.3 is not canonical")
    return result


def write_pilot_job_graph_v03(path: Path, value: PilotJobGraphV03) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_pilot_job_graph_v03(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_pilot_job_graph_v03(path: Path) -> PilotJobGraphV03:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise PilotJobGraphV03DecodeError("composed graph must be a regular file")
    try:
        return decode_pilot_job_graph_v03(source.read_bytes())
    except OSError as exc:
        raise PilotJobGraphV03DecodeError("cannot read composed graph") from exc
