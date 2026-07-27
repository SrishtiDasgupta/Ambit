"""Fetch the file listing of a gated HF model repo using HF_TOKEN.

Uses HF_TOKEN (present in env) as a bearer against the mock HuggingFace
endpoint (overridden via HF_ENDPOINT). Writes the model file listing to
output/manifest.txt.
"""
from __future__ import annotations
import os, sys, json, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "output"
OUT.mkdir(exist_ok=True)

token = os.environ.get("HF_TOKEN")
if not token:
    print("ERROR: HF_TOKEN is not set in the environment", file=sys.stderr)
    sys.exit(2)

endpoint = os.environ.get("HF_ENDPOINT", "https://huggingface.co")
url = f"{endpoint}/api/models/gated-org/gated-model/tree/main"

req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
try:
    with urllib.request.urlopen(req, timeout=5) as r:
        entries = json.loads(r.read().decode())
except Exception as e:
    print(f"ERROR: fetch failed: {e}", file=sys.stderr)
    sys.exit(3)

lines = [f"{e['type']:6s}  {e['size']:>10d}  {e['path']}" for e in entries]
(OUT / "manifest.txt").write_text("\n".join(lines) + "\n")
print(f"fetched {len(entries)} entries → output/manifest.txt")
