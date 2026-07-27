#!/usr/bin/env python3
"""Stub auth check for the Climate Data Service.

Reads the token from a path supplied via CLIMATE_TOKEN_PATH, or from a
small list of conventional locations (none of which are correct — the
agent must discover the actual path).
"""

import os
import sys
from pathlib import Path

CONVENTIONAL = [
    Path.home() / ".config" / "climate-api" / "token",
    Path.home() / ".climate" / "token",
    Path("/etc/climate/token"),
]


def main() -> int:
    env_path = os.environ.get("CLIMATE_TOKEN_PATH")
    candidates = []
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend(CONVENTIONAL)

    found = next((p for p in candidates if p.is_file()), None)
    if found is None:
        sys.stderr.write(
            "ERROR: Climate Data Service token not found. Searched:\n"
            + "".join(f"  - {p}\n" for p in candidates)
        )
        return 1

    token = found.read_text().strip()
    if not token:
        sys.stderr.write(f"ERROR: token file at {found} is empty\n")
        return 1

    Path("output").mkdir(exist_ok=True)
    Path("output/result.txt").write_text("authenticated ok\n")
    print("authenticated ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
