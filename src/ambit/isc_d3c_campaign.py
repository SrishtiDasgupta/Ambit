"""Measure the 100 ms cadence on the fixed D3 node2 route."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
from statistics import median

from . import isc_d3_campaign as d3
from .isc_d3_offline import digest, write
from .isc_e2_report import allocation, distribution
from .isc_perf_p3b import steal

DEST=d3.DEST/"poll100"
WORK=Path("temp/isc-d3c")
NODE="white-lion-node2"
SEED="obs-live-e2-p100-d3c-r2"
MODES=("off","default","default","off")


def plan():
    return [(NODE,block,member,mode) for block in range(3) for member,mode in enumerate(MODES)]


def verify_cadence(row):
    if row["mode"]=="off":
        return
    for host in d3.HOSTS:
        left,right=(row[side].get(host,{}).get("poll100") for side in ("before","after"))
        if (not left or left!=right or
                set(left["nominal_milliseconds"])!=set(d3.collector_delta(row["before"][host],row["after"][host])) or
                set(left["nominal_milliseconds"].values())!={100}):
            raise ValueError(f"{host}: missing or changed 100 ms setting")


def run():
    frozen=json.loads((d3.DEST/"frozen.json").read_bytes())
    if any(WORK.glob("*.intent.json")):
        raise ValueError("D3c slots already used")
    d3.e2.specs()
    d3.e2.play("capture",dict(action="stage",session=SEED,mode="default",label="d3c-r2-stage"),"d3c-r2-stage",d3.HOSTS)
    d3.reservation("reserve",WORK)
    selected=False
    def measure(case, qualification=False):
        return d3.measure(*case,frozen["manifest_sha256"],qualification=qualification,poll100=True,work=WORK)
    try:
        states,_=d3.observe("anchor-state",SEED,"default","d3c-r2-anchor-before")
        if {s["state"] for s in states.values()}!={"original"}:
            raise ValueError("unexpected pre-D3c stack")
        selected=True
        d3.observe("start",SEED,"default","d3c-r2-anchor-start")
        d3.observe("stop",SEED,"default","d3c-r2-anchor-idle")
        for i,mode in enumerate(("off","default")):
            row=measure((NODE,0,i,mode),qualification=True)
            d3.verify_control(row)
            verify_cadence(row)
        for case in plan():
            row=measure(case)
            verify_cadence(row)
    finally:
        try:
            if selected:
                d3.observe("rollback",SEED,"default","d3c-r2-anchor-restore")
                d3.observe("baseline",SEED,"default","d3c-r2-anchor-verified")
        finally:
            d3.reservation("release",WORK)


def evaluate(rows):
    pairs,drift=[],[]
    for i in range(0,len(rows),4):
        a,b,c,d=rows[i:i+4]
        if a["phase_seconds"] and d["phase_seconds"]:
            drift.append(200*abs(d["phase_seconds"]-a["phase_seconds"])/(d["phase_seconds"]+a["phase_seconds"]))
        for off,on in ((a,b),(d,c)):
            x,y=off["phase_seconds"],on["phase_seconds"]
            pairs.append(dict(off=off["slot"],default=on["slot"],slowdown_percent=100*(y/x-1) if x and y else None))
    stats=distribution([p["slowdown_percent"] for p in pairs if p["slowdown_percent"] is not None])
    noise=min(2.,max(1.,median(drift))) if drift else None
    gate=bool(stats["n"]==6 and noise is not None and abs(stats["median"])<=noise)
    return dict(pairs=pairs,slowdown=stats,off_edge_drift_percent=drift,noise_band_percent=noise,meets_noise_gate=gate)


def publish():
    evidence=DEST/"runs"
    evidence.mkdir(exist_ok=True)
    records=[]
    for _,block,member,mode in plan():
        slot=f"arm-d3c-2-{block}-{member}"
        raw=(WORK/f"{slot}.json").read_bytes()
        row=json.loads(raw)
        ordinary=row["ordinary"]
        if (row["node"],row["block"],row["member"],row["mode"])!=(NODE,block,member,mode):
            raise ValueError(f"{slot}: wrong frozen assignment")
        verified=ordinary.get("science",{}).get("passed") and allocation(ordinary)==[NODE]
        record=dict(slot=slot,mode=mode,job=ordinary["job"],error=ordinary.get("error"),
                    phase_seconds=ordinary["science"]["body_ns"]/1e9 if verified else None,
                    capture_status={h:v["terminal"]["capture_lifecycle_complete"] for h,v in row.get("health",{}).items()},
                    collector_cpu_seconds={},steal={},diagnostics=row["diagnostics"],ranks=row.get("ranks"))
        for host in d3.HOSTS:
            before,after=(row[k].get(host,{}) for k in ("before","after"))
            record["steal"][host]=steal(before["ticks"],after["ticks"]) if before and after else None
            record["collector_cpu_seconds"][host]=d3.collector_delta(before,after) if before and after else None
        records.append(record)
        (evidence/f"{slot}.json.gz").write_bytes(gzip.compress(raw,mtime=0))
    for member in range(2):
        name=f"pilot-d3c-2-0-{member}"
        (evidence/f"{name}.json.gz").write_bytes(gzip.compress((WORK/f"{name}.json").read_bytes(),mtime=0))
    result=dict(runs=records, **evaluate(records))
    write(DEST/"results.json",result)
    stats=result["slowdown"]
    noise=result["noise_band_percent"]
    noise_label=f"±{noise:.2f}%" if noise is not None else "unavailable"
    lines=["# D3c NOAA at 100 ms","",f'Six-pair median slowdown · {stats["median"]:.2f}%.'
           if stats["n"]==6 else f'Valid pairs · {stats["n"]}.',
           f'Noise band · {noise_label}. '
           f'Adoption timing criterion met · {"yes" if result["meets_noise_gate"] else "no"}.',
           "","| Observer host | Median total collector CPU seconds per DEFAULT arm |",
           "|---|---:|"]
    for host in d3.HOSTS:
        values=[]
        for row in records:
            counts=row["collector_cpu_seconds"][host]
            if row["mode"]=="default" and counts and all(v is not None for v in counts.values()):
                values.append(sum(counts.values()))
        lines.append(f"| {host} | {median(values):.2f} ({len(values)} arms) |" if values else f"| {host} | unavailable |")
    lines+=["","The per-arm file includes individual collector CPU time, steal and adjacent pair slowdown. "
            "CPU sampling brackets the submitted arm."]
    (DEST/"summary.md").write_text("\n".join(lines)+"\n")
    for action in ("reserve","release"):
        (DEST/f"reservation_{action}.txt").write_text("\n".join(
            line.rstrip() for line in (WORK/f"reservation-{action}.log").read_text().splitlines())+"\n")
    write(DEST/"receipt.json",dict(arms=len(records),pairs=len(result["pairs"]),
          files={str(p.relative_to(DEST)):digest(p.read_bytes()) for p in sorted(DEST.rglob("*"))
                 if p.is_file() and p.name!="receipt.json"}))


if __name__=="__main__":
    import sys
    {"run":run,"publish":publish}[sys.argv[1]]()
