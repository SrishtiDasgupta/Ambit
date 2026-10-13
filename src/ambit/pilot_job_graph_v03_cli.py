"""CLI for source-bound pilot job graph v0.3 composition."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .pilot_job_graph_v03_run import materialize_pilot_job_graph_v03


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-compose-pilot-job-graph-v03",
        description=(
            "verify structural, filesystem, and network graph packages and "
            "publish one completely accounted pilot graph"
        ),
    )
    parser.add_argument("structural_graph_directory", type=Path)
    parser.add_argument("filesystem_projection_directory", type=Path)
    parser.add_argument("network_projection_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    result = materialize_pilot_job_graph_v03(
        arguments.structural_graph_directory,
        arguments.filesystem_projection_directory,
        arguments.network_projection_directory,
        arguments.output_directory,
    )
    print(f"output={result.output_directory}")
    print(f"structural_vertices={result.structural_vertex_count}")
    print(f"structural_relationships={result.structural_relationship_count}")
    print(f"filesystem_resources={result.filesystem_resource_count}")
    print(f"filesystem_operations={result.filesystem_operation_count}")
    print(f"network_resources={result.network_resource_count}")
    print(f"network_operations={result.network_operation_count}")
    print(f"process_endpoint_bindings={result.process_endpoint_binding_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
