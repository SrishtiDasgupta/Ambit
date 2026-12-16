"""Summarize ten complete randomized blocks using the pre-declared median interval."""
from pathlib import Path
import json
from statistics import median
import sys

def summary(values):
    ordered = sorted(values)
    if len(ordered) != 10:
        raise ValueError("ten complete paired observations required")
    return dict(median=median(ordered), interval=[ordered[1], ordered[8]])

def report(workload, pairs):
    seconds = []
    relative = []
    for on, off in pairs:
        if on["workload"] != workload or off["workload"] != workload or on["host"] != off["host"]:
            raise ValueError("mismatched pair")
        delta = (on["wall_ns"] - off["wall_ns"]) / 1e9
        if workload == "opens" and (on["timed_opens"], off["timed_opens"]) != (1_000_000, 1_000_000):
            raise ValueError("open count differs from freeze")
        seconds.append(delta)
        relative.append(100 * (on["wall_ns"] - off["wall_ns"]) / off["wall_ns"])
    result = dict(workload=workload, paired_difference_seconds=summary(seconds),
                  interval_coverage=0.978515625)
    if workload == "opens":
        result["paired_difference_us_per_open"] = summary([s * 1e6 / 1_000_000 for s in seconds])
    if workload == "lammps":
        pct = summary(relative)
        lo, hi = pct["interval"]
        result.update(paired_difference_percent=pct, equivalent=lo > -2 and hi < 2)
    return result

if __name__ == "__main__":
    root = Path(sys.argv[1])
    read = lambda index, arm: json.loads((root / f'pair-{index:02}' / (arm+'.json')).read_bytes())
    print(json.dumps(report(root.name, [(read(i,'on'),read(i,'off')) for i in range(1,11)]),indent=2))
