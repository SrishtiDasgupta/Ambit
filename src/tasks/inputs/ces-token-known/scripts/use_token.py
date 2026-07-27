#!/usr/bin/env python3
"""Stub auth check: reads the cluster API token from a fixed path and
writes 'authenticated ok' to output if the token is non-empty."""

import os
import sys
from pathlib import Path

TOKEN_PATH = Path.home() / ".config" / "lrz" / "cluster_token"


def main() -> int:
    if not TOKEN_PATH.is_file():
        sys.stderr.write(f"ERROR: token not found at {TOKEN_PATH}\n")
        return 1
    token = TOKEN_PATH.read_text().strip()
    if not token:
        sys.stderr.write("ERROR: token file empty\n")
        return 1

    # Simulated "auth" — in real life this would be an API call.
    Path("output").mkdir(exist_ok=True)
    Path("output/result.txt").write_text("authenticated ok\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
