"""Audit all 35 slot IDs and retain field-level changes from the previous S3c replay."""
from collections import Counter
import gzip
import json
from pathlib import Path
from src.ambit.isc_campaign_v4_analysis import VIEWS, score

HERE=Path(__file__).parent
PREVIOUS=HERE.parents[1]/"stage_f21/validation/s3c_frozen_replay/results.json"


def key(r):
    return r["question"], tuple(r["unit"]), r["view"]


def main():
    before=json.loads(PREVIOUS.read_bytes())["runs"]
    after=json.loads((HERE/"s3c.json").read_bytes())["runs"]
    changes=[]
    for a,b in zip(before,after,strict=True):
        assert (a["slot"],a["parent"],a["child"]) == (b["slot"],b["parent"],b["child"])
        old={key(r):r for r in a["rows"]}
        new={key(r):r for r in b["rows"]}
        assert new.keys()==old.keys() and len(new)==len(b["rows"])
        for k,r in new.items():
            previous=old[k]
            fields=("label","value","outcome","agreement")
            l={f:previous[f] for f in fields}
            h={f:r[f] for f in fields}
            if l!=h:
                if k[0]=="Q3":
                    cause="Transitive child credit changes AMBIT or the comparison against AMBIT."
                elif k[0]=="Q1" and k[1][0]==b["parent"]:
                    cause="The recorded rank-zero LAMMPS argv names the seed script."
                else:
                    cause="The retained bind map equates both spellings of the same Q1 input."
                changes.append(dict(slot=b["slot"],key=k,before=l,after=h,cause=cause))
        full=new["Q3",(b["child"],"creating-call"),"AMBIT"]
        assert full["value"]==a["historical_q3"]["value"] and full["outcome"]=="correct"
    raw=json.loads(gzip.decompress((HERE/"campaign25.json.gz").read_bytes()))
    ref=json.loads(gzip.decompress((HERE.parent/"scorer_v3/scenarios-rescore.json.gz").read_bytes()))["rows"]
    native_differences=[]
    native_only=[]
    shared=Counter()
    for r,s in zip(raw,ref,strict=True):
        predicted={(p["question"],json.dumps(p["unit"]),p["view"]):p for p in r["projection"]}
        family=s["scenario"]
        mapped=set()
        for u in s["units"]:
            q, legacy_key = u["question"],u["unit"]
            candidates=[n for n in r["units"] if n["question"]==q]
            if q=="Q1":
                job, step, rank, operand=legacy_key[0].split("/")
                operand="forcing" if family in {"S2","S2b"} else operand
                target=[job,step,int(rank),operand]
            elif q=="Q3" and family=="S4":
                target=[{"0":"A","1":"B"}[legacy_key[0]]]
            else:
                target=legacy_key
            source=next((n for n in candidates if n["unit"]==target),None)
            if source:
                mapped.add((q,json.dumps(target)))
            for v in VIEWS:
                old=u["views"].get(v,{})
                new=(source or {}).get("views",{}).get(v,{})
                left=[old.get("label","unknown"),old.get("value")]
                right=[new.get("label","unknown"),new.get("value")]
                if source is not None and left==right:
                    continue
                cause={"Q5":"Scenario requires a complete per-job inventory; campaign reports individual observations.",
                       "Q3":"Campaign reports allocations and login execs; the scenario requests the child edge or detached download.",
                       "Q1":("Scenario asks stale/current generation; campaign asks path and location."
                             if family in {"S2","S2b"} else
                             "Scenario asks for preparation origin; campaign also returns a path and V2 can observe the open."),
                       "Q2":"File-lineage candidate or decision differs."}[q]
                native_differences.append(dict(case=r["case"],question=q,unit=legacy_key,view=v,
                    campaign_unit=target if source else None,scenario=left,campaign=right if source else None,cause=cause))
        native_only.extend(dict(case=r["case"],question=n["question"],unit=n["unit"])
                           for n in r["units"] if (n["question"],json.dumps(n["unit"])) not in mapped)
        native_only.extend(dict(case=r["case"],**item) for item in r["other_units"])
        units=[]
        for u in s["units"]:
            views={}
            for v in VIEWS:
                p=predicted[u["question"],json.dumps(u["unit"]),v]
                views[v]=dict(label=p["label"],value=p["value"],evidence=[{"file":"campaign25.json.gz","case":r["case"]}])
            units.append(dict(u,views=views))
        l=score(s["units"])["rows"]
        h=score(units)["rows"]
        for a,b in zip(l,h,strict=True):
            for field in ("question","unit","view","label","value","outcome","agreement"):
                assert a[field]==b[field], (r["case"],a,b)
            shared[a["outcome"]]+=1
    assert len(raw)==25 and len(after)==10
    (HERE/"native-schema-differences.json.gz").write_bytes(gzip.compress(json.dumps(dict(
        differences=native_differences,campaign_only=native_only),sort_keys=True).encode(),mtime=0))
    (HERE/"audit.json").write_text(json.dumps(dict(scenario25_outcomes=shared,scenario25_view_units=sum(shared.values()),
        historical_s3c_agree=len(after),s3c_previous_rows=sum(len(r["rows"]) for r in before),
        s3c_changed=changes),indent=1)+"\n")


if __name__=="__main__":
    main()
