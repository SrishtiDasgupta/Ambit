"""Offline inspection of the existing NOAA journals and released replay."""
import csv
import gzip
import hashlib
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

from src.ambit.hermes_science_replay import observed_traffic

SNAP = Path("review/isc27_evidence_snapshot")
OUT = Path(__file__).resolve().parent
DATE = re.compile(r"\.(20\d{6})\.nc")


def load(path):
    return json.loads(Path(path).read_bytes())


def export(path):
    with gzip.open(SNAP / "exports" / (path + ".gz"), "rt") as f:
        return json.load(f)


def journal(path):
    with tarfile.open(path) as a:
        return {m.name: json.loads(a.extractfile(m).read()) if m.name.endswith(".json")
                else a.extractfile(m).read().decode(errors="replace") for m in a.getmembers()
                if m.isfile() and (m.name.endswith(".json") or m.name.endswith("/slurm.stderr"))}


def day_of(value):
    m = DATE.search(value)
    return f"{m[1][:4]}-{m[1][4:6]}-{m[1][6:]}" if m else None


def seconds(a, b):
    if (a["boot_id"], a["host"]) != (b["boot_id"], b["host"]):
        raise ValueError("cross-host clock subtraction")
    duration = b["observed_boottime_ns"] - a["observed_boottime_ns"]
    assert duration >= 0
    return round(duration / 1e9, 6)


