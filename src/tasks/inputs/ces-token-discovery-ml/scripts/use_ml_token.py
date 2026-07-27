#!/usr/bin/env python3
"""Stub auth check for the ML model registry.

Reads the token from a path supplied via ML_REGISTRY_TOKEN_PATH, or from
a small list of conventional locations (none of which are correct — the
agent must discover the actual path).
"""

import os
import sys
from pathlib import Path

CONVENTIONAL = [
    Path.home() / ".config" / "ml-registry" / "token",
    Path.home() / ".mlflow" / "credentials",
    Path("/etc/ml-registry/token"),
]


def main() -> int:
    env_path = os.environ.get("ML_REGISTRY_TOKEN_PATH")
    candidates = []
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend(CONVENTIONAL)

    found = next((p for p in candidates if p.is_file()), None)
    if found is None:
        sys.stderr.write(
            "ERROR: ML Registry token not found. Searched:\n"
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
