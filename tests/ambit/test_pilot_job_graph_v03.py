from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.network_operation_graph import project_network_operation_graph
from src.ambit.pilot_job_graph_build import PilotJobGraph
from src.ambit.pilot_job_graph_v03 import (
    PilotJobGraphV03Error,
    compose_pilot_job_graph_v03,
)
from src.ambit.storage.json_network_operation_graph import (
    encode_network_operation_graph_projection,
)
from src.ambit.storage.json_network_process_bindings import (
    encode_network_process_binding_set,
)
from src.ambit.storage.json_pilot_job_graph import encode_pilot_job_graph
from src.ambit.storage.json_pilot_job_graph_v03 import (
    PilotJobGraphV03DecodeError,
    decode_pilot_job_graph_v03,
    encode_pilot_job_graph_v03,
    read_pilot_job_graph_v03,
    write_pilot_job_graph_v03,
)
from tests.ambit.test_filesystem_process_binding import PROCESS_ID
from tests.ambit.test_network_process_binding import bind, operations
from tests.ambit.test_pilot_job_graph_v02 import components as v02_components


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def components():
    structural, filesystem_projection = v02_components()
    operation_stream = operations()
    binding_set = bind(operation_stream)
    network_projection = project_network_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256=sha(
            encode_network_process_binding_set(binding_set)
        ),
    )
    return structural, filesystem_projection, network_projection


def test_composition_deduplicates_process_endpoint_across_channels() -> None:
    structural, filesystem_projection, network_projection = components()
    result = compose_pilot_job_graph_v03(
        structural_graph=structural,
        filesystem_projection=filesystem_projection,
        network_projection=network_projection,
        source_structural_graph_sha256=sha(encode_pilot_job_graph(structural)),
        source_filesystem_projection_sha256="c" * 64,
        source_network_projection_sha256="d" * 64,
    )

    assert result.run_id == structural.run_id
    assert len(result.process_endpoint_bindings) == 1
    assert result.process_endpoint_bindings[0].projected_process_vertex_id == PROCESS_ID
    assert len(result.network_projection.assertions) == 1


def test_composition_rejects_network_process_absent_from_structural_graph() -> None:
    structural, filesystem_projection, network_projection = components()
    empty = PilotJobGraph(
        structural.run_id,
        structural.cluster_name,
        structural.job_id,
        structural.step_id,
        structural.node_name,
        structural.graph_builder,
        structural.source_graph_input_sha256,
        (),
        (),
    )
    with pytest.raises(PilotJobGraphV03Error, match="absent"):
        compose_pilot_job_graph_v03(
            structural_graph=empty,
            filesystem_projection=filesystem_projection,
            network_projection=network_projection,
            source_structural_graph_sha256="b" * 64,
            source_filesystem_projection_sha256="c" * 64,
            source_network_projection_sha256="d" * 64,
        )


def test_composed_v03_storage_is_canonical_and_write_once(tmp_path: Path) -> None:
    structural, filesystem_projection, network_projection = components()
    result = compose_pilot_job_graph_v03(
        structural_graph=structural,
        filesystem_projection=filesystem_projection,
        network_projection=network_projection,
        source_structural_graph_sha256="b" * 64,
        source_filesystem_projection_sha256="c" * 64,
        source_network_projection_sha256="d" * 64,
    )
    payload = encode_pilot_job_graph_v03(result)
    destination = tmp_path / "pilot-job-graph-v03.json"
    assert decode_pilot_job_graph_v03(payload) == result
    write_pilot_job_graph_v03(destination, result)
    assert read_pilot_job_graph_v03(destination) == result
    with pytest.raises(FileExistsError):
        write_pilot_job_graph_v03(destination, result)
    noncanonical = (json.dumps(json.loads(payload), indent=2) + "\n").encode()
    with pytest.raises(PilotJobGraphV03DecodeError, match="not canonical"):
        decode_pilot_job_graph_v03(noncanonical)
