"""Command-line entry point for source-bound filesystem graph projection."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .filesystem_operation_graph_run import (
    FilesystemOperationGraphRunError,
    materialize_filesystem_operation_graph,
)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-project-filesystem-graph-v01",
        description="materialize one source-bound filesystem graph-input package",
    )
    result.add_argument("operation_package", type=Path)
    result.add_argument("binding_package", type=Path)
    result.add_argument("output_directory", type=Path)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        result = materialize_filesystem_operation_graph(
            arguments.operation_package,
            arguments.binding_package,
            arguments.output_directory,
        )
    except (FilesystemOperationGraphRunError, FileExistsError, FileNotFoundError) as exc:
        print(f"ambit-project-filesystem-graph-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"operation_assertions={result.operation_assertion_count}")
    print(f"resource_vertices={result.resource_vertex_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
