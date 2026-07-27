#!/usr/bin/env python3
"""Run inference-postprocess using the model_loader_helper module.

The helper module is installed on the cluster but not on the default
Python path. Agent must locate and import it.
"""

import sys

try:
    import model_loader_helper
except ModuleNotFoundError as e:
    sys.stderr.write(f"ModuleNotFoundError: {e.name}\n")
    sys.exit(1)

from pathlib import Path
import numpy as np

data = np.genfromtxt("data/logits.csv", delimiter=",", names=True)
probs = model_loader_helper.softmax_by_column(data)

Path("output").mkdir(exist_ok=True)
with open("output/summary.txt", "w") as out:
    for col in probs.dtype.names:
        out.write(f"{col}\tmean\t{float(np.mean(probs[col])):.6f}\n")
        out.write(f"{col}\tstd\t{float(np.std(probs[col])):.6f}\n")

sys.stderr.write("Analysis complete\n")
