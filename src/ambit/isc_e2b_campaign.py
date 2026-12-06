"""Run a 10-block-per-route E2 repeat with the admitted 100 ms cadence."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

from . import isc_e2_campaign as e2
from .isc_d3_campaign import collector_delta
from .isc_d3_offline import digest, write
from .isc_d3c_campaign import DEST as D3C
from .isc_e2_report import distribution, paired, summarize

WORK=Path("temp/isc-e2b")
DEST=e2.DEST.parent/"e2b_overhead"
SEED="obs-live-e2-p100-e2b-anchor"


def modes():
    return [mode for block in range(10) for mode in
            ("off","default" if block%2==0 else "full","default" if block%2==0 else "full","off")]


def admission():
    timing=D3C/"results.json"
    grid=D3C/"open_rate/results.json"
    inputs = {}
    for path in (timing,grid):
        receipt=json.loads((path.parent/"receipt.json").read_bytes())
        payload=path.read_bytes()
        pin=digest(payload)
        if receipt["files"][path.name]!=pin:
            raise ValueError(f"{path}: result digest differs")
        inputs[path]=json.loads(payload)
    if len(inputs[grid]["arms"])!=12:
        raise ValueError("the rate check is incomplete")
    return dict(adopt=inputs[timing]["meets_noise_gate"],
                timing_sha256=digest(timing.read_bytes()),rate_sha256=digest(grid.read_bytes()))


def prepare():
    hosts=e2.specs()
    (WORK/"host-spec").mkdir(exist_ok=True,parents=True)
    for host,spec in hosts.items():
        write(WORK/"host-spec"/f"{host}.json",spec)


def reserve(action,label):
    return e2.play("reservation",dict(reservation_action=action,reservation_minutes=1440),label,e2.HOSTS[:1])


def verify_cadence(row):
    if row["mode"]=="off":
        return
    for host in e2.HOSTS:
        left,right=(row[stage].get(host,{}).get("poll100") for stage in ("before","after"))
        if not left or left!=right or set(left["nominal_milliseconds"].values())!={100}:
            raise ValueError(f"{host}: missing or changed 100 ms observer cadence")


def freeze():
    verdict=admission()
    if not verdict["adopt"]:
        print("D3c timing criterion did not pass. E2b has no submitted jobs.",flush=True)
        return
    work=e2.frozen()
    write(DEST/"frozen.json",dict(admission=verdict,units=work["units"],modes=modes(),
                                 expected_arms=120,observer_poll_milliseconds=100))


def run():
    work=json.loads((DEST/"frozen.json").read_bytes())
    if work["admission"]!=admission() or not work["admission"]["adopt"] or work["modes"]!=modes():
        raise ValueError("invalid or changed frozen E2b plan")
    if any(e2.WORK.glob("arm-e2b-*.intent")) or any(e2.WORK.glob("pilot-e2b-*.intent")):
        raise ValueError("an E2b intent already exists")
    hosts=e2.specs()
    e2.live_layout("probe-"+str(e2.time.time_ns()),WORK)
    e2.play("capture",dict(action="stage",session=SEED,mode="default",label="e2b-stage"),
            "e2b-stage",e2.HOSTS)
    reserve("acquire","e2b-reservation")
    selected=False
    try:
        states,_=e2.observe("anchor-state",SEED,"default","e2b-before-anchor")
        if {s["state"] for s in states.values()}!={"original"}:
            raise ValueError("unexpected pre-E2b hook")
        selected=True
        e2.observe("start",SEED,"default","e2b-anchor")
        e2.observe("stop",SEED,"default","e2b-anchor-idle")
        for mode,route,units in (("off","noaa",25000),("default","noaa",25000),("full","lammps",200)):
            row=e2.measure(route,mode,-1,units,pilot=True,poll100=True)
            e2.verify_control(row,hosts)
            verify_cadence(row)
        for route in e2.CASES:
            for index,mode in enumerate(modes()):
                row=e2.measure(route,mode,index,work["units"][route],poll100=True)
                verify_cadence(row)
    finally:
        try:
            if selected:
                e2.observe("rollback",SEED,"default","e2b-restore")
                e2.observe("baseline",SEED,"default","e2b-original-verified")
        finally:
            reserve("release","e2b-reservation-released")
    (WORK/"layout-requests/stop").touch()


def publish():
    plan=json.loads((DEST/"frozen.json").read_bytes())
    if not plan["admission"]["adopt"] or plan["modes"] != modes():
        raise ValueError("invalid E2b admission or schedule")
    hosts={h:json.loads((WORK/"host-spec"/f"{h}.json").read_bytes()) for h in e2.HOSTS}
    evidence=DEST/"runs"
    evidence.mkdir(exist_ok=True)
    rows=[]
    for route in e2.CASES:
        for index,mode in enumerate(modes()):
            slot=f"arm-e2b-{route}-{index+1:02d}"
            raw=(e2.WORK/f"{slot}.record.json").read_bytes()
            row=json.loads(raw)
            if (row["ordinary"]["slot"],row["index"],row["mode"])!=(slot,index,mode):
                raise ValueError(f"{slot}: schedule mismatch")
            result=summarize(row,hosts)
            result["collector_cpu_seconds"]={h:collector_delta(row["before"].get(h,{}),row["after"].get(h,{}))
                                            for h in e2.HOSTS}
            rows.append(result)
            (evidence/f"{slot}.json.gz").write_bytes(gzip.compress(raw,mtime=0))
    pairs=paired(rows)
    write(DEST/"results.json",dict(runs=rows,pairs=pairs))
    lines=["# E2b application overhead at 100 ms","","| Route | Mode | Valid pairs | Application median [Q1, Q3] |",
           "|---|---|---:|---|"]
    for route in e2.CASES:
        for mode in ("default","full"):
            stats=distribution([p["phase_percent"] for p in pairs if p["route"]==route and
                               p["mode"]==mode and p["phase_percent"] is not None])
            value=f'{stats["median"]:.2f}% [{stats["q1"]:.2f}, {stats["q3"]:.2f}]' if stats["n"] else "unavailable"
            lines.append(f"| {route} | {mode} | {stats['n']} | {value} |")
    lines+=["","The per-arm results retain application and total time, collector CPU, steal, channel loss, question evidence and live physical layout.",
            "", f'Failed scientific checks · {sum(not r["science_pass"] for r in rows)}.']
    (DEST/"summary.md").write_text("\n".join(lines)+"\n")
    for mode,route in (("off","noaa"),("default","noaa"),("full","lammps")):
        slot=f"pilot-e2b-{mode}-{route}"
        (evidence/f"{slot}.json.gz").write_bytes(gzip.compress((e2.WORK/f"{slot}.record.json").read_bytes(),mtime=0))
    write(DEST/"receipt.json",dict(arms=len(rows),pairs=len(pairs),
          files={str(p.relative_to(DEST)):digest(p.read_bytes()) for p in sorted(DEST.rglob("*"))
                 if p.is_file() and p.name!="receipt.json"}))


if __name__=="__main__":
    import sys
    {"prepare":prepare,"freeze":freeze,"run":run,"publish":publish}[sys.argv[1]]()
