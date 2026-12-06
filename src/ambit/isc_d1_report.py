"""Publish paired D1 loop timings and deltas from the exported site receipts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

from .isc_d1_e2_audit import D1
from .isc_d1_site import NODES, schedule
from .isc_e2_report import distribution
from .isc_perf_p3b import steal


def node_counters(snapshot):
    counters = {}
    on_nfs = False
    mount = ""
    for line in snapshot["nfs"].splitlines():
        if line.startswith("device "):
            parts = line.split()
            on_nfs = parts[7] in ("nfs", "nfs4")
            mount = parts[4]
        elif on_nfs and (match := re.fullmatch(r"\s*([A-Z0-9_]+):\s+(\d+)(?:\s+\d+)+\s*", line)):
            counters[f"nfs:{mount}:{match[1]}"] = int(match[2])
    for key in ("interrupts", "softirqs"):
        for line in snapshot[key].splitlines():
            label, sep, values = line.partition(":")
            if sep:
                samples = re.match(r"\s*((?:\d+\s+)*\d+)", values)
                if samples:
                    counters[f"{key}:{label.strip()}"] = sum(map(int, samples[1].split()))
    return counters


def delta(before, after):
    return {key: after[key]-value if key in after and after[key]>=value else None
            for key, value in before.items()}


def observer_delta(before, after):
    result = {}
    for role, begin in before["observer"].items():
        end = after["observer"].get(role)
        if not end or (begin["pid"], begin["lifetime"]) != (end["pid"], end["lifetime"]):
            result[role] = None
            continue
        tasks = {tid: delta(counters, end["tasks"][tid]) if tid in end["tasks"] else None
                 for tid, counters in begin["tasks"].items()}
        totals = {metric: sum(task[metric] for task in tasks.values())
                  if set(begin["tasks"]) == set(end["tasks"]) and all(
                      task is not None and task[metric] is not None for task in tasks.values()) else None
                  for metric in ("voluntary", "involuntary", "wakeups")}
        result[role] = dict(pid=begin["pid"], cpu_seconds=(end["cpu_ticks"]-begin["cpu_ticks"])/before["clock_ticks"],
                            threads=tasks, **totals)
    return result


def read_host(path, host, series="base"):
    with tarfile.open(path) as evidence:
        content = {entry.name: evidence.extractfile(entry).read() for entry in evidence
                   if entry.isfile() and entry.name.endswith(("arm.json", "design.json"))}
    design = json.loads(content.pop("results/design.json"))
    cells = list(schedule(series))
    if (design["host"] != host or design.get("series", "base") != series
            or design["cells"] != [list(cell) for cell in cells]):
        raise ValueError(f"{host} differs from the frozen D1 schedule")
    rows = []
    for index, cell in enumerate(cells, start=1):
        keys = [name for name in content if name.endswith(f"-{index:03d}/arm.json")]
        if len(keys) != 1:
            raise ValueError(f"{host} is missing the assigned arm {index}")
        raw = json.loads(content[keys[0]])
        fields = ("threads", "repeat", "comparison", "member", "mode")
        if tuple(raw[key] for key in fields) != cell:
            raise ValueError(f"{host} arm {index} assignment differs")
        row = dict(host=host, slot=raw["slot"], elapsed_seconds=None, error=raw.get("error"),
                   **{key: raw[key] for key in fields})
        if "lanes" in raw:
            row["elapsed_seconds"] = (max(lane[2] for lane in raw["lanes"]) -
                                      min(lane[1] for lane in raw["lanes"]))/1e9
            row["lane_checksums"] = [lane[3] for lane in raw["lanes"]]
        if "before" in raw and "after" in raw:
            before, after = raw["before"], raw["after"]
            row.update(steal=steal(before["cpu"], after["cpu"]), observer=observer_delta(before, after),
                       node_counters=delta(node_counters(before), node_counters(after)))
        rows.append(row)
    for threads in (1, 8):
        checksums = {tuple(row["lane_checksums"]) for row in rows
                     if row["threads"] == threads and "lane_checksums" in row}
        if len(checksums) > 1:
            raise ValueError(f"{host} failed the fixed-work checksum check")
    return rows, design


def publish(directory, series="base"):
    destination = D1 if series == "base" else D1 / "network_extension"
    runs, designs, digests = [], {}, {}
    for host in NODES:
        path = directory / f"{host}.tar.gz"
        rows, designs[host] = read_host(path, host, series)
        runs.extend(rows)
        digests[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    pairs = []
    for index in range(0, len(runs), 4):
        a, b, c, d = runs[index:index+4]
        for base, changed in ((a, b), (d, c)):
            x, y = (row["elapsed_seconds"] for row in (base, changed))
            pairs.append(dict(host=base["host"], threads=base["threads"], comparison=base["comparison"],
                              base=base["slot"], changed=changed["slot"],
                              slowdown_percent=100*(y/x-1) if x and y and not base["error"] and not changed["error"] else None))
    lines = [("# D1 interference diagnosis" if series == "base" else "# D1 network-channel extension"), "",
             "Percentages compare the changed arm with its neighboring baseline. DEFAULT uses OFF as "
             "its baseline. The remaining configurations use DEFAULT. The interquartile range is descriptive.", "",
             "| Host | Threads | Change | Paired n | Loop time change %, median [Q1, Q3] |",
             "|---|---:|---|---:|---|"]
    for host in NODES:
        for threads in (1, 8):
            for comparison in dict.fromkeys(pair["comparison"] for pair in pairs):
                values = [pair["slowdown_percent"] for pair in pairs if
                          (pair["host"], pair["threads"], pair["comparison"]) == (host, threads, comparison)
                          and pair["slowdown_percent"] is not None]
                stats = distribution(values)
                description = (f'{stats["median"]:.3f} [{stats["q1"]:.3f}, {stats["q3"]:.3f}]'
                               if values else "unavailable")
                lines.append(f"| {host} | {threads} | {comparison} | {len(values)} | {description} |")
    errors = [f'{r["slot"]} ({r["error"]})' for r in runs if r["error"]]
    lines += ["", f"Failed arms ({len(errors)})"]
    if errors:
        lines += ["", *[f"- {error}" for error in errors]]
    result = dict(runs=runs, pairs=pairs, designs=designs)
    (destination / "summary.md").write_text("\n".join(lines)+"\n")
    (destination / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    files = ("summary.md", "results.json", "e2_delivery.json", "e2_delivery.md", "design.md")
    if series != "base":
        files = ("summary.md", "results.json", "design.md")
    receipt = dict(series=series, arms=len(runs), pairs=len(pairs), raw_exports=digests,
                   files={name: hashlib.sha256((destination / name).read_bytes()).hexdigest() for name in files})
    (destination / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    publish(Path(sys.argv[1]), *sys.argv[2:])
