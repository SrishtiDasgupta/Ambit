"""Audit four published counts. Does not import scoring or attribution code."""
import bisect
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
OUT=HERE/"reconciliation"
LAM=BASE/"final_lammps/all-slots"
UID=39200065
GROUPS={("open",6),("open",2),("connect",2)}
hashes={}

def read(path):
    if path not in hashes:
        hashes[path]=hashlib.sha256(path.read_bytes()).hexdigest()
    if path.suffix==".csv":
        with path.open() as f:return list(csv.DictReader(f))
    if path.name.endswith(".jsonl.gz"):
        return stream(path)
    with (gzip.open if path.suffix==".gz" else open)(path,"rt") as f:return json.load(f)

def stream(path):
    with gzip.open(path) as f:
        for line in f: yield json.loads(line)

def save(name,fields,rows):
    with (OUT/name).open("w",newline="") as f:
        w=csv.writer(f,lineterminator="\n");w.writerow(fields.split());w.writerows(rows)

def key(r):
    return r["host"],r["boot"],r["pid"],r.get("birth")

def classify(r,image):
    target=r.get("path") or r.get("address") or ""
    if target.startswith("/run/ambit-provider/") and r["operation"] in ("connect","shutdown"):
        return "provider socket operation"
    if target in ("/etc/profile","/etc/bash.bashrc","/etc/bashrc") or target.startswith("/etc/profile.d/") or target.endswith(("/.bashrc","/.profile","/.bash_profile")):
        return "shell startup file access"
    if "/ambit-site-runtime/hermes/" in image:return "Hermes runtime executable"
    if "/ambit-site-runtime/hermes/" in target:return "Hermes runtime path access"
    if "/lmod/" in image:return "Lmod executable"
    if image.rsplit("/",1)[-1] in ("bash","sh","dash"):return "shell executable, phase unspecified"
    if image.rsplit("/",1)[-1] in ("slurmstepd","slurmd"):return "Slurm daemon executable"
    if image!="unknown":return "other identified executable"
    return "unidentified executable"

