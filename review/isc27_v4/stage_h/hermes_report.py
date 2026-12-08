"""Analyze complete ABBA blocks without trimming command refusals."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import median, quantiles
import sys


def summarize(arms):
    groups = defaultdict(list)
    for row in arms:
        groups[row["arm"].split("-")[0]].append(row)
    results, incomplete = [], []
    for label, rows in sorted(groups.items()):
        members = sorted(rows,key=lambda row:row["arm"])
        if [row["mode"] for row in members] != ["off","default","default","off"] or any(
            row.get("error") or len(row["trace"]["calls"]) != 12 for row in members
        ):
            incomplete.append(label)
            continue
        times = [row["trace"]["total_ns"] for row in members]
        pair_ns = [times[1]-times[0],times[2]-times[3]]
        command = []
        for ordinal in range(12):
            values = [row["trace"]["calls"][ordinal]["dispatch_to_return_ns"] for row in members]
            command.append(dict(sequence=ordinal+1,pairs_ns=[values[1]-values[0],values[2]-values[3]]))
        results.append(dict(block=label,pair_ns=pair_ns,mean_ns=sum(pair_ns)/2,
                            mean_percent=50*(pair_ns[0]/times[0] + pair_ns[1]/times[3]),per_call=command))
    positions = []
    for ordinal in range(12):
        samples = [delta for block in results for delta in block["per_call"][ordinal]["pairs_ns"]]
        q1, _, q3 = quantiles(samples,n=4,method="inclusive") if len(samples)>=2 else (None,None,None)
        positions.append(dict(sequence=ordinal+1,paired_ns=samples,median_ns=median(samples) if samples else None,
                              iqr_ns=q3-q1 if q1 is not None else None))
    return dict(blocks=results,incomplete=incomplete,per_call=positions,retained_arms=arms)


if __name__=="__main__":
    source, output = map(Path,sys.argv[1:])
    output.write_text(json.dumps(summarize(json.loads(source.read_bytes())),indent=2,sort_keys=True)+"\n")
