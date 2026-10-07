"""Command line entry point for deterministic pilot graph-input construction."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from .pilot_job_graph_input import PilotGraphRelationship, PilotGraphVertexType
from .pilot_job_graph_input_run import build_pilot_job_graph_input_from_directory


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-pilot-job-graph-input-v01",
        description="build an evidence-supported graph input from sealed pilot identity outputs",
    )
    parser.add_argument("source_directory", type=Path)
    parser.add_argument("output_path", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    result = build_pilot_job_graph_input_from_directory(
        arguments.source_directory, arguments.output_path
    )
    graph = result.graph_input
    print(f"output={result.output_path}")
    print(f"vertices={len(graph.vertices)}")
    print(f"relationships={len(graph.relationships)}")
    print(
        "processes="
        f"{sum(x.vertex_type is PilotGraphVertexType.PROCESS for x in graph.vertices)}"
    )
    print(
        "parent-relationships="
        f"{sum(x.relationship is PilotGraphRelationship.PARENT_OF for x in graph.relationships)}"
    )
    print(f"deferred={len(graph.deferred)}")
    print(f"sha256={hashlib.sha256(result.output_path.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
