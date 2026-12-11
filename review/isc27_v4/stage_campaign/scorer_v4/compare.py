"""Express the historical questions over campaign-reader operations; compare after replay."""
import gzip
import json
from collections import Counter
from pathlib import Path

from src.ambit.isc_campaign_v4_analysis import VIEWS
from src.ambit.isc_view_first_test import translate_path

OUT = Path(__file__).parent
UNKNOWN = ("unknown", None)


def projected(case, units, ops, calls, folder):
    """Historical questions include freshness, preparation and detached file creation."""
    family = case["scenario"]
    rows = []
    def add(q,key,view,label,value):
        rows.append(dict(question=q,unit=key,view=view,label=label,value=value))
    def keys(q):
        return [r for r in units if r["question"]==q]
    for u in keys("Q2"):
        for v in VIEWS:
            a = u["views"].get(v,{})
            add("Q2",u["unit"],v,a.get("label","unknown"),a.get("value"))
    if family in {"S1","S3"}:
        for j in ([case["job_id"]] if family=="S1" else [case["parent"],case["child"]]):
            for v in VIEWS:
                add("Q5",[j],v,*UNKNOWN)  # No independent exhaustive inventory in these fixtures.
    if family=="S1":
        launch=json.loads((folder/"launch.json").read_bytes())
        for u in keys("Q1"):
            job,step,rank,day=u["unit"]
            for v in VIEWS:
                a=u["views"].get(v,{})
                val=a.get("value")
                label=a.get("label","unknown")
                if isinstance(val,dict):
                    origin=val["origin"]
                    # The frozen scenario asks for the preparation, beyond the
                    # container path observable in V2. V4 includes launch binds.
                    if v=="V2":
                        label,origin=UNKNOWN
                    elif v=="V4" and label=="resolved":
                        path=translate_path(val["path"],launch["binds"])
                        assert str(Path(path).parent)==case["preparation"]["staged_path"]
                    val=origin
                add("Q1",["/".join(map(str,u["unit"]))],v,label,val)
    if family in {"S2","S2b"}:
        # Fixed source-version windows describe two writes to the same pathname.
        # Require a producer and reader of the same object on the same host/boot.
        for place in case["placement"]:
            host,rank=place["host"],place["rank"]
            stage=case["node_truth"][host]
            reader=[o for o in ops if o["operation"]=="open" and o["job"]==place["job_id"]
                    and o["step"]=="0" and o["rank"]==rank and o["host"]==host and o["success"]
                    and o["host_path"]==stage["path"] and o["read"] and o["object_id"]]
            versions=set()
            for row in ops:
                if (row["operation"]!="open" or row["job"]!=stage["job_id"] or row["host"]!=host
                    or not row["success"] or not row["mutation"] or row["host_path"]!=stage["path"]
                    or not row["object_id"]):
                    continue
                if not any(r["boot"]==row["boot"] and r["object_id"][-3:]==row["object_id"][-3:]
                           and row["returned_at"]<r["at"] for r in reader):
                    continue
                for kind,start,end in [("current",stage["staging_before"],stage["staging_after"]),
                                       ("stale",(stage.get("seed") or {}).get("before"),(stage.get("seed") or {}).get("after"))]:
                    if start and start["boot_id"]==row["boot"] and start["time_ns"]<=row["at"]<=row["returned_at"]<=end["time_ns"]:
                        versions.add(kind)
            launch = json.loads((folder/"members-launch.json").read_bytes())
            assert launch["worker"][-1] == "/node-inputs/" + Path(stage["path"]).name
            for v in VIEWS:
                answer=UNKNOWN
                if v in {"V1","V4"}:
                    answer=("declared","current")
                elif v=="AMBIT" and len(versions)==1:
                    answer=("resolved",next(iter(versions)))
                add("Q1",[f'{place["job_id"]}/0/{rank}/{place["member"]}'],v,*answer)
    if family=="S3":
        q3,=keys("Q3")
        for v in VIEWS:
            allocations=(q3["views"].get(v,{}).get("value") or {}).get("allocations",[])
            ids=[j["job"] for j in allocations]
            answer=("resolved",ids) if case["child"] in ids else UNKNOWN
            add("Q3",q3["unit"],v,*answer)
    if family=="S4":
        download=case["download"]
        paths={f["path"] for f in download["files"]}
        writes=[op for op in ops if op["operation"]=="open" and op["job"] is None and op["success"]
                and op["flags"]&64 and op["host_path"] in paths and op["pid"]==download["begin"]["pid"]
                and op["boot"]==download["begin"]["boot_id"]]
        for v in VIEWS:
            owners=set()
            if v=="AMBIT":
                owners={c for w in writes for c in w["executor_calls"]}
            if v=="V4":
                owners={c for c,r in calls.items() for w in writes if r["dispatch_ns"]<=w["at"]<=r["returned_ns"]}
            for i,u in enumerate(keys("Q3")):
                c,=u["unit"]
                a=u["views"].get(v,{}).get("value",{})
                jobs=a.get("allocations",[])
                val=None
                if owners:
                    val=dict(download=c in owners,job=jobs[0]["job"] if jobs else None)
                    if jobs:
                        val["allocation"]=dict(state=jobs[0]["state"],nodes=case["accounting"]["stdout"].splitlines()[0].split("|")[4])
                add("Q3",[str(i)],v,"resolved" if val is not None else "unknown",val)
    return rows


def compare(runs, reference):
    diffs=[]
    counts=Counter()
    for run,ref in zip(runs,reference,strict=True):
        assert run["case"]==ref["case"]
        expected={(u["question"],json.dumps(u["unit"]),v):(a.get("label","unknown"),a.get("value"))
                  for u in ref["units"] for v in VIEWS for a in [u["views"].get(v,{})]}
        actual={(r["question"],json.dumps(r["unit"]),r["view"]):(r["label"],r["value"]) for r in run["projection"]}
        for k in sorted(actual.keys()|expected.keys()):
            counts[k[0]]+=1
            if actual.get(k)!=expected.get(k):
                diffs.append(dict(case=run["case"],key=k,campaign=actual.get(k),scenario=expected.get(k)))
    return dict(counts=counts,differences=diffs)