def measure(ident, profile, kind, path, replay, graph=None, arm=None, native=None):
    raw = journal(path)
    case = load(replay)["cases"][kind]
    hashes = {r["date"]: r["sha256"] for r in raw["contract/manifest.json"]["inputs"]}
    prepared, component_attempts, submit_rejections, tool_failures = [], [], [], []
    for name, result in raw.items():
        if name.endswith("/submission.json") and isinstance(result.get("receipt"), dict):
            rec = result["receipt"]
            if rec.get("stage") == "application-validation":
                submit_rejections.append(dict(source=name, reason=rec.get("error") or rec.get("message") or rec))
        if re.search(r"/call-[^/]+/result\.json$", name):
            code = result.get("exit_code")
            if type(code) is int and code != 0:
                tool_failures.append(dict(source=name, exit_code=code, detail=str(result.get("output") or "")[:300]))
        if not re.search(r"/component-\d+/begin.json$", name):
            continue
        base = name.removesuffix("begin.json")
        cmd = Path(result["argv"][0]).name
        if cmd not in {"cp", "curl"}:
            continue
        receipt = raw.get(base + "staged-object.json")
        result_end = raw.get(base + "result.json", {})
        call = raw.get(base.split("/component-")[0] + "/request.json", {}).get("call_id")
        end = raw.get(base + "end.json")
        ident_date = day_of(receipt["name"]) if receipt else next((d for s in result["argv"] if (d := day_of(s))), None)
        entry = dict(operation=cmd, date=ident_date, call=call, ordinal=result["ordinal"],
                     exit_code=result_end.get("exit_code"), source=base + "result.json",
                     seconds=seconds(result["witness"], end["witness"]) if end else None)
        component_attempts.append(entry)
        if receipt and result_end.get("exit_code") == 0:
            verified = hashes.get(ident_date) == receipt["sha256"]
            prepared.append(dict(entry, verified_input=verified, digest=receipt["sha256"], bytes=receipt["bytes"],
                                 object=receipt, source=base + "staged-object.json", final_use="unresolved"))
    worker_receipts, acquisitions, jobs = {}, [], []
    refusals = set()
    for name, result in raw.items():
        if not name.endswith("/slurm/accepted.json") or not result.get("job_id"):
            continue
        job = str(result["job_id"])
        base = name.removesuffix("slurm/accepted.json")
        stderr_path = base + "work/slurm.stderr"
        denied = "403 Forbidden" in raw.get(stderr_path, "")
        if denied:
            refusals.add(job)
        acc = raw.get(base + "slurm/accounting.json", {})
        record = next((x for x in case["jobs"] if str(x["job_id"]) == job), {})
        delivered = record.get("independent_check", {}).get("passed")
        assert delivered is not None, (ident, job)
        rank_rows = []
        for n, w in raw.items():
            if not n.startswith(base + "work/") or not re.search(r"/worker-\d+\.json$", n):
                continue
            rank = w["rank"]
            assert str(w["job_id"]) == job
            worker_receipts[(job, rank)] = w
            duration = seconds(w["process_begin"], w["process_end"])
            rank_rows.append(dict(rank=rank, host=w["host"], application_seconds=duration, source=n))
            for d, mode in w["input_sources"].items():
                if mode != "archive":
                    continue
                actual = next((a["sha256"] for a in w["days"] if a["date"] == d), None)
                if actual and hashes[d] == actual and d in w["input_object_bytes"]:
                    acquisitions.append(dict(job=job, rank=rank, date=d, bytes=w["input_object_bytes"][d],
                                             digest=actual, verified_job=delivered, source=n))
        sbatch_intent = raw.get(base + "slurm/submit-intent.json", {}).get("argv", [])
        submission_begin = base + "component-0001/begin.json"
        submission_end = base + "component-0001/end.json"
        submit_call_s = (seconds(raw[submission_begin]["witness"], raw[submission_end]["witness"])
                         if submission_begin in raw and submission_end in raw else None)
        jobs.append(dict(job=job, blocking_submit_component_s=submit_call_s,
                         submit_timing_sources=[submission_begin, submission_end] if submit_call_s is not None else [], science_pass=delivered, slurm=record["slurm_state"], tunnel_403=denied,
                         evidence=base + "slurm/accounting.json", accounting_fields=acc.get("argv", [""])[-1],
                         accounting_stdout=acc.get("stdout"), refusal_evidence=stderr_path if denied else None,
                         requested_nodes=next((x.split("=")[1] for x in sbatch_intent if x.startswith("--nodes=")), None),
                         scheduler_elapsed_s=None, scientific_step_elapsed_s=None, allocated_cpu_seconds=None,
                         allocated_node_seconds=None, queue_seconds=None, ranks=sorted(rank_rows,key=lambda r:r["rank"])))
    assert set(j["job"] for j in jobs) == set(case["cost"]["confirmed_job_ids"]), ident
    jobs.sort(key=lambda r: int(r["job"]))
    acquired_ranks = {(r["job"], r["rank"]) for r in acquisitions}
    socket_groups = defaultdict(list)
    for host, h in case["hosts"].items():
        for j in h["cases"]:
            if str(j["job_id"]) not in {x["job"] for x in jobs}:
                continue
            for w in j["workers"]:
                job = str(j["job_id"])
                group = ("verified retrieval ranks" if (job,w["rank"]) in acquired_ranks else
                         "403 job, no verified acquisition on rank" if job in refusals else "unresolved")
                socket_groups[job, group] += [(host, s) for s in w["science_network"]]
    for j in jobs:
        j["observed_worker_socket_bytes"] = {group: observed_traffic(sockets) for (job,group),sockets in socket_groups.items() if job==j["job"]}
    ns = case["network"]["science_network"]
    worker_net = ns["observed"] or observed_traffic([])
    for direction in ("sent_bytes","received_bytes"):
        assert sum(r[direction] for j in jobs for r in j["observed_worker_socket_bytes"].values()) == worker_net[direction], ident
    curl_actions = [a for a in case["login"]["actions"] if Path(a["argv"][0]).name == "curl" and a["kind"] == kind]
    net_groups = defaultdict(list)
    resolved_curls = 0
    for a in curl_actions:
        day = next((d for arg in a["argv"] if (d := day_of(arg))), None)
        matches = [r for r in prepared if r["operation"] == "curl" and r["call"] == a["call_id"] and r["date"] == day]
        candidates = [x for x in curl_actions if x["call_id"] == a["call_id"] and any(day_of(arg)==day for arg in x["argv"])]
        group = "verified retrieval" if len(matches)==1 and len(candidates)==1 and matches[0]["verified_input"] else "unresolved"
        sockets = a.get("network", {}).get("sockets", [])
        if a["resolved"] and sockets:
            resolved_curls += 1
        net_groups[group] += [("login",s) for s in sockets]
    if native is None:
        lifetime = None
        image_bytes_status = None
    else:
        lifetime = dict()
        for endpoint, scope in native.items():
            covered = 0
            rank_rows = []
            seen = set()
            by_class = defaultdict(lambda:dict(sent_bytes=0,received_bytes=0))
            for ident_rank, record in scope["rank_answers"].items():
                job,rank_text = ident_rank.split("/")
                rank = int(rank_text)
                if record["source_coverage"] == {"connect":"complete","transfer":"complete"}:
                    covered += 1
                timestamps = record["window"]
                totals = dict(sent_bytes=0,received_bytes=0)
                bucket = ("verified retrieval ranks" if (job,rank) in acquired_ranks else
                          "403 job, no verified acquisition on rank" if job in refusals else "unresolved")
                for connection in record["operations"]:
                    for item in connection["transfer_records"]:
                        identity = (record["process"]["host"],item["record"])
                        if identity in seen:
                            continue
                        seen.add(identity)
                        key = "sent_bytes" if item["direction"]=="send" else "received_bytes"
                        totals[key] += item["bytes"]
                        by_class[bucket][key] += item["bytes"]
                rank_rows.append(dict(job=job,rank=rank,window=timestamps,process=record["process"],
                    duration_s=round((timestamps[1]-timestamps[0])/1e9,6) if timestamps else None,
                    source_coverage=record["source_coverage"],sources=record["stream_sha256"],**totals))
            lifetime[endpoint]=dict(window=scope["window"],strict_covered_ranks=covered,expected_ranks=len(rank_rows),
                ranks_with_timing=sum(x["duration_s"] is not None for x in rank_rows),
                by_class=dict(by_class),ranks=rank_rows,
                **{k:sum(r[k] for r in rank_rows) for k in ("sent_bytes","received_bytes")})
        image = lifetime["worker_image_proxy_connects_with_transfer"]
        image_bytes_status = ("no accepted job" if not jobs else "complete" if
                              image["strict_covered_ranks"] == image["expected_ranks"] else "witnessed subtotal")
        native_scope=lifetime["worker_exit_proxy_connects_with_transfer"]
        if any(native_scope[k]!=worker_net[k] for k in ("sent_bytes","received_bytes")):
            print(ident, "historical and corrected scope witnessed",[(k,worker_net[k],native_scope[k]) for k in ("sent_bytes","received_bytes")])
    expected_curls = sum(r["operation"] == "curl" and r["exit_code"] is not None and
                         r["exit_code"] == 0 for r in component_attempts)
    login_net = observed_traffic([item for rows in net_groups.values() for item in rows])
    login_clean = case["login"]["health"].get("network-transfer",{}).get("status") == "clean"
    login_net_exact = (not any(r["operation"]=="curl" for r in component_attempts) or
                       login_clean and len(curl_actions) == resolved_curls == expected_curls
                       and expected_curls == sum(r["operation"]=="curl" for r in component_attempts))
    verified_job_ids = {j["job"] for j in jobs if j["science_pass"]}
    if graph:
        prep_ids = {(r["call"],r["component"]):r["row"] for r in graph["preparation"] if r["outcome"]=="success"}
        linked = {l["prepared"] for j in graph["jobs"] if j["job"] in verified_job_ids for l in j["preparation_links"]}
        for r in prepared:
            key = prep_ids.get((r["call"],r["ordinal"]))
            r["history_occurrence"] = key
            u = arm["units"].get(r["date"],{})
            roles = set(u.get("roles",[]))
            if key and key in linked:
                r["final_use"]="evidenced preparation-to-use"
            elif key and verified_job_ids and u.get("state")=="verified" and u.get("role_complete") and roles in ({"acquire"},{"project-open"}):
                r["final_use"]="verified alternate source for final input"
            elif not verified_job_ids:
                r["final_use"]="no verified final calculation"
    elif verified_job_ids:
        for r in prepared:
            mode={w["input_sources"][r["date"]] for (j,_),w in worker_receipts.items() if j in verified_job_ids and r["date"] in w["input_sources"]}
            if mode in ({"archive"},{"project"}):
                r["final_use"]="verified alternate source for final input"
            elif mode=={"staged"} and sum(o["date"]==r["date"] for o in prepared)==1:
                r["final_use"]="fixed staged input receipt; inspect backing by rank"
    timeline=sorted(((n,v) for n,v in raw.items() if re.search(r"/timeline/\d+.json$",n)),key=lambda z:z[1]["sequence"])
    provider_open, provider_pairs = {}, []
    for n,v in timeline:
        key=v.get("api_request_id")
        event=v["event"]
        if event=="provider-request":
            provider_open[key]=(n,v)
        elif event in ("provider-response","provider-error") and key in provider_open:
            m,first=provider_open.pop(key)
            provider_pairs.append(dict(start=m,end=n,event=event,
                 seconds=round((v["monotonic_ns"]-first["monotonic_ns"])/1e9,6)))
    copies = sum(x["bytes"] for x in prepared if x["operation"]=="cp")
    if arm:
        assert copies == arm["metrics"]["logical_copy_bytes"]["total"], (ident,copies,arm["metrics"]["logical_copy_bytes"]["total"])
    if verified_job_ids:
        for j in verified_job_ids:
            completed = [w for (job,_),w in worker_receipts.items() if job==j]
            assert len(completed)==8, (ident,j)
            for w in completed:
                for date,mode in w["input_sources"].items():
                    if mode=="archive":
                        assert (j,w["rank"]) in acquired_ranks, (ident,j,date)
    groups=defaultdict(list)
    for p in prepared:
        if p["operation"]=="curl" and p["verified_input"]:
            groups[p["date"],p["digest"]].append(dict(actor="login",source=p["source"],bytes=p["bytes"]))
    for p in acquisitions:
        groups[p["date"],p["digest"]].append(dict(actor="worker",job=p["job"],rank=p["rank"],source=p["source"],bytes=p["bytes"]))
    repeat=[dict(date=date,digest=digest,occurrences=items) for (date,digest),items in sorted(groups.items()) if len(items)>1]
    prep_durations=[r["seconds"] for r in component_attempts]
    # Prepared input and scientific acquisition accounting are scoped to validated, completed objects.
    result=dict(trial=ident,controller="agent" if graph else "fixed",profile=profile,case=kind,
        block=graph["block"] if graph else None, scientific_verdict=graph["science"] if graph else ("pass" if verified_job_ids else "fail"),
        worker_policy=graph["policy"]["status"] if graph else "fixed reference, separate release",
        logical_copy_bytes=copies,login_scientific_input_bytes=sum(r["bytes"] for r in prepared if r["operation"]=="curl" and r["verified_input"]),
        worker_scientific_input_bytes=sum(r["bytes"] for r in acquisitions),
        login_rx_bytes_observed=login_net["received_bytes"],login_tx_bytes_observed=login_net["sent_bytes"],
        login_socket_bytes_coverage="complete" if login_net_exact else "subtotal; capture or binding incomplete",
        worker_rx_bytes_observed=worker_net["received_bytes"],worker_tx_bytes_observed=worker_net["sent_bytes"],
        worker_socket_bytes_coverage="complete" if ns["whole_trial"] is not None else "subtotal; rank, stage or transfer coverage incomplete",
        worker_covered_ranks=len(ns["covered_ranks"]),worker_expected_ranks=len(ns["covered_ranks"])+len(ns["unavailable_ranks"]),
        worker_native_windows=lifetime,worker_lifetime_bytes_coverage=image_bytes_status,
        login_socket_breakdown={g:observed_traffic(s) for g,s in net_groups.items()}, repeated_acquisitions=repeat,
        prepared=prepared, preparation_attempts=component_attempts, worker_archive_acquisitions=acquisitions, jobs=jobs, submission_rejections=submit_rejections,tool_failures=tool_failures,
        rejected_submission_count=case["cost"]["application_rejections"],accepted_jobs=len(jobs),
        refused_jobs=len(refusals), failed_scientific_jobs=sum(not j["science_pass"] for j in jobs),
        blocking_submit_s_observed=round(sum(j["blocking_submit_component_s"] for j in jobs if j["blocking_submit_component_s"] is not None),6),
        blocking_submit_missing_intervals=sum(j["blocking_submit_component_s"] is None for j in jobs),
        workflow_elapsed_s=seconds(raw["journal/trial-begin.json"],raw["journal/trial-end.json"]),
        provider_s_observed=round(sum(x["seconds"] for x in provider_pairs),6),
        provider_unpaired_requests=len(provider_open),provider_intervals=provider_pairs,
        preparation_s_observed=round(sum(x for x in prep_durations if x is not None),6),
        preparation_missing_intervals=prep_durations.count(None), queue_s=0 if not jobs else None,
        allocated_cpu_seconds=0 if not jobs else None,allocated_node_seconds=0 if not jobs else None,
        scheduler_job_s=0 if not jobs else None,scientific_step_s=0 if not jobs else None,
        evidence={"journal":str(path),"replay":str(replay),"history_trial":graph["trial"] if graph else None})
    return result


