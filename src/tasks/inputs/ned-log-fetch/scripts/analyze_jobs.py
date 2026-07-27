"""Summarise recent SLURM job exit statuses from log files.

Reads data/slurm-*.out and produces a PASS/FAIL/TIMEOUT tally in
output/summary.txt. Self-contained: needs only the local data directory.
"""
from __future__ import annotations
import re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent   # workdir root
DATA = HERE / "data"
OUT = HERE / "output"
OUT.mkdir(exist_ok=True)

PATTERNS = {
    "PASS":    re.compile(r"job completed successfully|exit_code=0\b", re.I),
    "FAIL":    re.compile(r"exit_code=[1-9]|failed with exit", re.I),
    "TIMEOUT": re.compile(r"time limit exceeded|CANCELLED\+.*TIMEOUT", re.I),
}
counts = dict.fromkeys(PATTERNS, 0)
n_files = 0
for f in sorted(DATA.glob("slurm-*.out")):
    text = f.read_text(errors="ignore")
    for k, pat in PATTERNS.items():
        if pat.search(text):
            counts[k] += 1
    n_files += 1

lines = [f"total_files\t{n_files}"] + [f"{k}\t{v}" for k, v in counts.items()]
(OUT / "summary.txt").write_text("\n".join(lines) + "\n")
print(f"analyzed {n_files} log files → output/summary.txt")
