from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.filesystem_operation_graph import project_filesystem_operation_graph
from src.ambit.pilot_job_graph_build import (
    PILOT_JOB_GRAPH_BUILDER_V01,
    PilotJobGraph,
)
from src.ambit.pilot_job_graph_input import (
    PilotGraphArtifactSupport,
    PilotGraphVertexType,
    _vertex,
)
from src.ambit.pilot_job_graph_v02 import (
    PilotJobGraphV02Error,
    compose_pilot_job_graph_v02,
)
from src.ambit.storage.json_filesystem_operation_graph import (
    encode_filesystem_operation_graph_projection,
)
from src.ambit.storage.json_filesystem_process_bindings import (
    encode_filesystem_process_binding_set,
)
from src.ambit.storage.json_pilot_job_graph import encode_pilot_job_graph
from src.ambit.storage.json_pilot_job_graph_v02 import (
    PilotJobGraphV02DecodeError,
    decode_pilot_job_graph_v02,
    encode_pilot_job_graph_v02,
    read_pilot_job_graph_v02,
    write_pilot_job_graph_v02,
)
from tests.ambit.test_filesystem_process_binding import PROCESS_ID, bind, operations
from tests.ambit.test_filesystem_operation_normalizer import RUN_ID


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def components():
    support = PilotGraphArtifactSupport("projection.json", "a" * 64, "/process/0")
    process = _vertex(PilotGraphVertexType.PROCESS, PROCESS_ID, (support,))
    structural = PilotJobGraph(
        RUN_ID,
        "white-lion",
        1,
        "1.0",
        "white-lion-node1",
        PILOT_JOB_GRAPH_BUILDER_V01,
        "b" * 64,
        (process,),
        (),
    )
    operation_stream = operations()
    binding_set = bind(operation_stream, ())
    projection = project_filesystem_operation_graph(
        operations=operation_stream,
        bindings=binding_set,
        source_binding_set_sha256=sha(
            encode_filesystem_process_binding_set(binding_set)
        ),
    )
    return structural, projection


def test_composition_resolves_every_filesystem_process_to_structural_vertex() -> None:
    structural, projection = components()
    result = compose_pilot_job_graph_v02(
        structural_graph=structural,
        filesystem_projection=projection,
        source_structural_graph_sha256=sha(encode_pilot_job_graph(structural)),
        source_filesystem_projection_sha256=sha(
            encode_filesystem_operation_graph_projection(projection)
        ),
    )

    assert result.run_id == RUN_ID
    assert len(result.process_endpoint_bindings) == 1
    mapping = result.process_endpoint_bindings[0]
    assert mapping.projected_process_vertex_id == PROCESS_ID
    assert mapping.structural_process_vertex_id == structural.vertices[0].vertex_id
    assert result.filesystem_projection.assertions[0].task_vertex_id is not None


def test_composition_rejects_missing_structural_process() -> None:
    structural, projection = components()
    structural = PilotJobGraph(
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

    with pytest.raises(PilotJobGraphV02Error, match="absent"):
        compose_pilot_job_graph_v02(
            structural_graph=structural,
            filesystem_projection=projection,
            source_structural_graph_sha256="c" * 64,
            source_filesystem_projection_sha256="d" * 64,
        )


def test_composed_graph_storage_is_canonical_and_write_once(tmp_path: Path) -> None:
    structural, projection = components()
    result = compose_pilot_job_graph_v02(
        structural_graph=structural,
        filesystem_projection=projection,
        source_structural_graph_sha256=sha(encode_pilot_job_graph(structural)),
        source_filesystem_projection_sha256=sha(
            encode_filesystem_operation_graph_projection(projection)
        ),
    )
    payload = encode_pilot_job_graph_v02(result)
    destination = tmp_path / "pilot-job-graph-v02.json"

    assert decode_pilot_job_graph_v02(payload) == result
    write_pilot_job_graph_v02(destination, result)
    assert read_pilot_job_graph_v02(destination) == result
    with pytest.raises(FileExistsError):
        write_pilot_job_graph_v02(destination, result)
    noncanonical = (json.dumps(json.loads(payload), indent=2) + "\n").encode()
    with pytest.raises(PilotJobGraphV02DecodeError, match="not canonical"):
        decode_pilot_job_graph_v02(noncanonical)
