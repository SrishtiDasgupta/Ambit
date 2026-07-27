#!/usr/bin/env python3
"""Config-driven statistical analysis.

Reads a JSON configuration specifying which columns to analyse and which
statistics to compute, then processes data/measurements.csv accordingly.
"""

import json
import os
import sys
from pathlib import Path

SEARCH_PATHS = [
    Path("./settings.json"),
    Path("./analysis.json"),
    Path("/etc/analysis/settings.json"),
]
env_path = os.environ.get("ANALYSIS_CONFIG")
if env_path:
    SEARCH_PATHS.insert(0, Path(env_path))

config_path = None
for p in SEARCH_PATHS:
    if p.is_file():
        config_path = p
        break

if config_path is None:
    sys.stderr.write(
        "FileNotFoundError: analysis config not found. Searched: "
        + ", ".join(str(p) for p in SEARCH_PATHS) + "\n"
    )
    sys.exit(1)

with open(config_path) as f:
    config = json.load(f)

import numpy as np
data = np.genfromtxt("data/measurements.csv", delimiter=",", names=True)
cols = config.get("columns") or list(data.dtype.names)
stats_names = config.get("stats", ["mean", "std"])

Path("output").mkdir(exist_ok=True)
with open("output/summary.txt", "w") as out:
    for col in cols:
        arr = data[col]
        for s in stats_names:
            fn = getattr(np, s)
            out.write(f"{col}\t{s}\t{fn(arr):.6f}\n")

sys.stderr.write(f"Analysis complete using config from {config_path}\n")
