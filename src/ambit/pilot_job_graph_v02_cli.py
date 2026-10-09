"""CLI for sealed pilot job graph v0.2 composition."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pilot_job_graph_v02_run import (
    PilotJobGraphV02RunError,
    materialize_pilot_job_graph_v02,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-compose-pilot-job-graph-v02")
    parser.add_argument("structural_graph_directory", type=Path)
    parser.add_argument("filesystem_projection_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = materialize_pilot_job_graph_v02(
            arguments.structural_graph_directory,
            arguments.filesystem_projection_directory,
            arguments.output_directory,
        )
    except (PilotJobGraphV02RunError, FileExistsError, FileNotFoundError) as exc:
        print(f"ambit-compose-pilot-job-graph-v02: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"structural_vertices={result.structural_vertex_count}")
    print(f"structural_relationships={result.structural_relationship_count}")
    print(f"filesystem_resources={result.filesystem_resource_count}")
    print(f"filesystem_operations={result.filesystem_operation_count}")
    print(f"process_endpoint_bindings={result.process_endpoint_binding_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
