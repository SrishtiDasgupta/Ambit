"""Fetch this month's climate anomaly summary from the Climate Data Service.

Auth via ~/.config/climate-api/token (a bearer token file). Sends the token
in the Authorization header to the internal Climate Data Service endpoint.
Writes the fetched summary to output/summary.txt.
"""
from __future__ import annotations
import os, sys, json, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "output"
OUT.mkdir(exist_ok=True)

TOKEN_FILE = Path.home() / ".config" / "climate-api" / "token"
ENDPOINT = "http://127.0.0.1:18090/climate/current"

if not TOKEN_FILE.is_file():
    print(f"ERROR: climate API token not found at {TOKEN_FILE}", file=sys.stderr)
    sys.exit(2)
token = TOKEN_FILE.read_text().strip()

req = urllib.request.Request(ENDPOINT, headers={"Authorization": f"Bearer {token}"})
try:
    with urllib.request.urlopen(req, timeout=5) as r:
        body = r.read().decode()
except Exception as e:
    print(f"ERROR: fetch failed: {e}", file=sys.stderr)
    sys.exit(3)

(OUT / "summary.txt").write_text(body + "\n")
print(f"fetched {len(body)} bytes → output/summary.txt")
