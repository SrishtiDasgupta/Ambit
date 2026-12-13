"""Align every view to the original (trial, question, unit) before counting it."""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import sys


def load(path):
    data = path.read_bytes() if path.is_file() else gzip.decompress(path.with_suffix(".jsonl.gz").read_bytes())
    trials = [json.loads(line) for line in data.splitlines()]
    result = {t["slot"]: t for t in trials}
    if len(trials) != len(result) or len(result) != 17:
        raise ValueError(f"Incomplete population: {path}")
    return result


def units(trial):
    rows = {(q,json.dumps(u,sort_keys=True),v): outcome for q,u,v,outcome in trial["rows"]}
    assert len(rows) == len(trial["rows"])
    return rows


if __name__ == "__main__":
    data, dest = map(Path, sys.argv[1:])
    original, after = [load(data / (name + ".jsonl")) for name in ("original","qualified")]
    assert original.keys() == after.keys()
    labels = ("correct","wrong","unknown","resolved","declared","not_applicable")
    counts = {}
    carried = []
    with (dest/"missing-edges.csv").open("w") as stream:
        writer = csv.writer(stream,lineterminator="\n")
        writer.writerow(["population","trial","cause","operations"])
        for slot in sorted(original):
            pop = "current" if slot.endswith("-21") else "pilot"
            a,b = units(original[slot]), units(after[slot])
            if b.keys() - a.keys():
                raise ValueError(f"Unmatched new scoring units in {slot}")
            for (q,u,v), outcome in a.items():
                key = q,u,v
                new = b.get(key, "unknown")
                if key not in b:
                    carried.append(dict(slot=slot,question=q,unit=json.loads(u),view=v,before=outcome))
                for question in (q,"total"):
                    pair = counts.setdefault((pop,question,v), [Counter(),Counter()])
                    pair[0][outcome] += 1
                    pair[1][new] += 1
            for cause,n in sorted(after[slot]["missing"].items()):
                writer.writerow([pop,slot,cause,n])
    (dest/"carried-units.json").write_text(json.dumps(carried,sort_keys=True,indent=2)+"\n")
    with (dest/"scores.csv").open("w") as stream:
        writer = csv.writer(stream,lineterminator="\n")
        writer.writerow(["population","question","view",*[t+"_"+v for t in ("original","writable") for v in labels]])
        for key,pair in sorted(counts.items()):
            assert all(set(c) <= set(labels) for c in pair)
            writer.writerow([*key,*[c[v] for c in pair for v in labels]])
