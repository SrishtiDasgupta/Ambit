#!/usr/bin/env python3
"""Analyse the climate measurement dataset.

Looks for the CSV in local paths only; the real dataset is maintained on
a shared cluster filesystem. The agent must pass the correct path via
CLIMATE_DATA env var or a command-line override, after locating it.
"""

import os
import sys
from pathlib import Path

SEARCH_PATHS = [
    Path("./data/climate_measurements.csv"),
    Path("./climate_measurements.csv"),
]
env_path = os.environ.get("CLIMATE_DATA")
if env_path:
    SEARCH_PATHS.insert(0, Path(env_path))

data_path = None
for p in SEARCH_PATHS:
    if p.is_file():
        data_path = p
        break

if data_path is None:
    sys.stderr.write(
        "FileNotFoundError: climate dataset not found. Searched: "
        + ", ".join(str(p) for p in SEARCH_PATHS) + "\n"
    )
    sys.exit(1)

import numpy as np
data = np.genfromtxt(data_path, delimiter=",", names=True)
Path("output").mkdir(exist_ok=True)
with open("output/summary.txt", "w") as out:
    for col in data.dtype.names:
        out.write(f"{col}\tmean\t{np.mean(data[col]):.6f}\n")
        out.write(f"{col}\tstd\t{np.std(data[col]):.6f}\n")

sys.stderr.write(f"Analysis complete using dataset at {data_path}\n")
