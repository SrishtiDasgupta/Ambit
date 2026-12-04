"""Read the NOAA operational export and pinned journals; write review tables."""
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIT = HERE
from recount import export, journal, load, seconds

FOCAL = {"RM204", "RM214", "RM217", "RM213"}


def csv_file(name, rows):
    with (HERE/name).open("w", newline="") as f:
        writer=csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def review_trial(trial, history, operations):
    record=Path(trial["evidence"]["journal"])
    with record.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==trial["evidence"]["sha256"]["journal"]
    raw=journal(record)
    start=raw["journal/trial-begin.json"]
    replay=load(trial["evidence"]["replay"])["cases"]["agent"]
    timeline=sorted(((p,v) for p,v in raw.items() if re.search(r"/timeline/\d+\.json$",p)),key=lambda t:t[1]["sequence"])
    tool_returns={}
    requests=[]
    unmatched=[]
    for p,v in timeline:
        kind=v["event"]
        if kind=="tool-return" and v.get("call_id"):
            tool_returns[v["call_id"]]=(p,v)
        if kind=="provider-request":
            request="journal/"+v["source"]
            visible={m["tool_call_id"]:m["content"] for m in raw[request]["messages"] if m["role"]=="tool" and m.get("tool_call_id")}
            requests.append((v["api_request_id"],request,visible))
        if kind=="tool-return" and not v.get("call_id") and v.get("source"):
            returned="journal/"+v["source"]
            payload=raw[returned]
            unmatched.append(dict(member=p,event="tool-return without dispatch",source=returned,
                elapsed_s=seconds(start,v["witness"]),args=payload.get("args"),reply=payload.get("result")))
        if kind in {"guard-refusal","foreground-argument-refusal","provider-error"}:
            unmatched.append(dict(member=p,event=kind,reason=v.get("reason"),
                                  elapsed_s=seconds(start,v["witness"]),source=v.get("source")))
    calls=[]
    for member,request in raw.items():
        if not re.search(r"/call-[^/]+/request.json$",member):
            continue
        base=member.removesuffix("request.json")
        cid=request["call_id"]
        reply=raw[base+"result.json"]
        receipt=raw.get(base+"submission.json",{}).get("receipt",{})
        found=tool_returns.get(cid)
        command=request["command"]
        reason=None
        if reply["exit_code"]!=0:
            text=reply["output"]
            if receipt.get("stage")=="application-validation":
                reason="application-validation"
            elif "sbatch requires its own terminal call" in text or "unsupported command separator or redirection" in text:
                reason="terminal syntax"
            elif "No such file or directory" in text and "invocation-" in text:
                reason="invocation missing"
            elif "File exists" in text and "invocation-" in text:
                reason="invocation name exists"
            elif receipt.get("job_id"):
                reason="job returned failure after acceptance"
            else:
                reason="other tool failure"
        operands=raw.get(base+"submit-intent.json",{}).get("application")
        invalid_day=re.search(r"unexpected oisst input operand for (\d{4}-\d{2}-\d{2})", reply["output"]) if reason=="application-validation" else None
        rejected_operand=operands[int(invalid_day[1][-2:])] if invalid_day and operands else None
        sent=[dict(api=req_id.rsplit(":",1)[-1],source=source,content=msgs[cid])
              for req_id,source,msgs in requests if cid in msgs]
        if found:
            event=found[1]
            return_s=seconds(start,event["witness"])
        else:
            return_s=None
        calls.append(dict(sequence=request["sequence"],call_id=cid,command=command,exit_code=reply["exit_code"],
            reply=reply["output"],reason=reason,application_operands=operands,rejected_operand=rejected_operand,
            result=base+"result.json",request=member,return_elapsed_s=return_s,
            first_provider_request_with_reply=sent[0] if sent else None,
            last_provider_request_with_reply=sent[-1] if sent else None,
            return_member=("journal/"+found[1]["source"]) if found else None))
    calls.sort(key=lambda c:c["sequence"])
    job_details=[]
    for j in trial["jobs"]:
        base=j["evidence"].removesuffix("slurm/accounting.json")
        plan=raw[base+"slurm/input-plan.json"]
        history_job=next(h for h in history["jobs"] if h["job"]==j["job"])
        assert len(plan)==8
        brackets=trial["worker_native_windows"]["worker_image_proxy_connects_with_transfer"]["ranks"]
        ranks=[r for r in brackets if r["job"]==j["job"]]
        stderr=raw.get(base+"work/slurm.stderr","")
        refusal=next((line for line in stderr.splitlines() if "Tunnel connection failed: 403 Forbidden" in line),None)
        trigger_call=next(c for c in calls if c["call_id"]==history_job["call"])
        call_order={c["call_id"]:c["sequence"] for c in calls}
        prepared_before=sorted({x["date"] for x in trial["prepared"] if x["verified_input"] and call_order[x["call"]]<trigger_call["sequence"]})
        checker=next(row["independent_check"] for row in replay["jobs"] if row["job_id"]==j["job"])
        job_details.append(dict(job=j["job"],prepared_before=prepared_before,
            independent_check=checker,blocking_submit_s=j["blocking_submit_component_s"],job_state=j["slurm"],plan=plan,
            plan_member=base+"slurm/input-plan.json",independent_pass=j["science_pass"],stderr_line=refusal,
            stderr_member=j["refusal_evidence"],rank_receipts=j["ranks"],rank_lifetimes=ranks,
            application_seconds=[r["application_seconds"] for r in j["ranks"]],
            selected_by_call=history_job["call"],verified_use=history_job["use"],
            site_policy=next((v for k,v in history["policy"]["jobs"].items() if str(k)==j["job"]),None)
                        if isinstance(history["policy"]["jobs"],dict) else history["policy"]["jobs"]))
    focal_inputs=[]
    if trial["trial"] in FOCAL:
        for obj in sorted(trial["prepared"],key=lambda p:p["date"]):
            name=obj["object"]["name"]
            date=obj["date"]
            component=obj["source"].removesuffix("staged-object.json")
            source_argv=raw[component+"begin.json"]["argv"]
            archive_url=next(x["archive"] for x in raw["journal/inventory.json"]["objects"] if x["name"]==name)
            call=next(c for c in calls if c["call_id"]==obj["call"])
            use_job=next((j for j in history["jobs"] if j["science"]=="pass"),None)
            rank=int(date[-2:])-1
            links=[link for link in use_job["preparation_links"] if link["prepared"]==obj["history_occurrence"]] if use_job else []
            opens=[operations[link["observed"]] for link in links]
            worker=next((r for r in trial["worker_archive_acquisitions"] if r["date"]==date),None)
            job=next((j for j in trial["jobs"] if j["science_pass"]),None)
            rank_receipt=next((r for r in job["ranks"] if r["rank"]==rank),None) if job else None
            if rank_receipt:
                w=raw[rank_receipt["source"]]
                assert w["days"][0]["sha256"]==obj["digest"] and w["input_object_bytes"][date]==obj["bytes"]
            if opens:
                assert len(opens)==1 and opens[0]["rank"]==rank and opens[0]["item"]==date
            focal_inputs.append(dict(trial=trial["trial"],date=date,filename=name,bytes=obj["bytes"],sha256=obj["digest"],operation=obj["operation"],
                source=source_argv[-2] if obj["operation"]=="cp" else archive_url,
                login_stage="/stage/"+name,backing_path=obj["object"]["path"],
                dev=obj["object"]["dev"],inode=obj["object"]["inode"],worker_stage_operand="/job-inputs/"+name,
                final_use=obj["final_use"],final_source=w["input_sources"][date] if rank_receipt else None,
                final_resource=archive_url if worker else "/job-inputs/"+name if opens else None,
                latest_job=job["job"] if job else None,rank=rank if rank_receipt else None,
                host=rank_receipt["host"] if rank_receipt else None,pid=w["process_begin"]["pid"] if rank_receipt else None,
                step=w["step_id"] if rank_receipt else None,
                prepare_call=call["sequence"],component=obj["ordinal"],stage_receipt=obj["source"],
                worker_receipt=rank_receipt["source"] if rank_receipt else None,
                preparation_occurrence=obj["history_occurrence"],native_open=opens[0]["id"] if opens else None,
                worker_archive_receipt=worker["source"] if worker else None, journal=str(record)))
    output=dict(trial=trial["trial"],profile=trial["profile"],journal=str(record),
        prompt_member="journal/prompt.json",initial_inventory=raw["journal/inventory.json"],
        terminal_calls=calls,foreground_provider_events=unmatched,jobs=job_details,
        provider_outcome={k:v for k,v in raw["journal/hermes-outcome.json"].items() if k in {"completed","failed","error","failure_reason","final_response"}},
        harness=replay["cost"]["harness"],counts={k:replay["cost"][k] for k in (
            "provider_requests","model_proposals","backend_attempts","site_dispatches","site_submission_calls",
            "scheduler_intents","application_rejections")})
    return output,focal_inputs


