"""CLI for portable verification of preserved production-network evidence."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_channel_preservation import (
    NetworkChannelPreservationError,
    verify_network_channel_preservation,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-network-preservation-v01")
    parser.add_argument("root", type=Path)
    parser.add_argument("kind", choices=("clean", "lifecycle"))
    parser.add_argument("run_id")
    arguments = parser.parse_args(argv)
    try:
        result = verify_network_channel_preservation(
            arguments.root, arguments.kind, arguments.run_id
        )
    except (NetworkChannelPreservationError, OSError, ValueError) as exc:
        print(f"ambit-verify-network-preservation-v01: {exc}", file=sys.stderr)
        return 65
    print(f"run_id={result.run_id}")
    print(f"kind={result.kind}")
    print(f"node={result.node_name}")
    print(f"archived_files={result.archived_files}")
    print("verification=pass")
    print(f"archive_sha256={result.archive_sha256}")
    print(f"manifest_sha256={result.preservation_manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
