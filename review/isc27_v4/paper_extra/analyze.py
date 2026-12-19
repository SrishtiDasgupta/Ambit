"""Summarize published decisions. No sensor, normalizer, scorer or clock conversion."""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import gzip
import hashlib
import json
import statistics

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
REPLAY = BASE / "final_gr4j/final-replay"
LAM = BASE / "final_lammps/all-slots"
SUITE = BASE / "delegation_suite"
VIEWS = ("V1", "V2", "V3", "V4", "V5-env", "V5-comment", "host/time", "AMBIT")
UNKNOWN = "unknown"
inputs = {}


def source(path):
    if path not in inputs:
        inputs[path] = hashlib.sha256(path.read_bytes()).hexdigest()
    return path


def load(path):
    with (gzip.open if path.suffix == ".gz" else open)(source(path), "rt") as stream:
        return json.load(stream)


def lines(path):
    with (gzip.open if path.suffix == ".gz" else open)(source(path), "rt") as stream:
        for line in stream:
            yield json.loads(line)


def table(path):
    with source(path).open() as stream:
        return list(csv.DictReader(stream))


def write(name, fields, rows):
    with (OUT / name).open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields.split())
        writer.writerows(rows)


def suite_rows():
    result = SUITE / "final/results"
    for rep in range(1, 6):
        suffix = {4: "-storage-resume", 5: "-worker-resume"}.get(rep, "")
        path = result / ("suite-measured-fairness-48b35446" + suffix)
        main = load(path / f"repetition-{rep}/report.json")
        g = load(result / f"suite-g-qualification-66215928-rep-{rep}/report.json")
        assert main["passed"] and g["passed"]
        rows = main["verdicts"] + g["arms"]["tagged"]
        rows += load(SUITE / f"window_h/results/repetition-{rep}/tagged/verdicts.json")
        for arm in ("untagged", "tagged"):
            rows += load(SUITE / f"composite_nested_shared_path/results/repetition-{rep}/{arm}/matrix.json")
        for row in rows:
            if row["view"] in VIEWS:
                yield row.get("unit", row.get("question")), row["view"], row["verdict"].replace(" ", "_")


def ratio(a, b):
    return a / b if b else ""


def coverage(count):
    fields = "applicable answered correct wrong no_answer resolved_unadjudicated no_independent_adjudication_confirmed independence_unclassified not_applicable answered_over_applicable correct_over_applicable"
    def values(c):
        yes = c["correct"] + c["wrong"]
        n = yes + c["unknown"] + c["resolved"]
        return [n, yes, c["correct"], c["wrong"], c["unknown"], c["resolved"],
                c["no_independent_truth"], c["independence_unclassified"], c["not_applicable"], ratio(yes,n), ratio(c["correct"],n)]
    summary = defaultdict(Counter)
    long = []
    for pop in ("suite", "LAMMPS", "GR4J"):
        questions = sorted({q for p, q, v in count if p == pop})
        if pop != "suite":
            questions = sorted(set(questions) | {"Q8"})
        for q in questions:
            for v in VIEWS:
                c = count[pop,q,v]
                summary[pop,v].update(c)
                long.append([pop,q,v,*values(c), "published" if c else "no published rows"])
    write("coverage.csv","population question view "+fields+" availability",long)
    write("coverage_summary.csv","population view "+fields,([*k,*values(v)] for k,v in summary.items()))


def new_tree():
    return dict(jobs=set(), steps=set(), hosts=set(), processes=set(), partial_pid=False,
                ops=Counter(), kinds=Counter(), exits={}, times={}, q5=Counter())


def observed_ops(path, trees, statuses, causes, failed, post_ids, lineage_objects):
    for r in lines(path):
        status, op = r["attribution"], r["operation"]
        if r["id"] in lineage_objects:
            lineage_objects[r["id"]] = r.get("nfs_identity") or [r["host"], r["boot"], r.get("object_id")]
        statuses[status] += 1
        call = r.get("call")
        if not call or status != "unique":
            causes[r.get("unresolved_class","unspecified"),r.get("missing_edge") or "unspecified"] += 1
            continue
        t = trees["AMBIT",call]
        t["hosts"].add(r["host"])
        if r.get("birth") is None:
            t["partial_pid"] = True
        else:
            t["processes"].add((r["host"],r["boot"],r["pid"],r["birth"]))
        outcome = "unknown"
        if r.get("success") is True:
            outcome = "success"
        elif r.get("success") is False:
            outcome = "errno="+str(r.get("errno","unknown"))
            failed[call,op,outcome] += 1
        t["ops"][op,outcome] += 1
        t["kinds"][op] += 1
        if r.get("job") and r.get("step") is not None:
            t["steps"].add(str(r["job"])+"."+str(r["step"]))
        if r["host"] == "white-lion-login":
            if op == "exit":
                t["exits"][r["boot"]] = max(r["at"],t["exits"].get(r["boot"],0))
            if r["id"] in post_ids.get(call,()):
                t["kinds_post"] = t.get("kinds_post",0) + 1
                t["times"][r["boot"]] = min(r["at"],t["times"].get(r["boot"],r["at"]))


