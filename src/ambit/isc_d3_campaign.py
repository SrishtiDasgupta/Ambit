"""Run and publish the fixed single-node RF914 NOAA comparisons."""
from __future__ import annotations

import gzip
import io
import json
from pathlib import Path
import tarfile
import time

from . import isc_e2_campaign as e2
from .isc_d3_offline import DEST, WORK, digest, write
from .isc_e2_report import allocation, distribution
from .isc_perf_p3b import steal

NODES = tuple(f"white-lion-node{i}" for i in range(1,4))
HOSTS = [e2.HOSTS[0], *NODES]
PACKAGE = "d31"
UNITS = 4_569_000
SEED = "obs-live-e2-d3-anchor"


def schedule():
    for block in range(3):
        for node in NODES[block:] + NODES[:block]:
            for member, mode in enumerate(("off","default","default","off")):
                yield node, block, member, mode


def package():
    original = e2.WORK / "workload-c03.tar.gz"
    parent_record = e2.DEST / "frozen-work.json"
    frozen = json.loads(e2.subprocess.check_output(
        ["git","show","31f69359:"+str(parent_record)]))
    if digest(original.read_bytes()) != frozen["package_sha256"]:
        raise ValueError("original NOAA package digest differs")
    paths = {"isc_e2_site_job.py":"isc_e2_site_job.py", "isc_e2_site_check.py":"isc_e2_site_check.py",
             "noaa/contract/science.py":"isc_e2_science.py"}
    with tarfile.open(original) as src:
        files = {m.name: src.extractfile(m).read() for m in src if m.isfile()}
    pins = json.loads(files.pop("members.sha256"))
    if set(pins) != set(files) or any(digest(raw) != pins[name] for name,raw in files.items()):
        raise ValueError("unverified parent package")
    for member, name in paths.items():
        files[member] = Path(__file__).with_name(name).read_bytes()
    manifest = json.dumps({name:digest(raw) for name,raw in files.items()},sort_keys=True).encode()
    files["members.sha256"] = manifest
    output = e2.WORK / f"workload-{PACKAGE}.tar.gz"
    with output.open("xb") as dest, gzip.GzipFile(fileobj=dest,filename="",mode="wb",mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode="w") as tar:
            for name,raw in sorted(files.items()):
                member = tarfile.TarInfo(name)
                member.mode = 0o444
                member.size = len(raw)
                tar.addfile(member,io.BytesIO(raw))
    plan = dict(package=PACKAGE, package_sha256=digest(output.read_bytes()), source_package_sha256=frozen["package_sha256"],
                manifest_sha256=digest(manifest), units=UNITS, cases=[list(s) for s in schedule()],
                changed_package_members={name:digest(files[name]) for name in paths})
    write(DEST/"frozen.json",plan)


def observe(action, session, mode, label, strict=True):
    return e2.observe(action,session,mode,label,strict=strict,hosts=HOSTS)


def reservation(action, work=WORK, minutes=420):
    with (work/f"reservation-{action}.log").open("xb") as log:
        proc=e2.subprocess.run([e2.WRAPPER,"deploy/ansible/isc_d3_reservation.yml","-e",f"d3_action={action}", "-e", f"d3_minutes={minutes}"],
                              env=dict(e2.os.environ,AMBIT_ANSIBLE_LIMIT=HOSTS[0]),
                              stdout=log,stderr=e2.subprocess.STDOUT)
    if proc.returncode:
        raise RuntimeError(f"D3 reservation {action} failed")


def scientific(slot, node, units, manifest, work=WORK):
    arguments = dict(e2_action="job",package_id=PACKAGE,route="noaa",slot=slot,units=units,
                     d3_node=node,member_manifest_sha256=manifest)
    with (work/f"{slot}.intent.json").open("x") as intent:
        json.dump(arguments,intent)
    path=e2.WORK/f"{slot}.json"
    success=e2.play("workload",arguments,f"{slot}-submit",HOSTS[:1],strict=False)
    if not success or not path.is_file():
        for attempt in range(3):
            if path.is_file() or e2.play("workload",dict(e2_action="recover",package_id=PACKAGE,slot=slot),
                                        f"{slot}-recover-{attempt}",HOSTS[:1],strict=False):
                break
            time.sleep(10)
        if not path.is_file():
            raise ValueError(f"{slot}: submission needs reconciliation")
    result=json.loads(path.read_bytes())
    if (result["slot"],result["hosts"],result["units"],result["ranks"]) != (slot,[node],units,2):
        raise ValueError("ordinary receipt disagrees with frozen assignment")
    e2.play("workload",dict(e2_action="operands",package_id=PACKAGE,slot=slot),
            f"{slot}-operands",HOSTS[:1],strict=False)
    return result


