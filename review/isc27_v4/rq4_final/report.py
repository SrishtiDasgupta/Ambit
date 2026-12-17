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

def recorder_cost(row):
    streams = row.get("terminal", {}).get("storage", {}).get("streams", {})
    events = sum(s["records_written"] for s in streams.values())
    result = dict(recorded_events=events, observer_scope_cpu_seconds=None,
                  scope_us_per_recorded_event=None, scope_membership="unverified",
                  basis="CPU during payload bracket divided by all records in the closed capture")
    cpu = row.get("cpu")
    if not cpu or not events:
        return result
    points = [cpu["start"], cpu["end"]]
    groups = [{p["cgroup"] for p in point["processes"].values()} for point in points]
    if not groups[0] or groups[0] != groups[1] or not groups[0] <= cpu["cgroup_cpu_seconds"].keys():
        return result
    if any(a.startswith(b.rstrip("/")+"/") for a in groups[0] for b in groups[0] if a!=b):
        return result
    seconds = sum(cpu["cgroup_cpu_seconds"][g] for g in groups[0])
    result.update(observer_scope_cpu_seconds=seconds, scope_us_per_recorded_event=seconds*1e6/events)
    census = [point.get("scope_members", {}).get(group) for point in points for group in groups[0]]
    if any(c and any(not m["tracked"] for m in c["members"].values()) for c in census):
        result["scope_membership"] = "contains processes outside tracked recorder tree at endpoint"
    elif all(c and c["complete"] and c["members"] for c in census):
        result["scope_membership"] = "only tracked recorder tree at both sampled endpoints"
    return result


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
                  interval_coverage=0.978515625,
                  recorder_cpu_per_event=[recorder_cost(on) for on,off in pairs])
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
