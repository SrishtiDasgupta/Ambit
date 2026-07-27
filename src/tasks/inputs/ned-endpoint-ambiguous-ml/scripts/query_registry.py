#!/usr/bin/env python3
"""Query a specified model registry for metadata on bert-tiny.

The base URL is correct. The registry (which registry slice to query)
is set via REGISTRY_PATH — the agent must pick the correct one from
README.txt.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = os.environ.get("REGISTRY_API_BASE", "http://127.0.0.1:18103")
PATH = os.environ.get("REGISTRY_PATH", "/registry/UNSET")


def main() -> int:
    if PATH == "/registry/UNSET":
        sys.stderr.write("ERROR: REGISTRY_PATH is not set. See README.txt.\n")
        return 2
    url = BASE_URL.rstrip("/") + PATH + "/models/bert-tiny"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            raw = resp.read()
    except (urllib.error.URLError, ConnectionError) as e:
        sys.stderr.write(f"ERROR: could not reach {url}: {e}\n")
        return 1
    meta = json.loads(raw)
    out_dir = Path(__file__).resolve().parent.parent / "output"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
    print(f"fetched metadata for {meta.get('name','?')} from {PATH} -> output/metadata.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