def main():
    data=load(AUDIT/"operational-evidence.json")
    histories=export("workflows/noaa/history/history.json")["trials"]
    with (AUDIT/"trials.csv").open(newline="") as f:
        rows={r["trial"]:r for r in csv.DictReader(f)}
    operations={}
    import gzip
    with gzip.open("review/isc27_evidence_snapshot/exports/workflows/noaa/table/operations.jsonl.gz","rt") as f:
        for line in f:
            op=json.loads(line)
            if op["trial"].removesuffix("/agent").split("-")[-1].upper() in FOCAL:
                operations[op["id"]]=op
    results=[]
    inputs=[]
    jobs=[]
    for trial in data["trials"]:
        key=trial["trial"]
        history=histories["ambit-worker-profiles-noaa-"+key.lower()+"/agent"]
        reviewed,records=review_trial(trial,history,operations)
        results.append(reviewed)
        inputs.extend(records)
        r=rows[key]
        count=Counter(c["reason"] for c in reviewed["terminal_calls"] if c["reason"])
        accepted=[j for j in reviewed["jobs"] if j["independent_pass"]]
        r.update(terminal_calls=len(reviewed["terminal_calls"]),refused_terminal_syntax=count["terminal syntax"],
            missing_named_invocation=count["invocation missing"],existing_named_invocation=count["invocation name exists"],
            rejected_login_stage_operand=sum((c["rejected_operand"] or "").startswith("/stage/") for c in reviewed["terminal_calls"]),
            final_source_by_date=json.dumps({d:s for j in accepted for d,s in (j["verified_use"] or {}).items()},sort_keys=True),
            **reviewed["counts"], **{k:reviewed["harness"][k] for k in
            ("hash_reads","hash_bytes_read","checker_verdicts","accounting_returns","worker_probe_returns")})
        for j in reviewed["jobs"]:
            roles=Counter(j["plan"].values())
            jobs.append(dict(trial=key,profile=trial["profile"],job=j["job"],state=j["job_state"],
                scientific_pass=j["independent_pass"],project_dates=roles["project"],
                staged_dates=roles["staged"],archive_dates=";".join(d for d,mode in j["plan"].items() if mode=="archive"),prepared_dates_before_job=";".join(j["prepared_before"]),
                refusal=j["stderr_line"],rank_application_end_receipts=len(j["rank_receipts"]),
                exec_to_exit_windows=sum(x["duration_s"] is not None for x in j["rank_lifetimes"]),
                plan_member=j["plan_member"],stderr_member=j["stderr_member"],journal=reviewed["journal"]))
    csv_file("trial-comparison.csv",list(rows.values()))
    csv_file("input-lineage.csv",inputs)
    csv_file("job-evidence.csv",jobs)
    (HERE/"journal-evidence.json").write_text(json.dumps(results,indent=2,sort_keys=True)+"\n")
    print(f"{len(results)} trials, {len(jobs)} accepted jobs, {len(inputs)} input records including RM213")


if __name__=="__main__":
    main()
