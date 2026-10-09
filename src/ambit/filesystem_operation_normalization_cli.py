"""CLI for source-bound filesystem open normalization."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .filesystem_operation_normalization_run import (
    FilesystemOperationNormalizationRunError,
    materialize_filesystem_operation_normalization,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-normalize-filesystem-open-v01")
    parser.add_argument("source_run_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_filesystem_operation_normalization(
            arguments.source_run_directory,
            arguments.output_directory,
        )
    except (
        FilesystemOperationNormalizationRunError,
        FileExistsError,
        FileNotFoundError,
    ) as exc:
        print(f"ambit-normalize-filesystem-open-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"operations={result.operation_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    print("disposition=normalized")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
