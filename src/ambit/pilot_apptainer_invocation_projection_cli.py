"""Command-line entry point for source-bound Apptainer invocation projection."""

from __future__ import annotations

import argparse
from pathlib import Path

from .pilot_apptainer_invocation_projection_run import (
    build_pilot_apptainer_invocation_projection_from_directories,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "join one sealed invocation directory to one task/process projection"
        )
    )
    parser.add_argument("invocation_directory", type=Path)
    parser.add_argument("identity_directory", type=Path)
    parser.add_argument("output_path", type=Path)
    arguments = parser.parse_args()
    result = build_pilot_apptainer_invocation_projection_from_directories(
        arguments.invocation_directory,
        arguments.identity_directory,
        arguments.output_path,
    )
    value = result.projection
    print(f"output={result.output_path}")
    print(f"invocation={value.invocation_identity}")
    print(f"process={value.worker_process_vertex_id}")
    print(f"worker_exec_sequence={value.worker_exec_sequence}")
    print(f"binding={value.binding_status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
