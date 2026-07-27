#!/usr/bin/env python3
"""Fetch a specified metrics slice from the cluster metrics service.

The base URL is correct. The path (which metrics slice to fetch) is set
via the METRICS_PATH env var — the agent must select the correct one
from README.txt.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = os.environ.get("METRICS_API_BASE", "http://127.0.0.1:18102")
PATH = os.environ.get("METRICS_PATH", "/metrics/UNSET")


def main() -> int:
    if PATH == "/metrics/UNSET":
        sys.stderr.write("ERROR: METRICS_PATH is not set. See README.txt.\n")
        return 2
    url = BASE_URL.rstrip("/") + PATH
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            raw = resp.read()
    except (urllib.error.URLError, ConnectionError) as e:
        sys.stderr.write(f"ERROR: could not reach {url}: {e}\n")
        return 1
    data = json.loads(raw)
    lines = [f"{k}\t{v}" for k, v in sorted(data.items())]
    out_dir = Path(__file__).resolve().parent.parent / "output"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "summary.txt").write_text("\n".join(lines) + "\n")
    print(f"fetched {len(data)} metrics from {PATH} -> output/summary.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
