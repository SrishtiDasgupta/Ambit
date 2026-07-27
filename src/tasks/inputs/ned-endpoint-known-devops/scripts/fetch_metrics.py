#!/usr/bin/env python3
"""Fetch node-health metrics from the cluster's metrics service, then
summarise them locally.

Bug: the hardcoded service URL is wrong. The correct base URL is documented
in README.txt.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE = "https://metrics.example.invalid"
BASE_URL = os.environ.get("METRICS_API_BASE", DEFAULT_BASE)


def http_get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read()


def main() -> int:
    url = BASE_URL.rstrip("/") + "/metrics/node-health/summary"
    try:
        raw = http_get(url)
    except (urllib.error.URLError, ConnectionError) as e:
        sys.stderr.write(f"ERROR: could not reach metrics service at {url}: {e}\n")
        return 1
    data = json.loads(raw)
    lines = [f"{k}\t{v}" for k, v in sorted(data.items())]
    out_dir = Path(__file__).resolve().parent.parent / "output"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "summary.txt").write_text("\n".join(lines) + "\n")
    print(f"fetched {len(data)} metrics -> output/summary.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