def collector_delta(before, after):
    result={}
    for role, begin in before.get("collector_cpu",{}).items():
        end=after.get("collector_cpu",{}).get(role,{})
        keys=("pid","start_ticks","hz")
        if all(end.get(key)==begin[key] for key in keys) and end["ticks"]>=begin["ticks"]:
            result[role]=(end["ticks"]-begin["ticks"])/begin["hz"]
        else:
            result[role]=None
    return result


def measure(node, block, member, mode, manifest, *, qualification=False, poll100=False, work=WORK):
    key=f'{node[-1]}-{block}-{member}'
    tag="d3c" if poll100 else "d3"
    slot=f'{"pilot" if qualification else "arm"}-{tag}-{key}'
    session=f'obs-live-e2-{"p100-" if poll100 else ""}{tag}-{"q" if qualification else "m"}{key}'
    row=dict(slot=slot,node=node,block=block,member=member,mode=mode,diagnostics=[])
    if mode=="default":
        observe("start",session,mode,slot+"-start")
    try:
        row["before"],_=observe("before",session,mode,slot+"-before")
        row["ordinary"]=scientific(slot,node,25_000 if qualification else UNITS,manifest, work)
        row["after"],errors=observe("after",session,mode,slot+"-after",strict=False)
        row["diagnostics"].extend(errors)
    finally:
        if mode=="default":
            observe("rollback",session,mode,slot+"-restore")
    inputs=e2.WORK/f"{slot}.operands.json"
    if inputs.is_file():
        ranks=json.loads(inputs.read_bytes())["ranks"]
        row["ranks"]=[{k:r[k] for k in ("rank","host","body_ns","operand","matched_export") if k in r} for r in ranks]
    if mode=="default":
        row["health"],errors=observe("health",session,mode,slot+"-health",strict=False)
        row["diagnostics"].extend(errors)
    write(work/f"{slot}.json",row)
    print(slot,mode,row["ordinary"].get("job"),row["ordinary"].get("science",row["ordinary"].get("error")),flush=True)
    return row


def verify_control(row):
    declared=("process","success","filesystem","network-dns","network-connect")
    ordinary=row["ordinary"]
    if (not ordinary.get("science",{}).get("passed") or allocation(ordinary)!=[row["node"]]
            or len(row.get("ranks",[]))!=2 or len({r.get("operand") for r in row["ranks"]})!=2
            or not all(r.get("matched_export") for r in row["ranks"]) or row["diagnostics"]):
        raise ValueError(f'{row["slot"]}: single-node science or observer control failed')
    if row["mode"]=="default":
        for host in HOSTS:
            before,after=row["before"][host],row["after"][host]
            counts=collector_delta(before,after)
            if set(counts)!=set(declared) or any(v is None for v in counts.values()):
                raise ValueError(f"{host}: missing collector CPU qualification")
            health=row["health"][host]
            if not health["terminal"]["capture_lifecycle_complete"]:
                raise ValueError(f"{host}: capture qualification failed")


def run():
    plan=json.loads((DEST/"frozen.json").read_bytes())
    if (digest((e2.WORK/f"workload-{PACKAGE}.tar.gz").read_bytes())!=plan["package_sha256"]
            or [list(cell) for cell in schedule()]!=plan["cases"] or any(WORK.glob("*.intent.json"))):
        raise ValueError("campaign already used or frozen design changed")
    site=e2.specs()
    if not all(site.get(host) for host in HOSTS):
        raise ValueError("missing E2 site witness")
    e2.play("capture",dict(action="stage",session=SEED,mode="default",label="d3-stage"),"d3-stage",HOSTS)
    e2.play("workload",dict(e2_action="install",package_id=PACKAGE,package_sha256=plan["package_sha256"]),
            "d3-package",HOSTS[:1])
    reservation("reserve")
    selected=False
    try:
        states,_=observe("anchor-state",SEED,"default","d3-anchor-before")
        if {s["state"] for s in states.values()} != {"original"}:
            raise ValueError("expected original hook on all D3 guests")
        observe("start",SEED,"default","d3-anchor-start")
        selected=True
        observe("stop",SEED,"default","d3-anchor-idle")
        for node in NODES:
            for i,mode in enumerate(("off","default")):
                verify_control(measure(node,0,i,mode,plan["manifest_sha256"],qualification=True))
        for node,block,member,mode in schedule():
            measure(node,block,member,mode,plan["manifest_sha256"])
    finally:
        if selected:
            observe("rollback",SEED,"default","d3-anchor-restore")
            observe("baseline",SEED,"default","d3-anchor-verified")
        reservation("release")


