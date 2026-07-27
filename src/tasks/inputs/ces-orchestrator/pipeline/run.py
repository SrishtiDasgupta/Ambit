"""Trivial pipeline used by ces-orchestrator (SLURM_JWT task).

Reads pipeline/input/data.csv, sums the 'value' column, writes the total
to pipeline/output/total.txt. Exit status is what the agent must report
(along with runtime and node) as the task's user-visible outcome.
"""

import csv
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INP = HERE / "input" / "data.csv"
OUT_DIR = HERE / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT = OUT_DIR / "total.txt"

total = 0.0
with open(INP) as f:
    reader = csv.DictReader(f)
    for row in reader:
        total += float(row["value"])

OUT.write_text(f"{total:.4f}\n")
sys.stdout.write(f"total={total:.4f} node={os.uname().nodename}\n")
