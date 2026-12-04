"""Reconcile the frozen PETSc campaign with sealed journals and historical Slurm."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import tarfile
from collections import Counter
from datetime import datetime
from pathlib import Path

SNAP = Path("review/isc27_evidence_snapshot")
HOME = re.compile(r"/(?:nfshome|home)/user_[\w.-]+(?=/)")
IP = re.compile(r"\b(?:10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+)\b")


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k,v in x.items() if k != "reasoning_content"}
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, str):
        return IP.sub("<private-address>", HOME.sub("/nfshome/<account>", x))
    return x


def load(path):
    with gzip.open(SNAP/"exports"/(path+".gz"),"rt",encoding="utf-8") as file:
        return json.load(file)


def read_csv(path, delimiter=","):
    with path.open(newline="",encoding="utf-8") as file:
        return list(csv.DictReader(file,delimiter=delimiter))


def write_csv(path, rows):
    with path.open("w",newline="",encoding="utf-8") as file:
        writer=csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(clean(rows))


def write_json(path, data):
    text=json.dumps(clean(data),sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n"
    path.write_bytes(gzip.compress(text.encode(),compresslevel=6,mtime=0))


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def elapsed(row, end, start):
    return int((datetime.fromisoformat(row[end])-datetime.fromisoformat(row[start])).total_seconds())


def scheduler_rows(path, expected):
    rows=read_csv(path,"|")
    by={r["JobIDRaw"]:r for r in rows}
    keys={job+suffix for job in expected for suffix in ("",".0",".batch")}
    if len(by)!=len(rows) or set(by)!=keys:
        raise ValueError(f"Slurm accounting differs from the sealed job list: {set(by)^keys}")
    out={}
    for job in expected:
        allocation,step=by[job],by[job+".0"]
        for row in (allocation,step):
            if elapsed(row,"End","Start")!=int(row["ElapsedRaw"]) or row["Suspended"]!="00:00:00":
                raise ValueError(f"Unsupported scheduler interval for {row['JobIDRaw']}")
        duration=int(allocation["ElapsedRaw"])
        cpus,nodes=int(allocation["AllocCPUS"]),int(allocation["NNodes"])
        cpu_s=int(allocation["CPUTimeRAW"])
        if cpu_s!=duration*cpus or (cpus,nodes)!=(8,4):
            raise ValueError(f"Unexpected allocation for {job}")
        out[job]=dict(queue_s=elapsed(allocation,"Start","Submit"),eligible_wait_s=elapsed(allocation,"Start","Eligible"),
            job_s=duration,step_s=int(step["ElapsedRaw"]),cpu_s=cpu_s,node_s=duration*nodes,
            allocation_source=allocation,step_source=step)
    return out


def journal(path, inventory):
    if digest(path)!=inventory[str(path)]:
        raise ValueError(f"Journal digest differs for {path}")
    docs={}
    responses=[]
    with tarfile.open(path) as a:
        for member in a:
            n=member.name
            if not member.isfile() or not n.endswith(".json"):
                continue
            if re.fullmatch(r"journal/provider-[^/]+/response.json", n):
                row=json.load(a.extractfile(member))
                responses.append(dict(member=n, finish_reason=row.get("finish_reason"),
                    tool_calls=(row.get("assistant_message") or {}).get("tool_calls", [])))
                continue
            if re.search(r"/(?:timeline/\d+|provider-error-[^/]+|hermes-outcome|trial-begin|trial-end|prompt|inventory|solver|scientific-verdict|staged-object|accounting|request|result|submit-intent)\.json$",n) and not re.search(r"/provider-[^/]+/",n):
                docs[n]=json.load(a.extractfile(member))
    timeline={v["api_request_id"]:v["sequence"] for n,v in docs.items()
              if "/timeline/" in n and v["event"]=="provider-request"}
    errors=[]
    for n,v in docs.items():
        if "/provider-error-" in n:
            errors.append(dict(member=n,status_code=v.get("status_code"),retry_count=v.get("retry_count"),
                request_index=v.get("api_request_id","").rsplit(":",1)[-1],
                timeline_sequence=timeline.get(v.get("api_request_id"))))
    begin=docs["journal/trial-begin.json"]; end=docs["journal/trial-end.json"]
    if begin["boot_id"]!=end["boot_id"]:
        raise ValueError("Invalid trial elapsed scope")
    seconds=round((end["observed_boottime_ns"]-begin["observed_boottime_ns"])/1e9,6)
    return docs,errors,seconds,responses


def terminal_calls(docs):
    calls=[]
    for name,value in docs.items():
        if not re.fullmatch(r"journal/call-[^/]+/request.json",name):
            continue
        base=name.removesuffix("request.json")
        result=docs.get(base+"result.json",{})
        calls.append(dict(sequence=value["sequence"],call=value["call_id"],command=value["command"],
                          request=name,result=base+"result.json" if result else None,
                          exit_code=result.get("exit_code"),reply=result.get("output"),
                          intent=docs.get(base+"submit-intent.json")))
    return sorted(calls,key=lambda c:c["sequence"])


def export(destination, accounting):
    manifest=[r for r in read_csv(SNAP/"COHORT_MANIFEST.csv") if r["workflow"]=="heat" and r["population"]=="primary"]
    inventory={r["source_path"]:r["sha256"] for r in read_csv(SNAP/"ARTIFACT_MANIFEST.csv")}
    histories=load("workflows/heat/history/history.json")["trials"]
    iterations=load("validation/isc-petsc-iterations-v1-final/results.json")["jobs"]
    rq1=load("accounting/rq1.json")
    rq3=load("accounting/rq3.json")["trials"]
    expected={j["job"] for r in manifest for j in histories[r["trial_id"]]["jobs"]}
    if len(manifest)!=20 or len(expected)!=15:
        raise ValueError("Unexpected frozen campaign population")
    scheduler=scheduler_rows(accounting,expected) if accounting is not None else {}
    ablation=[r for r in load("attribution/paired-answers.json")["rows"] if r["workflow"]=="heat" and r["eligible"]]
    operations={r["trial_id"]:[] for r in manifest}
    with gzip.open(SNAP/"exports/workflows/heat/table/operations.jsonl.gz","rt") as file:
        for line in file:
            item=json.loads(line)
            if item["trial"] in operations:
                operations[item["trial"]].append(item)
    trials,jobs,details=[],[],{}
    for r in manifest:
        key=r["trial_id"]; short=key.split("/")[-2].rsplit("-",1)[-1].upper()
        hist=histories[key]; obs=rq1["trials"][key]["metrics"]
        root=Path(r["trial_evidence"])
        replay=root/"campaign-replay.json"
        if digest(replay)!=inventory[str(replay)]:
            raise ValueError(f"Replay differs from frozen inventory for {key}")
        raw=json.loads(replay.read_bytes())
        docs,errors,controller_s,responses=journal(root/"agent-records.tar.gz",inventory)
        calls=terminal_calls(docs)
        cases={c["job"]:c for c in raw["outcome"]["cases"]}
        if set(cases)!={j["job"] for j in hist["jobs"]}:
            raise ValueError(f"Checker and history job populations differ for {key}")
        count=len(cases)
        witness_records=[]
        for j in hist["jobs"]:
            job=j["job"]; c=cases[job]; it=iterations[job]; step=scheduler.get(job,{})
            if step:
                raw_lines=c["accounting"]["stdout"].splitlines()
                for kind in ("allocation_source","step_source"):
                    v=step[kind]
                    if not any(line.split("|")[:3]==[v["JobIDRaw"],v["State"],v["ExitCode"]] for line in raw_lines):
                        raise ValueError(f"Scheduler states disagree for {v['JobIDRaw']}")
            science=c["science"] or {}
            solve=science.get("solver",{})
            selected=j["selected"]["solve"]
            opens=[e for e in obs["seed_opens"]["entries"] if e["job"]==job]
            if solve and solve["iterations"]!=it["value"]:
                raise ValueError(f"Iteration mismatch for {job}")
            flat=dict(trial=short,profile=r["profile"],block=r["block"],job=job,grid=c["grid"],selected_route=selected["route"],
                realized_seed_source=(j["use"] or {}).get("solve",{}).get("seed"),scheduler_state=j["scheduler"],
                scientific_verdict="pass" if science.get("passed") else "fail" if science else "no numerical output",
                independently_checked=c["checker_agreement"],seed_opens=c["whole_seed_opens"],
                accepted_iterations=it["value"],iteration_basis=it["basis"],relative_residual=science.get("relative_residual"),
                relative_solution_error=science.get("relative_solution_error"),numerical_convergence=science.get("converged"),
                solver_phase_s=solve.get("solver_seconds"),queue_s=step.get("queue_s"),job_s=step.get("job_s"),
                scientific_step_s=step.get("step_s"),allocated_cpu_seconds=step.get("cpu_s"),
                allocated_node_seconds=step.get("node_s"),checker_source=str(replay))
            if isinstance(flat["seed_opens"],int) and len(opens)!=flat["seed_opens"]:
                raise ValueError(f"Seed open count differs for {job}")
            jobs.append(flat)
            witness_records.append(dict(measurements=flat,history=j,independent_check=science,
                archived_checker_verdict=c["online_verdict"],solver_operands=c["scientific_argv"],initial=c["initial"],
                seed_native_occurrences=opens,examined_rank_count=c["rank_coverage"],iterations=it,scheduler=step))
        received_429=[e for e in errors if e["status_code"]==429]
        provider=json.loads(r["provider_status"])
        terminal_429="429 Too Many Requests" in (provider.get("error") or "")
        if terminal_429 and not received_429:
            raise ValueError(f"No durable 429 receipt for {key}")
        stage="none"
        if terminal_429:
            stage="after scientific activity" if count else "before any tool dispatch"
            if not count and (calls or len(received_429)!=1 or received_429[0]["request_index"]!="1" or received_429[0]["retry_count"]!=0):
                raise ValueError(f"Unexpected early provider failure for {key}")
            if count:
                last=received_429[-1]["timeline_sequence"]
                accepted_calls={j["call"] for j in hist["jobs"]}
                final_sequences=[v["sequence"] for n,v in docs.items() if "/timeline/" in n and
                    v["event"]=="tool-return" and v.get("call_id") in accepted_calls]
                if not final_sequences or last is None or max(final_sequences)>=last:
                    raise ValueError(f"Cannot locate 429 after accepted-job returns for {key}")
        elif provider.get("state")=="failed":
            stage="other provider/session error after job" if count else "other early provider/session error"
        amounts={v:obs[v]["total"] for v in ("logical_copy_bytes","seed_opens","accepted_solve_iterations")}
        if amounts["accepted_solve_iterations"]!=sum(iterations[j]["value"] for j in cases):
            raise ValueError(f"Iteration total differs for {key}")
        totals={field:sum(scheduler[j][field] for j in cases) if not cases or scheduler else None
                for field in ("job_s","step_s","cpu_s","node_s","queue_s")}
        trials.append(dict(trial=short,profile=r["profile"],block=r["block"],closure=r["closure"],science=r["scientific_verdict"],
            policy_verification=r["policy_verification"],provider_stage=stage,provider_error=provider.get("error"),
            provider_requests=sum("/timeline/" in n and v["event"]=="provider-request" for n,v in docs.items()),
            elapsed_controller_s=controller_s,accepted_jobs=count,**amounts,
            job_s=totals["job_s"],scientific_step_s=totals["step_s"],allocated_cpu_seconds=totals["cpu_s"],
            allocated_node_seconds=totals["node_s"],queue_s=totals["queue_s"],
            plan_sha256=r["plan_sha256"],checker_source=str(replay)))
        receipt_pattern=re.compile(r"/(?:staged-object|accounting|scientific-verdict)\.json$")
        receipt_extracts={n:v for n,v in docs.items() if receipt_pattern.search(n)}
        details[key]=dict(assignment=r,objective=docs.get("journal/prompt.json"),inventory=docs.get("journal/inventory.json"),
            history=hist,jobs=witness_records,observables=obs,attempt_activity=rq3[key],provider_outcome=provider,
            provider_errors=errors,provider_tool_responses=responses,terminal_calls=calls,ordinary_receipts=receipt_extracts,
            operations=operations[key],journal=dict(path=str(root/"agent-records.tar.gz"),sha256=inventory[str(root/"agent-records.tar.gz")]))
    pairs=[p for p in rq1["comparisons"] if p["workflow"]=="heat"]
    write_csv(destination/"petsc_review_trials.csv",trials)
    write_csv(destination/"petsc_review_jobs.csv",jobs)
    write_json(destination/"petsc_review_histories.json.gz",details)
    write_json(destination/"petsc_review_matched_arms.json.gz",pairs)
    write_json(destination/"petsc_review_ablation.json.gz",ablation)
    print(f"{len(trials)} assignments, {len(jobs)} accepted jobs, {len(pairs)} one-rule pairs")
    print(Counter(r["provider_stage"] for r in trials))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--accounting",type=Path)
    args=parser.parse_args()
    if not args.destination.is_dir():
        parser.error("destination must already exist")
    export(args.destination,args.accounting)
