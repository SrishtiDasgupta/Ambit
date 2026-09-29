from __future__ import annotations

import json
from pathlib import Path

import pytest

import src.ambit.storage as storage
from src.ambit.schemas.graph_build_report import (
    GraphBuildReport,
    GraphRecordDisposition,
    GraphRecordDispositionEntry,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.storage.json_graph_build_report import (
    GraphBuildReportAlreadyExistsError,
    GraphBuildReportDecodeError,
    read_graph_build_report,
    write_graph_build_report,
)


RUN_ID = "6bc9c8d4-87b2-4bd4-b478-3dc89ef4cb92"
RECORD_A = "record-sha256:" + "a" * 64
RECORD_B = "record-sha256:" + "b" * 64
EDGE_A = "edge-sha256:" + "a" * 64
STREAM_SHA = "c" * 64
GRAPH_SHA = "d" * 64


def report() -> GraphBuildReport:
    return GraphBuildReport(
        run_id=RUN_ID,
        graph_builder=VersionedReference("job-graph-builder", "0.1"),
        evidence_policy=VersionedReference("pilot-graph-evidence", "0.1"),
        canonical_record_stream_sha256=STREAM_SHA,
        job_graph_sha256=GRAPH_SHA,
        entries=(
            GraphRecordDispositionEntry(
                record_id=RECORD_B,
                disposition=GraphRecordDisposition.UNRESOLVED,
                graph_edge_id=None,
                reason="object has no canonical identity",
            ),
            GraphRecordDispositionEntry(
                record_id=RECORD_A,
                disposition=GraphRecordDisposition.INCLUDED_CONFIRMED,
                graph_edge_id=EDGE_A,
                reason="accepted platform evidence under pilot policy",
            ),
        ),
    )


def test_report_round_trips_without_type_loss(tmp_path: Path) -> None:
    path = tmp_path / "graph-build-report.json"
    expected = report()

    write_graph_build_report(path, expected)

    actual = read_graph_build_report(path)
    assert actual == expected
    assert all(type(item) is GraphRecordDispositionEntry for item in actual.entries)


def test_encoding_has_exact_shape_and_explicit_null(tmp_path: Path) -> None:
    path = tmp_path / "graph-build-report.json"
    write_graph_build_report(path, report())
    decoded = json.loads(path.read_text(encoding="utf-8"))

    assert set(decoded) == {
        "schema_version",
        "run_id",
        "graph_builder",
        "evidence_policy",
        "canonical_record_stream_sha256",
        "job_graph_sha256",
        "entries",
    }
    assert set(decoded["entries"][0]) == {
        "record_id",
        "disposition",
        "graph_edge_id",
        "reason",
    }
    assert decoded["entries"][1]["graph_edge_id"] is None


def test_json_bytes_are_canonical_and_deterministic(tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"

    write_graph_build_report(first, report())
    write_graph_build_report(second, report())

    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes().endswith(b"\n")
    assert b'": ' not in first.read_bytes()
    assert b', "' not in first.read_bytes()


def test_writer_never_overwrites_existing_report(tmp_path: Path) -> None:
    path = tmp_path / "graph-build-report.json"
    path.write_text("original", encoding="utf-8")

    with pytest.raises(GraphBuildReportAlreadyExistsError):
        write_graph_build_report(path, report())

    assert path.read_text(encoding="utf-8") == "original"


def test_writer_requires_existing_parent(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "graph-build-report.json"

    with pytest.raises(FileNotFoundError):
        write_graph_build_report(path, report())


def rewrite(path: Path, mutate: object) -> None:
    source = path.parent / "source.json"
    write_graph_build_report(source, report())
    data = json.loads(source.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(
        json.dumps(data, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data.update({"extra": 1}), "unexpected fields"),
        (lambda data: data.pop("entries"), "missing fields"),
        (
            lambda data: data["graph_builder"].update({"extra": 1}),
            "unexpected fields",
        ),
        (
            lambda data: data["entries"][0].update({"extra": 1}),
            "unexpected fields",
        ),
        (
            lambda data: data.update(
                {"schema_version": "ambit.graph-build-report/v9"}
            ),
            "schema_version",
        ),
        (
            lambda data: data["entries"][0].update(
                {"disposition": "ignored"}
            ),
            "disposition",
        ),
        (
            lambda data: data["entries"][0].update(
                {"record_id": "record-1"}
            ),
            "record_id",
        ),
    ],
)
def test_reader_rejects_invalid_or_unknown_content(
    tmp_path: Path, mutate: object, message: str
) -> None:
    path = tmp_path / "invalid.json"
    rewrite(path, mutate)

    with pytest.raises(GraphBuildReportDecodeError, match=message):
        read_graph_build_report(path)


def test_reader_rejects_malformed_json_and_nonobject_root(tmp_path: Path) -> None:
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not-json", encoding="utf-8")
    with pytest.raises(GraphBuildReportDecodeError, match="invalid JSON"):
        read_graph_build_report(malformed)

    nonobject = tmp_path / "nonobject.json"
    nonobject.write_text("[]\n", encoding="utf-8")
    with pytest.raises(GraphBuildReportDecodeError, match="root.*object"):
        read_graph_build_report(nonobject)


def test_storage_functions_are_public() -> None:
    expected = {
        "GraphBuildReportAlreadyExistsError",
        "GraphBuildReportDecodeError",
        "read_graph_build_report",
        "write_graph_build_report",
    }

    assert expected <= set(storage.__all__)
    for name in expected:
        assert getattr(storage, name) is not None