def main():
    ledger = load(REPLAY/"ledger.json")
    cohort = [r for r in ledger if r["population"] in ("LAMMPS","GR4J")]
    assert Counter(r["population"] for r in cohort) == {"LAMMPS":10,"GR4J":10}
    operation_rows = []
    q7_failures = Counter()
    count = defaultdict(Counter)
    for question, view, outcome in suite_rows():
        assert outcome in ("not_applicable","unknown","wrong","correct")
        count["suite",question,view][outcome] += 1
    post = defaultdict(lambda:defaultdict(set))
    for pop,path in [("LAMMPS",BASE/"offline_dec18/mechanisms/units.jsonl"),
                     ("GR4J",REPLAY/"analysis/mechanism-units.jsonl")]:
        for r in lines(path):
            if r["view"] == "AMBIT" and r["mechanism"] == "post-return execution":
                post[pop,100+int(r["slot"])][r["unit"]].update(r["post_return_events"])
    prevalence = {r["slot"]:r for r in table(REPLAY/"analysis/prevalence.csv")}
    step_table = table(LAM/"step-inventory.csv")
    lineage = table(LAM/"lineage.csv")
    trees_out, failures, deps, reaches, fractions, inventories, op_totals, attributed_kinds = [],[],[],[],[],[],[],[]
    mechanisms, withheld = Counter(), Counter()
    summary = defaultdict(lambda:defaultdict(list))
    for item in cohort:
        slot,pop = item["slot"],item["population"]
        number = int(slot.split("-")[-1])
        path = OUT/"cache"/item["output"]
        data = load(path)
        assert inputs[path] == item["sha256"] and item["reader"]=="73d4baa7"
        rows = data["questions"]["rows"]
        assert len(rows)==item["question_rows"]
        trees = defaultdict(new_tree)
        calls = {r["unit"][0] for r in rows if r["question"]=="Q3"}
        graph = data["job_graph"]
        owners = {r["job_key"]["job_id"]:r["call"] for r in graph["owners"]}
        for job,call in owners.items():
            trees["AMBIT",call]["jobs"].add(job)
        found = defaultdict(set)
        receipt_calls = set()
        launch_steps = defaultdict(set)
        q7 = {}
        for r in rows:
            q,v,u,val = r["question"],r["view"],r["unit"],r["value"]
            for ref in r["evidence"]:
                if isinstance(ref,dict) and ref.get("file")=="operator/events.jsonl" and ref.get("field")=="call":
                    receipt_calls.add(ref["message"])
            c=count[pop,q,v]
            c[r["outcome"]]+=1
            # The replay does not classify the independence of every unknown.
            if r["outcome"]!="not_applicable":
                if r["outcome"]=="resolved":
                    c["no_independent_truth"]+=1
                elif r["outcome"]=="unknown" or q=="Q3":
                    c["independence_unclassified"]+=1
            if q=="Q3" and isinstance(val,dict):
                for record in (val.get("submissions") or [])+(val.get("allocations") or []):
                    job=record["job"]
                    found[v].add(job)
                    if v=="V4":
                        trees[v,u[0]]["jobs"].add(job)
            if q=="Q7" and u[1]=="submission call" and isinstance(val,str):
                q7[v,u[0]]=val
            if q=="Q2" and val is True and v in ("AMBIT","V4") and u[0]!=u[1]:
                deps.append([pop,slot,v,"Q2",u[0],u[1],u[2],json.dumps(u[3]),"ordering not explicit in native verdict",json.dumps(r["evidence"],separators=(",",":"))])
        for r in rows:
            v,u,val=r["view"],r["unit"],r["value"]
            if r["question"]=="Q7" and u[1]=="observed failures" and isinstance(val,list) and v in ("AMBIT","V4"):
                for entry in val:
                    if isinstance(entry,dict):
                        q7_failures[pop,slot,v,u[0],q7.get((v,u[0]),UNKNOWN),
                                    entry.get("operation",UNKNOWN),entry.get("errno",UNKNOWN)]+=1
            if r["question"]=="Q5" and v in ("V4","AMBIT") and isinstance(val,dict) and (v,u[0]) in q7:
                t=trees[v,q7[v,u[0]]]
                if "raw" in val:
                    t["q5"]["raw"]+=val["raw"]
                    t["q5"]["categories"]+=1
        for b in data["bindings"]:
            edge,job,status=b.get("edge","E1"),b["job"],b["status"]
            if edge=="E1-guard":
                continue
            if status=="unique":
                if edge=="step":
                    for call in b["calls"]:
                        launch_steps[call].add(job+"."+str(b["step"]))
                source_name={"E1":"sbatch capture","step":"srun receipt","allocation":"launcher receipt (allocation)"}[edge]
                mechanisms[pop,edge,source_name]+=1
            elif (edge=="E1" or edge=="allocation") and job in owners:
                continue  # another successful path established this edge
            else:
                reasons={x[0].get("reason","unspecified") for x in b.get("results",[]) if x}
                if not reasons and edge=="E1" and pop=="LAMMPS" and number==111:
                    pending=load(LAM/slot/"ownership-sources.json")["acknowledged_pending_srun"]
                    if job in pending:
                        reasons.add("pending srun, no allocation receipt before grant")
                withheld[pop,edge,"; ".join(sorted(reasons)) or status]+=1
        statuses, causes, failed = Counter(),Counter(),Counter()
        markers=post[pop,number]
        has_ops=pop=="LAMMPS"
        clocks={}
        accounting=set()
        metrics={}
        if has_ops:
            package=LAM/slot
            lineage_objects = {r[k]:None for r in lineage if int(r["slot"])==number-100 for k in ("write","read") if r[k]}
            observed_ops(package/"operations.jsonl.gz",trees,statuses,causes,failed,markers,lineage_objects)
            sched=load(package/"scheduler.json")
            for line in sched["steps"]:
                cols=line.split("|")
                clocks[cols[0]]=cols[6:8]
                if "." not in cols[0]: accounting.add(cols[0])
            metrics=load(package/"metrics.json")["views"]
            for r in step_table:
                if int(r["slot"])==number-100 and r["view"]=="V4" and r["reported_call"]:
                    trees["V4",r["reported_call"]]["steps"].add(r["step"])
            for r in lineage:
                if int(r["slot"])!=number-100 or r["view"] not in ("AMBIT","V4") or not r["producer"] or not r["consumer"]:continue
                writer,reader=json.loads(r["producer"]),json.loads(r["consumer"])
                if writer and reader and writer[1]!=reader[1]:
                    deps.append([pop,slot,r["view"],"declared artifact",writer[1],reader[1],reader[0],
                                 json.dumps(lineage_objects[r["read"]]) if r["view"]=="AMBIT" and lineage_objects[r["read"]] and lineage_objects[r["read"]]==lineage_objects[r["write"]] else (r["artifact"] if r["view"]=="V4" else UNKNOWN),
                                 "Slurm End/Start" if r["read"].split("/")[0]!=r["write"].split("/")[0] else "same host",r["write"]+" -> "+r["read"]])
            for (call,op,outcome),n in failed.items():
                failures.append([pop,slot,"AMBIT",call,op,outcome,n])
            for (cl,reason),n in causes.items():
                attributed_kinds.append([pop,slot,cl,reason,n])
        for call,steps in launch_steps.items():
            trees["AMBIT",call]["steps"].update(steps)
        p=prevalence[slot]
        for v in VIEWS:
            numbered={r["step"] for r in step_table if int(r["slot"])==number-100 and r["view"]==v and r["reported_call"]}
            known=v in ("V1","V2","V3","V4","AMBIT")
            job_count=UNKNOWN
            if v in metrics and has_ops:
                job_count=len(set(metrics[v]["job_ids"]) & accounting)
            inventories.append([pop,slot,v,p["jobs"],job_count,len(found[v]) if known else "",p["steps"],p["numbered_steps"],
                                len(numbered) if has_ops and known else (0 if known and int(p["numbered_steps"])==0 else UNKNOWN),
                                len(found[v] & {j["job_id"] for j in graph["jobs"]}) if known else UNKNOWN])
        op_totals.append([pop,slot,*[statuses[k] if has_ops else UNKNOWN for k in ("unique","unresolved","ambiguous")]])
        for call in sorted(calls):
            for view in ("AMBIT","V4"):
                t=trees[view,call]
                direct=has_ops and view=="AMBIT"
                values=[len(t["jobs"]),len(t["steps"]) if direct or has_ops else UNKNOWN,
                        len(t["hosts"]) if direct else UNKNOWN,len(t["processes"]) if direct else UNKNOWN,
                        sum(t["ops"].values()) if direct else UNKNOWN]
                trees_out.append([pop,slot,view,call,UNKNOWN,*values,t["partial_pid"] if direct else UNKNOWN,
                                  t["q5"].get("raw",""),json.dumps(dict(t["kinds"]),sort_keys=True) if direct else UNKNOWN])
                for field,value in zip(("credited_jobs","observed_steps","observed_hosts","identified_processes","operations"),values):
                    if value!=UNKNOWN:
                        summary[pop,view][field].append(value)
                if direct:
                    for (op,outcome),n in t["ops"].items():
                        operation_rows.append([pop,slot,view,call,op,outcome,n])
            t=trees["AMBIT",call]
            if call not in markers and not t["jobs"] and not launch_steps[call]:continue
            intervals={k:clocks.get(k,[UNKNOWN,UNKNOWN]) for k in sorted(t["jobs"]|launch_steps[call])}
            lower=[(t["exits"][boot]-ns)/1e9 for boot,ns in t["times"].items() if t["exits"].get(boot,0)>=ns]
            reaches.append([pop,slot,call,json.dumps(sorted(t["jobs"])),json.dumps(sorted(launch_steps[call])),
                            len(markers.get(call,())),json.dumps(t["exits"]),UNKNOWN,max(lower,default=""),
                            json.dumps(intervals,sort_keys=True),UNKNOWN])
        post_count=sum(t.get("kinds_post",0) for t in trees.values())
        fractions.append([pop,slot,statuses["unique"] if has_ops else UNKNOWN,UNKNOWN,UNKNOWN,
                          post_count if has_ops else UNKNOWN,ratio(post_count,statuses["unique"]) if has_ops else UNKNOWN])
        mechanisms[pop,"call","distinct dispatch references in replay answers"]+=len(receipt_calls)
        if has_ops:
            mechanisms[pop,"fork","credited fork observations"]+=sum(t["kinds"]["fork"] for (v,c),t in trees.items() if v=="AMBIT")
    for pop in ("GR4J","LAMMPS"):
        for edge,source_name in [("executor","dispatch-to-executor binding"),("task","task notice in slurmstepd"),("batch","batch-script start from slurmstepd")]:
            mechanisms[pop,edge,source_name]=UNKNOWN
        if pop=="GR4J":
            mechanisms[pop,"fork","credited fork observations"]=UNKNOWN
    coverage(count)
    # Compare like with like: native replay verdicts versus native published rows.
    comparison=table(REPLAY/"analysis/verdict-differences.csv")
    write("published_differences.csv","population slot question unit view before after cause",
          ([r[k] for k in ("population","slot","question","unit","view","before","after","cause")]
           for r in comparison if r["population"] in ("GR4J","LAMMPS")))
    write("job_failure_descriptions.csv","population slot view job submitting_call operation errno descriptions",([*k,n] for k,n in q7_failures.items()))
    write("trees.csv","population slot view call deepest_boundaries credited_jobs observed_steps observed_hosts identified_processes operations missing_birth q5_reported_raw_by_job operation_kinds",trees_out)
    write("trees_summary.csv","population view metric calls_with_values total_call_memberships median_per_call max_per_call",
          ([p,v,k,len(a),sum(a),statistics.median(a),max(a)] for (p,v),fields in sorted(summary.items()) for k,a in fields.items()))
    write("operation_kinds.csv","population slot view call operation outcome records",operation_rows)
    write("failed_ops.csv","population slot view call operation outcome records",failures)
    write("dependencies.csv","population slot view question writer_call reader_call reader_job identity ordering evidence",deps)
    write("mechanisms_final.csv","population edge_kind source count",([*k,v] for k,v in sorted(mechanisms.items())))
    write("withheld.csv","population binding_path recorded_reason decisions",([*k,v] for k,v in sorted(withheld.items())))
    write("unresolved_operations.csv","population slot class missing_edge records",attributed_kinds)
    write("inventory.csv","population slot view accounting_jobs found_jobs q3_reported_job_ids accounting_steps accounting_numbered_steps numbered_steps_with_call q3_inventory_overlap",inventories)
    write("operation_attribution.csv","population slot attributed unresolved ambiguous",op_totals)
    write("reach.csv","population slot call jobs launched_steps reference_post_return_execs last_observed_login_exit_ns_by_boot return_to_last_exit_s duration_lower_bound_s slurm_start_end_by_id slurm_relative_to_return",reaches)
    write("reach_fractions.csv","population slot attributed_records timed_after_return fraction_after_return known_post_return_login_exec_records post_return_fraction_lower_bound",fractions)
    write("reach_summary.csv","population selected_calls measured_durations median_s q1_s q3_s max_s",
          ([p,sum(r[0]==p for r in reaches),0,UNKNOWN,UNKNOWN,UNKNOWN,UNKNOWN] for p in ("GR4J","LAMMPS")))
    write("inputs.csv","file sha256",([p.relative_to(BASE),h] for p,h in sorted(inputs.items())))


if __name__=="__main__":
    main()