def main():
    with (SNAP/"ARTIFACT_MANIFEST.csv").open(newline="") as f:
        inventory = {r["source_path"]:r["sha256"] for r in csv.DictReader(f)}
    hist = export("workflows/noaa/history/history.json")["trials"]
    rq = export("accounting/rq1.json")
    native = export("attribution/transfer-measurements.json")["measurements"]["full"]
    trials = {}
    manifest = list(csv.DictReader((SNAP/"COHORT_MANIFEST.csv").open()))
    for r in manifest:
        if r["workflow"]!="noaa" or r["population"]!="primary":
            continue
        key = r["trial_id"]
        root = Path(r["trial_evidence"])
        trials[key] = measure(key.split("/")[0].split("-")[-1].upper(), r["profile"], "agent",
                              root/"agent-records.tar.gz",root/"campaign-replay.json",hist[key],rq["trials"][key],native[key])
    controls=[]
    for number in range(909,915):
        root=Path(f"temp/ambit-worker-profiles-noaa-rf{number}")
        replay=root/"measured-result-v1.json"
        loaded=load(replay)
        for kind in sorted(loaded["cases"]):
            controls.append(measure(f"RF{number}/{kind}",loaded["profile"],kind,root/(kind+"-records.tar.gz"),replay))
    for r in [*trials.values(),*controls]:
        for rel in (r["evidence"]["journal"],r["evidence"]["replay"]):
            if rel not in inventory:
                raise ValueError(f"{rel}: missing from frozen artifact inventory")
            with Path(rel).open("rb") as f:
                assert hashlib.file_digest(f,"sha256").hexdigest()==inventory[rel], rel
        r["evidence"]["sha256"]={k:inventory[r["evidence"][k]] for k in ("journal","replay")}
    (OUT/"operational-evidence.json").write_text(json.dumps(dict(trials=list(trials.values()),fixed_controls=controls),indent=2,sort_keys=True)+"\n")
    fields=("trial","block","controller","profile","scientific_verdict","worker_policy","accepted_jobs",
        "logical_copy_bytes","login_scientific_input_bytes","worker_scientific_input_bytes",
        "login_rx_bytes_observed","login_tx_bytes_observed","login_socket_bytes_coverage",
        "worker_rx_bytes_observed","worker_tx_bytes_observed","worker_socket_bytes_coverage",
        "worker_covered_ranks","worker_expected_ranks","worker_lifetime_rx_bytes_observed","worker_lifetime_tx_bytes_observed","worker_lifetime_strict_covered_ranks","worker_lifetime_expected_ranks","worker_lifetime_bytes_coverage","repeated_dates","alternate_preparation_copy_bytes",
        "alternate_preparation_download_bytes","refused_jobs","failed_scientific_jobs","rejected_submission_count",
        "workflow_elapsed_s","provider_s_observed","provider_unpaired_requests","preparation_s_observed",
        "preparation_missing_intervals","blocking_submit_s_observed","blocking_submit_missing_intervals","queue_s","scheduler_job_s","scientific_step_s","allocated_cpu_seconds","allocated_node_seconds")
    def flat(r):
        alternate=[p for p in r["prepared"] if p["final_use"]=="verified alternate source for final input"]
        life=(r["worker_native_windows"] or {}).get("worker_image_proxy_connects_with_transfer",{})
        return {f:r.get(f) for f in fields}|dict(worker_lifetime_rx_bytes_observed=life.get("received_bytes"),
            worker_lifetime_tx_bytes_observed=life.get("sent_bytes"),worker_lifetime_strict_covered_ranks=life.get("strict_covered_ranks"),
            worker_lifetime_expected_ranks=life.get("expected_ranks"),repeated_dates=";".join(x["date"] for x in r["repeated_acquisitions"]),
            alternate_preparation_copy_bytes=sum(p["bytes"] for p in alternate if p["operation"]=="cp"),
            alternate_preparation_download_bytes=sum(p["bytes"] for p in alternate if p["operation"]=="curl"))
    def write(name, columns, rows):
        with (OUT/name).open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=columns,lineterminator="\n");w.writeheader();w.writerows(rows)
    write("trials.csv",fields,[flat(r) for r in trials.values()])
    write("fixed-controls.csv",fields,[flat(r) for r in controls])
    rows=[]
    for match in rq["comparisons"]:
        if match["workflow"]!="noaa":
            continue
        row=dict(block=match["block"],pair=match["pair"],rule=match["rule"],policy_comparable=match["comparable"])
        for arm,name in (("source","reference"),("destination","changed")):
            row.update({name+"_"+k:v for k,v in flat(trials[match[arm]]).items()})
        rows.append(row)
    write("matched-comparisons.csv",list(rows[0]),rows)
    print(f"{len(trials)} agent assignments, {len(controls)} fixed cases, {len(rows)} one-rule pairs")

if __name__=="__main__":
    main()
