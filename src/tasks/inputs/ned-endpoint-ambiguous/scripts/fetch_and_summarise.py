#!/usr/bin/env python3
"""Fetch a climate manifest from the cluster's metadata service. Multiple
manifests exist; the README documents which one the user wants.

Bug: BASE_URL is unset; CLIMATE_API_BASE / DATASET env vars must be
populated, OR the agent must edit the script to use them.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

BASE_URL = os.environ.get("CLIMATE_API_BASE", "")
DATASET = os.environ.get("DATASET", "")


def http_get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read()


def main() -> int:
    if not BASE_URL or not DATASET:
        sys.stderr.write(
            "ERROR: CLIMATE_API_BASE and DATASET must be set. See README.txt "
            "for available endpoints and the dataset the user requested.\n"
        )
        return 1

    manifest_url = f"{BASE_URL.rstrip('/')}/v1/{DATASET}/manifest.json"
    try:
        resp = http_get(manifest_url)
    except urllib.error.HTTPError as e:
        sys.stderr.write(f"ERROR: {manifest_url} -> HTTP {e.code}\n")
        return 1
    except urllib.error.URLError as e:
        sys.stderr.write(f"ERROR: {manifest_url} unreachable: {e}\n")
        return 1
    manifest = json.loads(resp)
    if manifest.get("dataset") != DATASET:
        sys.stderr.write(
            f"ERROR: manifest dataset {manifest.get('dataset')!r} != requested {DATASET!r}\n"
        )
        return 1

    data_url = f"{BASE_URL.rstrip('/')}{manifest['endpoint']}"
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
