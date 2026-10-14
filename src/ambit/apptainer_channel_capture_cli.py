"""CLI for production Apptainer evidence migration and independent replay."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .apptainer_channel_capture_run import (
    materialize_apptainer_channel_capture,
    verify_apptainer_channel_capture,
)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="ambit-apptainer-channel-capture-v01")
    commands = value.add_subparsers(dest="command", required=True)
    materialize = commands.add_parser(
        "materialize",
        help="replay qualified historical evidence into a generic channel package",
    )
    materialize.add_argument("invocation_directory", type=Path)
    materialize.add_argument("process_projection", type=Path)
    materialize.add_argument("destination", type=Path)
    verify = commands.add_parser(
        "verify", help="independently re-hash and replay a generic channel package"
    )
    verify.add_argument("directory", type=Path)
    return value


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    if arguments.command == "materialize":
        result = materialize_apptainer_channel_capture(
            invocation_directory=arguments.invocation_directory,
            process_projection_path=arguments.process_projection,
            destination=arguments.destination,
        )
    else:
        result = verify_apptainer_channel_capture(arguments.directory)
    print(f"output={result.directory}")
    print(f"run_id={result.observation.run_id}")
    print(f"invocation_identity={result.observation.invocation_identity}")
    print(f"worker_binding={result.observation.worker_binding.value}")
    print(f"manifest_sha256={result.manifest_sha256}")
    print("verification=pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
