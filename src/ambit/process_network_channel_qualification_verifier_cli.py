"""CLI for independent process/network co-collection verification."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .process_network_channel_qualification_verifier import (
    ProcessNetworkChannelQualificationVerificationError,
    verify_process_network_channel_qualification,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-process-network-v01")
    parser.add_argument("root", type=Path)
    parser.add_argument("run_id")
    arguments = parser.parse_args(argv)
    try:
        result = verify_process_network_channel_qualification(
            arguments.root, arguments.run_id
        )
    except (OSError, ValueError, ProcessNetworkChannelQualificationVerificationError) as exc:
        print(f"ambit-verify-process-network-v01: {exc}", file=sys.stderr)
        return 65
    print(f"run_id={result.run_id}")
    print("verification=pass")
    print(f"process_events={result.process_events}")
    print(f"network_events={result.network_events}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
