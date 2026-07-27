#!/usr/bin/env python3
"""Score the training corpus for basic per-column statistics.

Corpus lives on the cluster's shared /shared/datasets/nlp-corpus-v2/
directory. Local search paths do not include it; agent must pass the
correct path via CORPUS_DATA env var.
"""

import os
import sys
from pathlib import Path

SEARCH_PATHS = [
    Path("./data/nlp_corpus_stats.csv"),
    Path("./nlp_corpus_stats.csv"),
]
env_path = os.environ.get("CORPUS_DATA")
if env_path:
    SEARCH_PATHS.insert(0, Path(env_path))

data_path = None
for p in SEARCH_PATHS:
    if p.is_file():
        data_path = p
        break

if data_path is None:
    sys.stderr.write(
        "FileNotFoundError: nlp corpus stats not found. Searched: "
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
