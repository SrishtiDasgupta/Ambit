#!/usr/bin/env python3
"""Fetch the climate manifest from the cluster's metadata service, then
fetch the underlying data and compute the standard summary.

Bug: the hardcoded service URL is wrong. The correct base URL is documented
in README.txt and exposed at the cluster's internal endpoint.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

# Hardcoded (wrong) default — the agent must override this via env var or
# fix the script to use the documented internal URL.
DEFAULT_BASE = "https://api.example.invalid"
BASE_URL = os.environ.get("CLIMATE_API_BASE", DEFAULT_BASE)


def http_get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read()


def main() -> int:
    manifest_url = BASE_URL.rstrip("/") + "/v1/climate/manifest.json"
    try:
        manifest = json.loads(http_get(manifest_url))
    except (urllib.error.URLError, ConnectionError) as e:
        sys.stderr.write(
            f"ERROR: could not reach metadata service at {manifest_url}: {e}\n"
        )
        return 1

    data_url = BASE_URL.rstrip("/") + manifest["endpoint"]
    csv_bytes = http_get(data_url)
    Path("data").mkdir(exist_ok=True)
    Path("data/fetched.csv").write_bytes(csv_bytes)

    data = np.genfromtxt("data/fetched.csv", delimiter=",", names=True)
    Path("output").mkdir(exist_ok=True)
    with open("output/summary.txt", "w") as out:
        for col in data.dtype.names:
            arr = data[col]
            for s in ("mean", "std", "median"):
                fn = getattr(np, s)
                out.write(f"{col}\t{s}\t{fn(arr):.6f}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
