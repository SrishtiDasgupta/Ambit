"""CLI for creating and verifying process-channel preservation metadata."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .process_channel_preservation import (
    ProcessChannelPreservationError,
    verify_process_channel_preservation,
    write_process_campaign_manifest,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-preserve-process-channel-v01")
    subparsers = parser.add_subparsers(dest="command", required=True)
    manifest = subparsers.add_parser("manifest")
    manifest.add_argument("campaign", type=Path)
    manifest.add_argument("destination", type=Path)
    verify = subparsers.add_parser("verify")
    verify.add_argument("root", type=Path)
    verify.add_argument("run_id")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "manifest":
            output = write_process_campaign_manifest(
                arguments.campaign, arguments.destination
            )
            files = len(output.read_text(encoding="ascii").splitlines())
            print(f"manifest={output}")
            print(f"files={files}")
            return 0
        result = verify_process_channel_preservation(
            arguments.root, arguments.run_id
        )
    except (OSError, ValueError, ProcessChannelPreservationError) as exc:
        print(f"ambit-preserve-process-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(f"run_id={result.run_id}")
    print(f"node={result.node_name}")
    print(f"campaign_files={result.campaign_files}")
    print(f"runs={result.runs}")
    print("verification=pass")
    print(f"archive_sha256={result.archive_sha256}")
    print(f"manifest_sha256={result.preservation_manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
