"""CLI for the first deterministic pilot graph and build report."""

from __future__ import annotations

import argparse
from pathlib import Path

from .pilot_job_graph_build import (
    PilotGraphBuildDisposition,
)
from .pilot_job_graph_run import build_pilot_job_graph_directory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-pilot-job-graph-v01")
    parser.add_argument("graph_input_path", type=Path)
    parser.add_argument("output_directory", type=Path)
    arguments = parser.parse_args(argv)
    result = build_pilot_job_graph_directory(
        arguments.graph_input_path, arguments.output_directory
    )
    graph, report = result.build.graph, result.build.report
    print(f"output={result.output_directory}")
    print(f"vertices={len(graph.vertices)}")
    print(f"relationships={len(graph.relationships)}")
    print(
        "included-assertions="
        f"{sum(x.disposition is PilotGraphBuildDisposition.INCLUDED for x in report.entries)}"
    )
    print(
        "deferred-identities="
        f"{sum(x.disposition is PilotGraphBuildDisposition.DEFERRED for x in report.entries)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
