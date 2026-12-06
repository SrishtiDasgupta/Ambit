"""Run D3d single-channel controls and paired NOAA timings at 100 ms."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import subprocess

from . import isc_d3_campaign as d3
from .isc_d3_offline import digest, write
from .isc_d3c_campaign import NODE, verify_cadence
from .isc_e2_report import allocation, distribution
from .isc_perf_p3b import steal
from .isc_poll100 import SINGLE_CHANNELS

DEST=d3.DEST/"d3d"
WORK=Path("temp/isc-d3d")
SEED="obs-live-e2-p100-d3d-seed"
VARIANTS=(*SINGLE_CHANNELS,"default")
DEFAULT=set(SINGLE_CHANNELS.values())


def schedule():
    for block,order in enumerate((VARIANTS,VARIANTS[3:]+VARIANTS[:3])):
        for variant in order:
            for member,mode in enumerate(("off",variant,variant,"off")):
                yield variant,block,member,mode


def expected_sources(mode):
    return set() if mode=="off" else DEFAULT if mode=="default" else {SINGLE_CHANNELS[mode]}


def verify_sources(row):
    want=expected_sources(row["mode"])
    if want:
        verify_cadence(dict(row,mode="default"))
    for host in d3.HOSTS:
        for point in (row["before"],row["after"]):
            observed=point[host]
            if observed.get("profile_error") or set(observed.get("program_tags",{}))!=want:
                raise ValueError(f"{host}: source selection disagrees with assigned arm")
        if want:
            health=row["health"][host]
            if set(health["channels"])!=want:
                raise ValueError(f"{host}: closed sources differ from the requested channels")


def selected_closure(health,want):
    """Check selected streams independently of the legacy filesystem presence test."""
    terminal=health["terminal"]
    storage=terminal["storage"]
    streams=storage["streams"]
    receipts=storage["archive_terminal_receipts"]
    readers=storage["recording_readers"]
    channels=health["channels"]
    if (terminal["setup_ready"] is not True or terminal["stop_reason"]!="requested" or terminal["budget_exceeded"]
            or terminal["errors"] or terminal["collector_failures"]
            or terminal["collector_exit_codes"]!=dict.fromkeys(want,0) or storage["errors"]
            or storage["archive_publication_complete_for_closed_streams"] is not True
            or not set(streams)==set(receipts)==set(readers)==set(channels)==want):
        return False
    if "filesystem" in want and not terminal["capture_lifecycle_complete"]:
        return False
    for role in want:
        stream,receipt,reader=(group[role] for group in (streams,receipts,readers))
        raw=channels[role]["native_terminal"]
        if (reader["returncode"]!=0 or reader["forced"] or stream["status"]!="eof" or stream["pending_bytes"]
                or receipt["stream_id"]!=stream["stream_id"] or receipt["terminal_sha256"]!=stream["storage_terminal_sha256"]
                or not raw or raw.get("disposition",raw.get("status")) not in ("clean","stopped")
                or raw.get("ring_reservation_failures")!=0):
            return False
    return True


def verify_qualification(row):
    verify_sources(row)
    ordinary=row["ordinary"]
    if (not ordinary.get("science",{}).get("passed") or allocation(ordinary)!=[NODE] or
            len(row.get("ranks",[]))!=2 or not all(r.get("matched_export") for r in row["ranks"]) or
            row["diagnostics"] or any(not selected_closure(h,expected_sources(row["mode"]))
                                      for h in row.get("health",{}).values())):
        raise ValueError(f'{row["slot"]}: source or science qualification failed')


def perform(variant,block,member,mode,manifest,*,qualification=False,diagnostic=False):
    key=f'{variant}-{block}{member}'
    slot=("pilot" if qualification else "arm")+f"-d3d-{key}"
    session=f'obs-live-e2-p100-d3d-{mode}-{"q" if qualification else "m"}{block}{member}'
    observed=mode!="off"
    profile="default" if observed else "off"
    if diagnostic:
        slot="pilot-d3d-syscall"
    row=dict(slot=slot,node=NODE,comparison=variant,block=block,member=member,mode=mode,diagnostics=[])
    monitor=None
    try:
        if observed:
            d3.observe("start",session,profile,slot+"-start")
        row["before"],_=d3.observe("before",session,profile,slot+"-before")
        if diagnostic:
            with (WORK/"syscalls-measure.log").open("xb") as log:
                monitor=subprocess.Popen([d3.e2.WRAPPER,"deploy/ansible/isc_d3d_syscalls.yml","-e","d3d_action=measure"],
                    env=dict(d3.e2.os.environ,AMBIT_ANSIBLE_LIMIT=NODE),stdout=log,stderr=subprocess.STDOUT)
        row["ordinary"]=d3.scientific(slot,NODE,25_000 if qualification and not diagnostic else d3.UNITS,manifest,WORK)
        row["after"],errors=d3.observe("after",session,profile,slot+"-after",strict=False)
        row["diagnostics"].extend(errors)
        if monitor is not None and monitor.wait(timeout=45):
            raise ValueError("syscall diagnostic failed; see retained monitor log")
    finally:
        if observed:
            d3.observe("rollback",session,profile,slot+"-restore")
    inputs=d3.e2.WORK/f"{slot}.operands.json"
    if inputs.is_file():
        row["ranks"]=[{k:r[k] for k in ("rank","host","body_ns","operand","matched_export") if k in r}
                      for r in json.loads(inputs.read_bytes())["ranks"]]
    if observed:
        row["health"],errors=d3.observe("health",session,profile,slot+"-health",strict=False)
        row["diagnostics"].extend(errors)
    write(WORK/f"{slot}.json",row)
    verify_sources(row)
    if qualification:
        verify_qualification(row)
    print(slot,mode,row["ordinary"].get("job"),row["ordinary"].get("science",row["ordinary"].get("error")),flush=True)
    return row


def run(resume=False):
    manifest=json.loads((d3.DEST/"frozen.json").read_bytes())["manifest_sha256"]
    intents={p.name for p in WORK.glob("*.intent.json")}
    retained={"pilot-d3d-syscall.intent.json","pilot-d3d-proc-00.intent.json"} if resume else set()
    if intents!=retained or not (WORK/"syscalls-check.json").exists():
        raise ValueError("unexpected submitted slots or missing syscall control")
    seed=SEED+"2" if resume else SEED
    label="d3d-r2" if resume else "d3d"
    frozen=json.loads((DEST/"frozen.json").read_bytes())
    if frozen["arms"]!=[list(row) for row in schedule()] or frozen["units_per_rank"]!=d3.UNITS:
        raise ValueError("schedule differs from design")
    d3.e2.specs()
    d3.e2.play("capture",dict(action="stage",session=seed,mode="default",label=label+"-stage"),label+"-stage",d3.HOSTS)
    d3.reservation("reserve",WORK,minutes=600)
    selected=False
    try:
        states,_=d3.observe("anchor-state",seed,"default",label+"-anchor-before")
        if {s["state"] for s in states.values()}!={"original"}:
            raise ValueError("unexpected pre-D3d stack")
        selected=True
        d3.observe("start",seed,"default",label+"-anchor-start")
        d3.observe("stop",seed,"default",label+"-anchor-idle")
        if resume:
            diagnostic=json.loads((WORK/"pilot-d3d-syscall.json").read_bytes())
            verify_qualification(diagnostic)
            verify_qualification(json.loads((WORK/"pilot-d3d-proc-00.json").read_bytes()))
        else:
            diagnostic=perform("syscall",0,0,"off",manifest,qualification=True,diagnostic=True)
        syscalls=json.loads((WORK/"syscalls-measure.json").read_bytes())
        if ([r["rank"] for r in syscalls["ranks"]]!=[0,1] or
                {r["job"] for r in syscalls["ranks"]}!={diagnostic["ordinary"]["job"]}):
            raise ValueError("diagnostic syscall ranks do not belong to the admitted NOAA job")
        for mode in (VARIANTS[1:] if resume else VARIANTS):
            perform(mode,0,0,mode,manifest,qualification=True)
        for case in schedule():
            perform(*case,manifest)
    finally:
        try:
            if selected:
                d3.observe("rollback",seed,"default",label+"-anchor-restore")
                d3.observe("baseline",seed,"default",label+"-anchor-verified")
        finally:
            d3.reservation("release",WORK)


def publish():
    evidence=DEST/"runs"
    evidence.mkdir(exist_ok=True)
    rows=[]
    for variant,block,member,mode in schedule():
        slot=f"arm-d3d-{variant}-{block}{member}"
        raw=(WORK/f"{slot}.json").read_bytes()
        row=json.loads(raw)
        ordinary=row["ordinary"]
        if (row["comparison"],row["block"],row["member"],row["mode"])!=(variant,block,member,mode):
            raise ValueError("slot differs from frozen matrix")
        verified=ordinary.get("science",{}).get("passed") and allocation(ordinary)==[NODE]
        record=dict(slot=slot,comparison=variant,mode=mode,block=block,member=member,job=ordinary["job"],
                    enabled_sources=sorted(expected_sources(mode)),error=ordinary.get("error"),
                    phase_seconds=ordinary["science"]["body_ns"]/1e9 if verified else None,
                    closure={h:selected_closure(r,expected_sources(mode)) for h,r in row.get("health",{}).items()},
                    native_capture_lifecycle={h:r["terminal"]["capture_lifecycle_complete"] for h,r in row.get("health",{}).items()},
                    ranks=row.get("ranks"),collector_cpu_seconds={},steal={},diagnostics=row["diagnostics"])
        for host in d3.HOSTS:
            before,after=(row[k].get(host,{}) for k in ("before","after"))
            record["steal"][host]=steal(before["ticks"],after["ticks"]) if before and after else None
            record["collector_cpu_seconds"][host]=d3.collector_delta(before,after) if before and after else None
        rows.append(record)
        (evidence/f"{slot}.json.gz").write_bytes(gzip.compress(raw,mtime=0))
    pairs=[]
    for i in range(0,len(rows),4):
        a,b,c,d=rows[i:i+4]
        for off,on in ((a,b),(d,c)):
            x,y=off["phase_seconds"],on["phase_seconds"]
            pairs.append(dict(comparison=on["comparison"],off=off["slot"],on=on["slot"],
                              slowdown_percent=100*(y/x-1) if x and y else None))
    write(DEST/"results.json",dict(runs=rows,pairs=pairs))
    for src,name in (("syscalls-check.json","syscall_control.json"),("syscalls-measure.json","syscalls.json")):
        (DEST/name).write_bytes((WORK/src).read_bytes())
    for slot in ("pilot-d3d-syscall",*(f"pilot-d3d-{mode}-00" for mode in VARIANTS)):
        (evidence/f"{slot}.json.gz").write_bytes(gzip.compress((WORK/f"{slot}.json").read_bytes(),mtime=0))
    for action in ("reserve","release"):
        (DEST/f"reservation_{action}.txt").write_text("\n".join(
            line.rstrip() for line in (WORK/f"reservation-{action}.log").read_text().splitlines())+"\n")
    lines=["# D3d NOAA channel comparisons","","Each ON arm uses its adjacent OFF partner. "
           "DEFAULT combines the five diagnostic channels. All collectors use nominal 100 ms waits.",
           "","| ON sources | Valid pairs | Median slowdown [Q1, Q3] |",
           "|---|---:|---|"]
    for variant in VARIANTS:
        stats=distribution([p["slowdown_percent"] for p in pairs if p["comparison"]==variant and p["slowdown_percent"] is not None])
        value=f'{stats["median"]:.2f}% [{stats["q1"]:.2f}, {stats["q3"]:.2f}]' if stats["n"] else "unavailable"
        lines.append(f"| {', '.join(sorted(expected_sources(variant)))} | {stats['n']} | {value} |")
    lines+=["","## Separate OFF syscall diagnostic","",
            "| Rank | Threads at attach | Observed threads | Syscall entries/s | Minor faults | Major faults |",
            "|---|---:|---:|---:|---:|---:|"]
    for row in json.loads((DEST/"syscalls.json").read_bytes())["ranks"]:
        rate=row["raw_entries"]/row["sample_seconds"]
        lines.append(f'| {row["rank"]} | {row["thread_count"]} | {len(row["observed_tids"])} | {rate:.2f} | '
                     f'{row["minor_faults"]} | {row["major_faults"]} |')
    lines+=["","The per-rank perf counts report every observed syscall type, counting window and PID coverage. "
            "The OFF diagnostic lies outside the paired population."]
    (DEST/"summary.md").write_text("\n".join(lines)+"\n")
    write(DEST/"receipt.json",dict(arms=len(rows),pairs=len(pairs),
          files={str(p.relative_to(DEST)):digest(p.read_bytes()) for p in sorted(DEST.rglob("*"))
                 if p.is_file() and p.name!="receipt.json"}))


if __name__=="__main__":
    import sys
    {"run":run,"resume":lambda:run(resume=True),"publish":publish}[sys.argv[1]]()
