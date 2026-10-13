"""CLI for source-bound network operation normalization."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_operation_normalization_run import (
    NetworkOperationNormalizationRunError,
    materialize_network_operation_normalization,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-normalize-network-v01")
    parser.add_argument("source_stream", type=Path)
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--source-sha256", required=True)
    arguments = parser.parse_args(argv)
    try:
        result = materialize_network_operation_normalization(
            arguments.source_stream,
            arguments.output_directory,
            run_id=arguments.run_id,
            source_sha256=arguments.source_sha256,
        )
    except (NetworkOperationNormalizationRunError, FileExistsError, FileNotFoundError) as exc:
        print(f"ambit-normalize-network-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"operations={result.operation_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
