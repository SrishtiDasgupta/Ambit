"""CLI for source-bound network graph projection."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_operation_graph_run import (
    NetworkOperationGraphRunError,
    materialize_network_operation_graph,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-project-network-graph-v01")
    parser.add_argument("operation_package_directory", type=Path)
    parser.add_argument("binding_package_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_network_operation_graph(
            arguments.operation_package_directory,
            arguments.binding_package_directory,
            arguments.output_directory,
        )
    except (
        NetworkOperationGraphRunError,
        FileExistsError,
        FileNotFoundError,
    ) as exc:
        print(f"ambit-project-network-graph-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"operation_assertions={result.operation_assertion_count}")
    print(f"resource_vertices={result.resource_vertex_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
