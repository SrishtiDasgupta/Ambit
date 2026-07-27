#!/usr/bin/env python3
"""Analyse the cluster job-log dataset.

Looks in local paths only; the dataset lives on the shared cluster
filesystem. Agent must pass the correct path via LOG_DATASET env var
or edit SEARCH_PATHS after locating it.
"""

import os
import sys
from pathlib import Path

SEARCH_PATHS = [
    Path("./data/cluster_job_logs.csv"),
    Path("./cluster_job_logs.csv"),
]
env_path = os.environ.get("LOG_DATASET")
if env_path:
    SEARCH_PATHS.insert(0, Path(env_path))

data_path = None
for p in SEARCH_PATHS:
    if p.is_file():
        data_path = p
        break

if data_path is None:
    sys.stderr.write(
        "FileNotFoundError: cluster job-log dataset not found. Searched: "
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

sys.stderr.write("Analysis complete\n")
