"""Look up existing graph records by trial. Preserve native IDs, scopes and source addresses."""
import argparse
import gzip
import json
from pathlib import Path

from verify import HERE, load_export, rows


def preparation_records(history, accounting):
    links={}
    for job in history.get("jobs") or []:
        for edge in job.get("preparation_links") or []:
            links.setdefault(edge["prepared"],[]).append(dict(job=job["job"], **edge))
    result=[]
    for op in history.get("preparation") or []:
        evidence=links.get(op["row"],[])
        u=accounting["units"].get(op["item"],{})
        # This is explicitly the final dated input, never absence of all reads.
        exclusive_alternative=(accounting["workflow"]=="noaa" and op["outcome"]=="success"
            and op["operation"] in {"copy","acquire"} and u.get("state")=="verified"
            and u.get("role_complete") and set(u.get("roles",[])) in ({"acquire"},{"project-open"}))
        if evidence:
            status="evidenced preparation-to-use edge"
        elif exclusive_alternative:
            status="staged object did not supply the checked final dated input"
        else:
            status="inspect job bindings; use of this particular preparation unresolved here"
        result.append(dict(preparation=op,scope="scientific input consumption",
                           status=status,positive_links=evidence,
                           final_unit_evidence=u.get("evidence",[]) if exclusive_alternative else []))
    return result


def lookup(identifier):
    manifest=[r for r in rows("COHORT_MANIFEST.csv") if r["trial_id"]==identifier or
              r["trial_id"].partition("/")[0].rsplit("-",1)[-1].upper()==identifier.upper()]
    if len(manifest)!=1:
        raise ValueError(f"{identifier!r} matches {len(manifest)} trials")
    row=manifest[0]
    key=row["trial_id"]
    revised=row["experiment_version"]=="ensemble-archive"
    edition="ensemble-archive" if revised else row["workflow"]
    h=load_export(f"workflows/{edition}/history/history.json")["trials"][key]
    arm=load_export("accounting/rq1.json")["trials"][key]
    result=dict(manifest=row,history=h,scientific_units=arm["units"],observables=arm["metrics"],
                preparation_and_use=preparation_records(h,arm))
    if row["closure"]=="pending":
        result["graph_status"]="unstarted"
    elif revised:
        result["graph"]=load_export(f"revised-graph/{key.split('/')[0]}.json")
    else:
        result["graph"]={name:[r for r in load_export("historical-graph/"+name+".json")["rows"]
                               if r["trial"]==key] for name in ("attempts","links","retries","visits")}
        with gzip.open(HERE/"exports/historical-graph/events.jsonl.gz","rt") as f:
            result["graph"]["events"]=[r for r in map(json.loads,f) if r["trial"]==key]
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("trial")
    p.add_argument("--preparations",action="store_true",help="show preparation records and scoped use only")
    args=p.parse_args()
    result=lookup(args.trial)
    print(json.dumps(result["preparation_and_use"] if args.preparations else result,sort_keys=True,indent=2))
