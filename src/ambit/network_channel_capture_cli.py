"""CLI for finalizing one source-bound production network channel capture."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_channel_capture_run import (
    NetworkChannelCaptureRunError,
    materialize_network_channel_capture,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-finalize-network-channel-v01")
    parser.add_argument("native_capture_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = materialize_network_channel_capture(
            arguments.native_capture_directory,
            arguments.output_directory,
        )
    except (
        NetworkChannelCaptureRunError,
        FileExistsError,
        FileNotFoundError,
        PermissionError,
    ) as exc:
        print(f"ambit-finalize-network-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"run_id={result.run_id}")
    print(f"events={result.event_count}")
    print(f"lost_records={result.lost_record_count}")
    print(f"disposition={result.disposition.value}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