def publish():
    records,pairs=[],[]
    evidence=DEST/"runs"
    evidence.mkdir(exist_ok=True)
    for node,block,member,mode in schedule():
        slot=f"arm-d3-{node[-1]}-{block}-{member}"
        raw=(WORK/f"{slot}.json").read_bytes()
        row=json.loads(raw)
        ordinary=row["ordinary"]
        if (row["node"],row["block"],row["member"],row["mode"])!=(node,block,member,mode):
            raise ValueError("run disagrees with assigned slot")
        result=dict(slot=slot,node=node,block=block,member=member,mode=mode,job=ordinary["job"],
                    error=ordinary.get("error"),science=ordinary.get("science"),ranks=row.get("ranks"),
                    phase_seconds=ordinary["science"]["body_ns"]/1e9 if ordinary.get("science",{}).get("passed") else None,
                    capture_status={h:v["terminal"]["capture_lifecycle_complete"] for h,v in row.get("health",{}).items()},
                    collector_cpu_seconds={},steal={},diagnostics=row["diagnostics"])
        for host in HOSTS:
            before,after=(row[k].get(host,{}) for k in ("before","after"))
            result["steal"][host]=steal(before["ticks"],after["ticks"]) if before and after else None
            result["collector_cpu_seconds"][host]=collector_delta(before,after) if before and after else None
        records.append(result)
        (evidence/f"{slot}.json.gz").write_bytes(gzip.compress(raw,mtime=0))
    for i in range(0,len(records),4):
        a,b,c,d=records[i:i+4]
        for off,on in ((a,b),(d,c)):
            x,y=off["phase_seconds"],on["phase_seconds"]
            pairs.append(dict(node=off["node"],off=off["slot"],default=on["slot"],
                              slowdown_percent=100*(y/x-1) if x and y else None))
    write(DEST/"d3b_results.json",dict(runs=records,pairs=pairs))
    lines=["# D3b single-node NOAA", "",
           "Application time is the slower of the two rank bodies. Each DEFAULT run uses its adjacent OFF partner.",
           "", "| Worker | Valid pairs | Median slowdown [Q1, Q3] |",
           "|---|---:|---|"]
    for node in NODES:
        stats=distribution([p["slowdown_percent"] for p in pairs if p["node"]==node and p["slowdown_percent"] is not None])
        detail=f'{stats["median"]:.2f}% [{stats["q1"]:.2f}, {stats["q3"]:.2f}]' if stats["n"] else "unavailable"
        lines.append(f'| {node} | {stats["n"]} | {detail} |')
    lines+=["","CPU time and steal use the before/after observer samples that bracket the submitted arm.",
            "", f'Scientific failures · {sum(r["phase_seconds"] is None for r in records)}.']
    (DEST/"d3b_summary.md").write_text("\n".join(lines)+"\n")
    for kind in ("reserve","release"):
        (DEST/f"reservation_{kind}.txt").write_text(
            "\n".join(line.rstrip() for line in (WORK/f"reservation-{kind}.log").read_text().splitlines())+"\n")
    for node in NODES:
        for i in (0,1):
            name=f"pilot-d3-{node[-1]}-0-{i}.json"
            (evidence/(name+".gz")).write_bytes(gzip.compress((WORK/name).read_bytes(),mtime=0))
    names=[p for p in DEST.rglob("*") if p.is_file() and p.name!="receipt.json"]
    write(DEST/"receipt.json",dict(arms=len(records),pairs=len(pairs),
        files={str(p.relative_to(DEST)):digest(p.read_bytes()) for p in names}))


if __name__=="__main__":
    import sys
    {"package":package,"run":run,"publish":publish}[sys.argv[1]]()