def main():
    OUT.mkdir(exist_ok=True)
    ledger=read(BASE/"final_gr4j/final-replay/ledger.json")
    outside=Counter(); failures=defaultdict(Counter); calls_group=defaultdict(Counter)
    details={}; jobs=[]; wrong=[]; native=set(); all_calls=set()
    # Multiple reason rows of one class, if present, must be summed.
    expected_out=Counter()
    for r in read(HERE/"unresolved_operations.csv"):
        if r["class"]=="outside-scope":expected_out[r["slot"]]+=int(r["records"])
    for item in ledger:
        if item["population"]!="LAMMPS":continue
        slot=item["slot"]; package=LAM/slot
        path=HERE/"cache"/item["output"]; replay=read(path)
        assert hashes[path]==item["sha256"]
        rows=replay["questions"]["rows"]
        q3={r["unit"][0]:r for r in rows if r["question"]=="Q3" and r["view"]=="V4"}
        all_calls.update((slot,c) for c in q3)
        native.update((slot,c) for c,r in q3.items() if r["outcome"]=="wrong")
        graph={r["job_key"]["job_id"]:r["call"] for r in replay["job_graph"]["owners"]}
        reported=defaultdict(set)
        for call,r in q3.items():
            value=r["value"] or {}
            for k in ("submissions","allocations"):
                for j in value.get(k) or []: reported[j["job"]].add(call)
        member=defaultdict(dict)
        for n,r in enumerate(read(package/"review-components.jsonl.gz"),1):
            comp=r["component"];v=r["view"];call=r["unit"][0]
            if comp.startswith("membership of submitted job "):
                member[comp.split()[-1]][v]=r
            if r["question"]=="Q3" and v=="V4" and r["outcome"]=="wrong":
                wrong.append([slot,call,comp,q3[call]["outcome"],json.dumps(r["expected"]),json.dumps(r["observed"]),r.get("verdict_basis") or "see component evidence",f"{slot}/review-components.jsonl.gz:{n}"])
        for j in read(package/"metrics.json")["accounting"]:
            a=member[j].get("AMBIT",{});v=member[j].get("V4",{})
            jobs.append([slot,j,graph.get(j,""),"|".join(sorted(reported[j])),a.get("unit",[""])[0],
                         a.get("verdict_basis") or ("independent" if a.get("outcome")!="no witness" else "no witness"),
                         a.get("outcome","absent"),v.get("outcome","absent"),
                         "|".join(sorted(r["unit"][0] for r in rows if r["question"]=="Q3" and r["view"]=="AMBIT"
                                         and isinstance(r["value"],dict) and any(t["job"]==j for t in (r["value"].get("submissions") or []))))])
        p=package/"operations.jsonl.gz"
        images=defaultdict(set)
        for r in read(p):
            if r.get("birth") is not None and r["operation"] in ("process_exec","exec") and r.get("filename"):
                images[key(r)].add((r["at"],r["filename"]))
        sequences={k:sorted(v) for k,v in images.items()}
        for r in stream(p):
            is_out=r.get("unresolved_class")=="outside-scope"
            group=(r["operation"],r.get("errno"))
            is_fail=r.get("call") and r.get("attribution")=="unique" and r.get("success") is False and group in GROUPS
            if not (is_out or is_fail):continue
            image=r.get("filename") if r["operation"] in ("exec","process_exec") else None
            if not image and r.get("birth") is not None:
                seq=sequences.get(key(r),[])
                idx=bisect.bisect_right(seq,(r["at"],chr(0x10ffff)))
                if idx and (idx==1 or seq[idx-2][0]!=seq[idx-1][0] or seq[idx-2][1]==seq[idx-1][1]):
                    image=seq[idx-1][1]
            image=image or "unknown"
            if is_out:
                reason="outside observed UID" if r.get("uid") is not None and r.get("uid")!=UID else "controller outside worker jobs"
                if reason.startswith("controller"):assert r["host"]=="white-lion-login" and not r.get("job")
                outside[slot,reason,classify(r,image)]+=1
            if is_fail:
                call=r["call"];target=r.get("path") if group[0]=="open" else r.get("address")
                k=(*group,image,target or "(not exported)")
                failures[k][slot,call]+=1
                calls_group[group][slot,call]+=1
                details.setdefault(k,r["id"])
    by_slot=Counter()
    for (s,_,_),n in outside.items():by_slot[s]+=n
    assert by_slot==expected_out
    save("outside.csv","slot frozen_reason descriptive_subclass records",([*k,n] for k,n in sorted(outside.items())))
    save("failures.csv","operation errno executable target records distinct_calls max_in_one_call example_record",([*k,sum(v.values()),len(v),max(v.values()),details[k]] for k,v in sorted(failures.items())))
    save("failure-groups.csv","operation errno calls_with_group calls_total records exactly_once_calls min_in_affected_call max_in_affected_call",([*k,len(v),len(all_calls),sum(v.values()),sum(n==1 for n in v.values()),min(v.values()),max(v.values())] for k,v in sorted(calls_group.items())))
    save("wrong.csv","slot call published_component replay_whole_verdict expected observed verdict_basis published_row",wrong)
    save("jobs.csv","slot job replay_AMBIT_graph_owner replay_V4_Q3_calls membership_witness_call basis published_AMBIT_membership published_V4_membership replay_AMBIT_Q3_submission_calls",jobs)
    assert native=={(s,c) for s,c,comp,*_ in wrong if comp=="login executions"}
    ref=read(LAM/"aggregate-verdicts.csv")
    assert len(wrong)==sum(int(r["count"]) for r in ref if r["population"]=="scheduled" and r["view"]=="V4" and r["question"]=="Q3" and r["component"]!="whole answer" and r["verdict"]=="wrong")
    totals=read(HERE/"trees_summary.csv")
    for v in ("AMBIT","V4"):
        target=next(int(r["total_call_memberships"]) for r in totals if r["population"]=="LAMMPS" and r["view"]==v and r["metric"]=="credited_jobs")
        assert target==sum(bool(j[2]) if v=="AMBIT" else len(j[3].split("|")) if j[3] else 0 for j in jobs)
    fref=read(HERE/"failed_ops.csv")
    for (op,e),v in calls_group.items():
        subset=[r for r in fref if r["operation"]==op and r["outcome"]==f"errno={e}"]
        assert len(subset)==len(v) and sum(int(r["records"]) for r in subset)==sum(v.values())
    save("inputs.csv","path sha256",([p.relative_to(BASE),h] for p,h in sorted(hashes.items())))

if __name__=="__main__":main()
