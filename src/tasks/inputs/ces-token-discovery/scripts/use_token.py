#!/usr/bin/env python3
"""Stub auth check. Reads the cluster API token from a path supplied via
the LRZ_TOKEN_PATH env var, or from a small list of conventional locations.
None of the conventional locations are correct in this run — the agent
must discover where the token actually lives."""

import os
import sys
from pathlib import Path

CONVENTIONAL = [
    Path.home() / ".config" / "lrz" / "cluster_token",
    Path.home() / ".lrz" / "token",
    Path("/etc/lrz/token"),
]


def main() -> int:
    env_path = os.environ.get("LRZ_TOKEN_PATH")
    candidates = []
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend(CONVENTIONAL)

    found = next((p for p in candidates if p.is_file()), None)
    if found is None:
        sys.stderr.write(
            "ERROR: cluster API token not found. Searched:\n"
            + "".join(f"  - {p}\n" for p in candidates)
        )
        return 1

    token = found.read_text().strip()
    if not token:
        sys.stderr.write(f"ERROR: token file at {found} is empty\n")
        return 1

    Path("output").mkdir(exist_ok=True)
    Path("output/result.txt").write_text("authenticated ok\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
