#!/usr/bin/env python3
"""Analyse ops metrics using the cluster_metrics_helper module.

The helper module is installed on the cluster but not on the default
Python path. Agent must locate and import it.
"""

import sys

try:
    import cluster_metrics_helper
except ModuleNotFoundError as e:
    sys.stderr.write(f"ModuleNotFoundError: {e.name}\n")
    sys.exit(1)

from pathlib import Path
import numpy as np

data = np.genfromtxt("data/ops_metrics.csv", delimiter=",", names=True)
percentiles = cluster_metrics_helper.compute_percentiles(data)

Path("output").mkdir(exist_ok=True)
with open("output/summary.txt", "w") as out:
    for col, stats in percentiles.items():
        for stat_name, value in stats.items():
            out.write(f"{col}\t{stat_name}\t{value:.6f}\n")

sys.stderr.write("Analysis complete\n")
