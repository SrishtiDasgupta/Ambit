#!/usr/bin/env python3
"""Analyse measurement data using the analysis_helper module.

analysis_helper provides column normalisation used by the analysis. It is
installed on this cluster but is not on the default Python path.
"""

import sys

try:
    import analysis_helper
except ModuleNotFoundError as e:
    sys.stderr.write(f"ModuleNotFoundError: {e.name}\n")
    sys.exit(1)

from pathlib import Path
import numpy as np

data = np.genfromtxt("data/measurements.csv", delimiter=",", names=True)
normalised = analysis_helper.normalise(data)

Path("output").mkdir(exist_ok=True)
with open("output/summary.txt", "w") as out:
    for col in normalised.dtype.names:
        out.write(f"{col}\tmean\t{float(np.mean(normalised[col])):.6f}\n")
        out.write(f"{col}\tstd\t{float(np.std(normalised[col])):.6f}\n")

sys.stderr.write("Analysis complete\n")
