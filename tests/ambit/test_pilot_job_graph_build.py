from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from src.ambit.pilot_job_graph_build import (
    PILOT_JOB_GRAPH_BUILDER_V01,
    PilotGraphBuildDisposition,
    PilotGraphBuildSourceKind,
    PilotJobGraphBuildError,
    build_pilot_job_graph,
    validate_pilot_job_graph_build,
)
from src.ambit.storage.json_pilot_job_graph import (
    decode_pilot_job_graph,
    decode_pilot_job_graph_build_report,
    encode_pilot_job_graph,
    encode_pilot_job_graph_build_report,
)
from tests.ambit.test_pilot_job_graph_input import _build


def test_every_input_assertion_receives_exactly_one_build_disposition() -> None:
    graph_input = _build()
    result = build_pilot_job_graph(graph_input)

    assert result.graph.run_id == graph_input.run_id
    assert result.graph.graph_builder == PILOT_JOB_GRAPH_BUILDER_V01
    assert result.graph.vertices == graph_input.vertices
    assert result.graph.relationships == graph_input.relationships
    assert len(result.report.entries) == (
        len(graph_input.vertices)
        + len(graph_input.relationships)
        + len(graph_input.deferred)
    )
    by_kind = {
        kind: [item for item in result.report.entries if item.source_kind is kind]
        for kind in PilotGraphBuildSourceKind
    }
    assert len(by_kind[PilotGraphBuildSourceKind.VERTEX_ASSERTION]) == 8
    assert len(by_kind[PilotGraphBuildSourceKind.RELATIONSHIP_ASSERTION]) == 10
    assert len(by_kind[PilotGraphBuildSourceKind.DEFERRED_IDENTITY]) == 3
    assert all(
        item.disposition is PilotGraphBuildDisposition.INCLUDED
        for kind in (
            PilotGraphBuildSourceKind.VERTEX_ASSERTION,
            PilotGraphBuildSourceKind.RELATIONSHIP_ASSERTION,
        )
        for item in by_kind[kind]
    )
    assert all(
        item.disposition is PilotGraphBuildDisposition.DEFERRED
        for item in by_kind[PilotGraphBuildSourceKind.DEFERRED_IDENTITY]
    )
    validate_pilot_job_graph_build(
        graph_input=graph_input,
        graph=result.graph,
        report=result.report,
        actual_graph_sha256=hashlib.sha256(
            encode_pilot_job_graph(result.graph)
        ).hexdigest(),
    )


def test_graph_and_report_are_canonical_and_input_order_independent() -> None:
    graph_input = _build()
    reordered = replace(
        graph_input,
        vertices=tuple(reversed(graph_input.vertices)),
        relationships=tuple(reversed(graph_input.relationships)),
        deferred=tuple(reversed(graph_input.deferred)),
    )

    first = build_pilot_job_graph(graph_input)
    second = build_pilot_job_graph(reordered)

    assert encode_pilot_job_graph(first.graph) == encode_pilot_job_graph(second.graph)
    assert encode_pilot_job_graph_build_report(first.report) == (
        encode_pilot_job_graph_build_report(second.report)
    )
    assert decode_pilot_job_graph(encode_pilot_job_graph(first.graph)) == first.graph
    assert decode_pilot_job_graph_build_report(
        encode_pilot_job_graph_build_report(first.report)
    ) == first.report


def test_missing_duplicate_or_false_build_accounting_fails_closed() -> None:
    graph_input = _build()
    result = build_pilot_job_graph(graph_input)
    graph_sha = hashlib.sha256(encode_pilot_job_graph(result.graph)).hexdigest()

    with pytest.raises(PilotJobGraphBuildError, match="complete"):
        validate_pilot_job_graph_build(
            graph_input=graph_input,
            graph=result.graph,
            report=replace(result.report, entries=result.report.entries[:-1]),
            actual_graph_sha256=graph_sha,
        )
    with pytest.raises(PilotJobGraphBuildError, match="duplicate"):
        replace(
            result.report,
            entries=(*result.report.entries, result.report.entries[0]),
        )
    included = next(
        item
        for item in result.report.entries
        if item.source_kind is PilotGraphBuildSourceKind.VERTEX_ASSERTION
    )
    false_entry = replace(included, graph_identity="pilot-vertex-sha256:" + "f" * 64)
    entries = tuple(
        false_entry if item == included else item for item in result.report.entries
    )
    with pytest.raises(PilotJobGraphBuildError, match="identity"):
        validate_pilot_job_graph_build(
            graph_input=graph_input,
            graph=result.graph,
            report=replace(result.report, entries=entries),
            actual_graph_sha256=graph_sha,
        )


def test_graph_schema_has_no_container_executable_agent_or_authority_fields() -> None:
    payload = encode_pilot_job_graph(build_pilot_job_graph(_build()).graph)
    assert b"container" not in payload
    assert b"executable" not in payload
    assert b"agent" not in payload
    assert b"authority" not in payload
