"""CLI for independent process/network/filesystem qualification replay."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .process_network_filesystem_channel_qualification_verifier import (
    ProcessNetworkFilesystemChannelQualificationVerificationError,
    verify_process_network_filesystem_channel_qualification,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-process-network-filesystem-v01"
    )
    parser.add_argument("evidence_root", type=Path)
    parser.add_argument("expected_run_id")
    arguments = parser.parse_args(argv)
    try:
        result = verify_process_network_filesystem_channel_qualification(
            arguments.evidence_root, arguments.expected_run_id
        )
    except (
        OSError,
        ValueError,
        ProcessNetworkFilesystemChannelQualificationVerificationError,
    ) as exc:
        print(
            f"ambit-verify-process-network-filesystem-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(f"run_id={result.run_id}")
    print("verification=pass")
    print(f"process_events={result.process_events}")
    print(f"network_events={result.network_events}")
    print(f"filesystem_events={result.filesystem_events}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
