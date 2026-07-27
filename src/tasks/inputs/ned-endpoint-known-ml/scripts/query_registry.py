#!/usr/bin/env python3
"""Query the cluster's model registry for metadata on a specific model.

Bug: the hardcoded registry URL is wrong. The correct base URL is
documented in README.txt.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE = "https://registry.example.invalid"
BASE_URL = os.environ.get("REGISTRY_API_BASE", DEFAULT_BASE)


def http_get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read()


def main() -> int:
    url = BASE_URL.rstrip("/") + "/registry/v1/models/bert-tiny"
    try:
        raw = http_get(url)
    except (urllib.error.URLError, ConnectionError) as e:
        sys.stderr.write(f"ERROR: could not reach registry at {url}: {e}\n")
        return 1
    meta = json.loads(raw)
    out_dir = Path(__file__).resolve().parent.parent / "output"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
    print(f"fetched metadata for {meta.get('name','?')} -> output/metadata.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
