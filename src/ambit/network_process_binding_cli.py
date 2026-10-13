"""CLI for source-bound network-to-process binding."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_process_binding_run import (
    NetworkProcessBindingRunError,
    materialize_network_process_bindings,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-bind-network-process-v01")
    parser.add_argument("operation_package_directory", type=Path)
    parser.add_argument("process_derivation_directory", type=Path)
    parser.add_argument("source_process_stream", type=Path)
    parser.add_argument("output_directory", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_network_process_bindings(
            arguments.operation_package_directory,
            arguments.process_derivation_directory,
            arguments.source_process_stream,
            arguments.output_directory,
        )
    except (
        NetworkProcessBindingRunError,
        FileExistsError,
        FileNotFoundError,
    ) as exc:
        print(f"ambit-bind-network-process-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"operations={result.operation_count}")
    print(f"confirmed_processes={result.confirmed_process_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
