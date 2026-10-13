"""CLI for read-only production network qualification verification."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_channel_qualification_verifier import (
    NetworkChannelQualificationVerificationError,
    verify_network_channel_qualification,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-network-channel-v01")
    parser.add_argument("directory", type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = verify_network_channel_qualification(arguments.directory)
    except (NetworkChannelQualificationVerificationError, OSError, ValueError) as exc:
        print(f"ambit-verify-network-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(f"run_id={result.run_id}")
    print("verification=pass")
    print(f"events={result.event_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
