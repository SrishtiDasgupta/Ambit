"""Export the requested GR4J cohort from the pinned AMBIT evidence release."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

SNAP = Path("review/isc27_evidence_snapshot")
EXPORTS = SNAP / "exports"
MEMBERS = ("m1", "m2", "m3", "m4", "mean")
METRICS = ("copied_bytes", "forcing_opens", "jobs", "forcing_archive_acquisitions",
           "forcing_archive_body_bytes", "forcing_proxy_connects", "forcing_proxy_receive_bytes",
           "forcing_proxy_receives")
HOME = re.compile(r"/nfshome/user_[A-Za-z0-9._-]+(?=/)")


def load(path):
    with gzip.open(EXPORTS / (path + ".gz"), "rt", encoding="utf-8") as file:
        return json.load(file)


def trial_key(row):
    return row["trial_id"]


def number(key):
    return key.removesuffix("/agent").rsplit("-", 1)[-1].upper()


def sanitize(value):
    if isinstance(value, dict):
        return {key: sanitize(item) for key, item in value.items() if key != "reasoning_content"}
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, str):
        return HOME.sub("/nfshome/<account>", value)
    return value


def write_json(path, data):
    text = json.dumps(sanitize(data), sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    if path.suffix == ".gz":
        path.write_bytes(gzip.compress(text.encode(), compresslevel=6, mtime=0))
    else:
        path.write_text(text, encoding="utf-8")


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sanitize(rows))


def group(rows):
    by_trial = defaultdict(list)
    for row in rows:
        by_trial[row["trial"]].append(row)
    return by_trial


def scoped_measurements(arm, pending):
    result = {}
    for metric in METRICS:
        if metric not in arm["metrics"]:
            result[metric] = dict(total=None, coverage="not part of this adapter edition", subtotal=None)
            continue
        scope = arm["metrics"][metric]
        entries = scope["entries"]
        ids = {e["id"] for e in entries}
        if len(ids) != len(entries) or sum(e["value"] for e in entries) != scope["subtotal"]:
            raise ValueError(f"{metric}: inconsistent occurrence union")
        result[metric] = dict(total=scope["total"], subtotal=None if pending else scope["subtotal"],
                              coverage=scope["coverage"], definition=scope.get("definition"),
                              window=scope.get("window"), unit=scope.get("unit"), occurrences=entries)
    return result


def job_rows(hist):
    result = []
    for job in hist["jobs"]:
        selected = sorted(job["selected"])
        successes = sorted(key for key, status in job["member_outcomes"].items() if status == "success")
        result.append(dict(job=job["job"], submitted_sequence=job["sequence"], scheduler=job["scheduler"],
            scientific_verdict=job["science"], operand=job["forcing_operand"], selected_members=";".join(selected),
            successful_members=";".join(successes), rank_ids=";".join(str(r) for r in sorted({
                a["rank"] for a in job["actors"] if a["rank"] is not None})),
            verified_source=";".join(sorted(set((job["use"] or {}).values()))),
            successful_forcing_open_ids=";".join(sorted({x["open"] for x in job["forcing_links"]})),
            verified_archive_acquisition_ids=";".join(sorted({x["acquisition"] for x in job.get("archive_links", [])}))))
    return result


def ordinary_extract(destination, rows):
    """Retain ordinary application receipts and checker evidence from custody."""
    with (SNAP/"ARTIFACT_MANIFEST.csv").open(newline="", encoding="utf-8") as file:
        inventory = {row["source_path"]: row["sha256"] for row in csv.DictReader(file)}

    def pinned(path):
        with path.open("rb") as file:
            if hashlib.file_digest(file,"sha256").hexdigest() != inventory[str(path)]:
                raise ValueError(f"{path}: artifact digest differs")

    records={}
    pattern=re.compile(r"/(?:m[1-4]-result|forcing-access|staged-object|accounting|accepted|scientific-verdict|result-receipt)\.json$")
    for row in rows:
        key=trial_key(row)
        if row["closure"]=="pending":
            records[key]=dict(state="pending",records={})
            continue
        path=Path(row["trial_evidence"])/"agent-records.tar.gz"
        pinned(path)
        captured={}
        with tarfile.open(path) as archive:
            for member in archive:
                if not member.isfile() or not pattern.search(member.name):
                    continue
                raw=archive.extractfile(member).read()
                data=json.loads(raw)
                if "/m" in member.name and isinstance(data,dict):
                    data.pop("series",None)
                captured[member.name]=dict(contents=data,original_member_sha256=hashlib.sha256(raw).hexdigest())
        qualification=Path(row["checker_artifact"])
        values={}
        if qualification.is_file() and qualification.name=="qualification.json":
            pinned(qualification)
            case=json.loads(qualification.read_bytes())["cases"][0]
            values=dict(science=case["science"],grouping_verified=case["grouping_verified"],
                         independently_completed_members=case["independently_completed_members"],
                         inputs_verified=case["inputs_verified"],source=str(qualification))
        records[key]=dict(state=row["closure"],journal=str(path),journal_sha256=inventory[str(path)],
                          records=captured,checker=values)
    write_json(destination/"ordinary-receipts.json.gz",records)


def corrected_inputs(replay, accounting):
    """Load sealed corrected arms from the normal RQ replay."""
    from src.ambit.attributed_operations import digest
    from src.ambit.study_history import Evidence
    from src.ambit.study_propagation import trial_graph

    receipt = json.loads((replay / "receipt.json").read_bytes())
    datasets = {}
    for kind in ("rq1", "rq2", "rq3"):
        raw = (replay / f"{kind}.json").read_bytes()
        if digest(raw) != receipt["products"][f"{kind}.json"]:
            raise ValueError(f"{kind}: replay product changed")
        datasets[kind] = json.loads(raw)
    evidence = replay / "revised-rebuild/evidence"
    root = replay / "revised-rebuild/workflows/ensemble"
    raw = (evidence / "campaign-lock.json").read_bytes()
    if digest(raw) != receipt["revised_rebuild_manifest_sha256"]:
        raise ValueError("corrected cohort manifest changed")
    manifest = json.loads(raw)
    inputs = Evidence(evidence, manifest["sealed"])
    history = json.loads((root / "history/history.json").read_bytes())["trials"]
    table = json.loads((root / "table/manifest.json").read_bytes())
    raw = (root / "table/operations.jsonl").read_bytes()
    if digest(raw) != table["operations_sha256"]:
        raise ValueError("corrected operation table changed")
    ops = group(json.loads(line) for line in raw.splitlines())
    extra, cpu = {}, {}
    reference_plan = "ambit-worker-profiles-ens-e332/plan.json"

    def comparable_plan(source):
        plan = json.loads(inputs.read(source))
        plan.pop("run_id")
        plan["agent_assignment"].pop("id")
        return plan

    reference = comparable_plan(reference_plan)
    for block in manifest["workflows"]["ensemble"]["blocks"]:
        for slot in block["slots"]:
            key = slot["id"]
            if slot["profile"] != "D" or slot.get("raw") is None:
                continue
            run = key.partition("/")[0]
            if comparable_plan(run + "/plan.json") != reference:
                raise ValueError(f"{run}: plan diverges from E332")
            archive = run + "/agent-records.tar.gz"
            journal = inputs.archive(archive)
            graph = trial_graph("ensemble", history[key], {e["id"]: e for e in ops.get(key, [])}, inputs,
                                list(MEMBERS), mode="full", rank={"evidence": {}, "ordinary_rank_placements": 0},
                                rank_address={})
            evidence_path = run + "/campaign-derived/qualification.json"
            replayed = json.loads((evidence / evidence_path).read_bytes())
            diagnostics = replayed["cases"][0]
            proof = json.loads(journal.get("journal/hermes-outcome.json", b"{}"))
            ordinary = {}
            for name, blob in journal.items():
                if re.search(r"/(?:m[1-4]-result|forcing-access|staged-object|transfer-intent|transfer-exit|accounting|accepted|scientific-verdict|result-receipt)\.json$", name):
                    contents = json.loads(blob)
                    contents.pop("series", None)
                    ordinary[name] = dict(contents=contents, original_member_sha256=digest(blob))
            jobs = set(table["trials"][key]["accepted_jobs"])
            if jobs:
                allocation = json.loads((accounting / f"gr4j-corrected-d-{run.rsplit('-', 1)[-1]}-sacct.json").read_bytes())
                evidence_jobs = {r.split("|", 1)[0] for r in allocation["rows"]}
                if jobs != evidence_jobs or jobs != set(allocation["job_ids"]):
                    raise ValueError(f"{run}: allocation accounting differs from accepted jobs")
                for line in allocation["rows"]:
                    row = dict(zip(allocation["fields"], line.split("|"), strict=True))
                    if int(row["ElapsedRaw"]) * int(row["AllocCPUS"]) != int(row["CPUTimeRAW"]):
                        raise ValueError(f"{run}: Slurm allocated CPU-seconds disagree")
                    cpu[row["JobIDRaw"]] = row
            extra[key] = dict(
                closure=table["trials"][key]["state"], scientific_verdict=table["trials"][key]["science"],
                provider_status=proof.get("turn_exit_reason") or ("completed" if proof.get("completed") else "unresolved"),
                policy_verification=table["trials"][key].get("policy", table["trials"][key].get("policy_status")),
                checker_artifact=evidence_path, trial_evidence=run,
                graph={kind: graph[kind] for kind in ("attempts", "retries", "links", "visits", "backend_attempts")},
                custody={name: pin for name, pin in inputs.pins.items() if name.startswith(run + "/")},
                traffic=dict(source=evidence_path, coverage=replayed["forcing_native_sources"], jobs=[
                    {k: j.get(k) for k in ("job", "source", "archive_acquisition", "forcing_native",
                                            "application_input_result", "proxy_refusal_verified", "coverage_reason")}
                    for j in diagnostics["jobs"]]),
                ordinary=dict(state=table["trials"][key]["state"], journal=archive, journal_sha256=inputs.pins[archive],
                    records=ordinary, checker={k: diagnostics[k] for k in ("science", "grouping_verified",
                    "independently_completed_members", "inputs_verified")}))
    return datasets, history, ops, extra, cpu, receipt


def export(destination, *, with_custody=False, corrected_replay=None, accounting=None):
    with (SNAP/"COHORT_MANIFEST.csv").open(newline="", encoding="utf-8") as file:
        cohort = [row for row in csv.DictReader(file) if row["workflow"] == "ensemble"]
    selected, superseded, parallel = [], [], []
    for row in cohort:
        revised = row["experiment_version"] == "ensemble-archive"
        dest = selected if revised == (row["profile"] == "D") else superseded if row["profile"] == "D" else parallel
        dest.append(row)
    order = lambda row: (row["block"], row["profile"])
    selected.sort(key=order)
    superseded.sort(key=order)
    parallel.sort(key=order)
    if len(selected)!=20 or len(superseded)!=5 or len(parallel)!=15 or Counter(r["profile"] for r in selected)!=dict.fromkeys("ABCD",5):
        raise ValueError("Frozen cohort inventory mismatch")
    population = {trial_key(row): label for rows,label in (
        (selected,"requested mixed-edition cohort"), (superseded,"superseded original D"),
        (parallel,"separate revised A/B/C")) for row in rows}
    keys = set(population)
    arms = load("accounting/rq1.json")["trials"]
    attempt_cost = load("accounting/rq3.json")["trials"]
    histories, operations, historical = {}, {}, {}
    for edition in ("ensemble", "ensemble-archive"):
        histories.update({k:v for k,v in load(f"workflows/{edition}/history/history.json")["trials"].items() if k in keys})
        table = EXPORTS/f"workflows/{edition}/table/operations.jsonl.gz"
        with gzip.open(table, "rt", encoding="utf-8") as file:
            operations.update(group(row for line in file if (row := json.loads(line))["trial"] in keys))
    for kind in ("attempts","retries","links","visits"):
        historical[kind] = group(row for row in load(f"historical-graph/{kind}.json")["rows"] if row["trial"] in keys)
    corrected, cpu = {}, {}
    if corrected_replay:
        datasets, recent, native, corrected, cpu, receipt = corrected_inputs(corrected_replay, accounting)
        for key in corrected:
            histories[key], operations[key] = recent[key], native.get(key, [])
            arms[key] = datasets["rq1"]["trials"][key]
            attempt_cost[key] = datasets["rq3"]["trials"][key]
        for row in selected:
            if trial_key(row) in corrected:
                row.update({name: value for name, value in corrected[trial_key(row)].items()
                            if name not in {"graph", "ordinary", "custody", "traffic"}})
        write_json(destination / "corrected-replay-receipt.json", receipt)
        write_json(destination / "corrected-custody.json", {k: row["custody"] for k, row in corrected.items()})
        write_json(destination / "corrected-forcing-traffic.json.gz", {k: row["traffic"] for k, row in corrected.items()})
        preflight = accounting.parent
        evidence = {
            "provider": "gr4j-corrected-d-provider-receipt.json",
            "observer": "isc-overhead-preflight-gr4j-d-20261204.json",
            "archive_route": "gr4j-corrected-d-route-probe/archive-preflight.json",
            "policy_login": "policy-separation-gr4j-corrected-d-02-05-white-lion-login.json",
            "policy_node4": "policy-separation-gr4j-corrected-d-02-05-white-lion-node4.json",
        }
        write_json(destination / "corrected-preflight.json", {
            name: {"source": str(preflight / file), "record": json.loads((preflight / file).read_bytes())}
            for name, file in evidence.items()})
        write_json(destination / "corrected-rq1.json.gz", {
            "comparisons": [r for r in datasets["rq1"]["comparisons"] if r["cohort"] == "ensemble-archive"],
            "coverage": [r for r in datasets["rq1"]["coverage"] if r["cohort"] == "ensemble-archive"]})
        write_json(destination / "corrected-rq2.json.gz", {
            "visits": [v for v in datasets["rq2"]["visits"] if v["cohort"] == "ensemble-archive"],
            "groups": [g for g in datasets["rq2"]["groups"] if g["cohort"] == "ensemble-archive"]})
        write_json(destination / "corrected-rq3.json.gz", {
            "trials": {k: v for k, v in datasets["rq3"]["trials"].items() if v["cohort"] == "ensemble-archive"},
            "delivery": [r for r in datasets["rq3"]["delivery"] if r["cohort"] == "ensemble-archive"]})
        write_json(destination / "corrected-slurm-accounting.json", cpu)

    def reports(rows):
        detailed, trials, jobs, members = {}, [], [], []
        for row in rows:
            key = trial_key(row)
            hist, arm = histories[key], arms[key]
            pending = row["closure"] == "pending"
            native = operations.get(key, [])
            by_id = {op["id"]: op for op in native}
            if len(by_id) != len(native):
                raise ValueError(f"{key}: duplicate event identity")
            measures = scoped_measurements(arm, pending)
            job_details = job_rows(hist)
            if not pending and len(job_details) != measures["jobs"]["total"]:
                raise ValueError(f"{key}: unexpected scheduler population")
            file_attempts = [o for o in native if o["operation"] == "open" and o["item"] == "USW00014739.dly" and o["outcome"]=="failed"]
            completed_counts=Counter(m for job in hist["jobs"] for m,state in job["member_outcomes"].items() if state=="success")
            trials.append(dict(trial=number(key), block=row["block"], profile=row["profile"], population=population[key],
                adapter=row["adapter"], closure=row["closure"], scientific_verdict=row["scientific_verdict"],
                provider_status=row["provider_status"], policy_verification=row["policy_verification"],
                witnessed_failed_forcing_opens=None if pending else len(file_attempts),
                members_with_multiple_verified_job_results=None if pending else ";".join(sorted(m for m,n in completed_counts.items() if n>1)),
                plan_sha256=row["plan_sha256"], inventory_sha256=row["inventory_sha256"],
                checker_source=row["checker_artifact"], trial_evidence=row["trial_evidence"],
                **{metric: scope["total"] for metric,scope in measures.items()}))
            for job in job_details:
                if corrected_replay:
                    allocation = cpu.get(job["job"], {})
                    job.update(elapsed_seconds=allocation.get("ElapsedRaw"), allocated_cpus=allocation.get("AllocCPUS"),
                               allocated_cpu_seconds=allocation.get("CPUTimeRAW"))
                jobs.append(dict(trial=number(key),block=row["block"],profile=row["profile"],**job))
            pointer=key.replace("/", "~1")
            for member in MEMBERS:
                unit=arm["units"].get(member,{})
                links=[]
                for job in hist["jobs"]:
                    for edge in job["forcing_links"] + job.get("archive_links",[]):
                        if edge["member"]==member:
                            occurrence=edge.get("open") or edge["acquisition"]
                            if occurrence not in by_id:
                                raise ValueError(f"{key}: dangling occurrence {occurrence}")
                            links.append(dict(job=job["job"], occurrence=occurrence))
                members.append(dict(trial=number(key), block=row["block"], profile=row["profile"], member=member,
                    state=unit.get("state","unavailable"), sources=";".join(unit.get("roles",[])),
                    accepted_jobs=";".join(j["job"] for j in job_details if member in j["selected_members"].split(";")),
                    successful_jobs=";".join(j["job"] for j in job_details if member in j["successful_members"].split(";")),
                    forcing_occurrence_ids=";".join(edge["occurrence"] for edge in links),
                    evidence=f"execution-histories.json.gz#/{pointer}/units/{member}"))
            graph = None
            if key in corrected:
                graph = corrected[key]["graph"]
            elif not pending and row["experiment_version"]=="ensemble-archive":
                full = load(f"revised-graph/{key.split('/')[0]}.json")
                graph = {kind:full[kind] for kind in ("attempts","retries","links","visits")}
            elif not pending:
                graph={kind: data.get(key,[]) for kind,data in historical.items()}
            detailed[key] = dict(population=population[key], assignment=row, history=hist, units=arm["units"],
                observables=measures, attempt_activity=attempt_cost[key], forcing_open_failures=file_attempts,
                graph=graph, operations=native)
        return detailed,trials,jobs,members

    detailed,trials,jobs,members=reports(selected)
    discarded,old_d,_,_=reports(superseded)
    other,_,_,_=reports(parallel)
    if with_custody:
        ordinary_extract(destination, selected + superseded + parallel)
    if corrected_replay:
        with gzip.open(destination / "ordinary-receipts.json.gz", "rt") as file:
            ordinary = json.load(file)
        ordinary.update({k: row["ordinary"] for k, row in corrected.items()})
        write_json(destination / "ordinary-receipts.json.gz", ordinary)
    write_csv(destination/"cohort.csv",trials)
    write_csv(destination/"superseded-d.csv",old_d)
    write_csv(destination/"jobs.csv",jobs)
    write_csv(destination/"members.csv",members)
    write_json(destination/"execution-histories.json.gz",detailed)
    write_json(destination/"superseded-d-histories.json.gz",discarded)
    write_json(destination/"separate-revised-abc.json.gz",other)
    published_ordinary=load("attribution/paired-answers.json")["rows"]
    historical_ablation=[row for row in published_ordinary if row["workflow"]=="ensemble" and row["eligible"]]
    write_json(destination/"historical-ablation.json.gz",historical_ablation)
    rqs=load("accounting/rq1.json")
    good_pairs={(row["source"],row["destination"]):row for row in rqs["comparisons"] if row["workflow"]=="ensemble"}
    pairs=[]
    for block in sorted(set(row["block"] for row in selected)):
        block_rows={r["profile"]:r for r in trials if r["block"]==block}
        for left,right in ("AB","AD","BC","DC"):
            a,b=(block_rows[p] for p in (left,right))
            key=lambda row: "ambit-worker-profiles-ens-"+row["trial"].lower()+"/agent"
            prior=good_pairs.get((key(a),key(b)))
            eligibility=("unstarted arm" if "pending" in (a["closure"],b["closure"]) else
                         "different raw forcing snapshot and adapter" if prior is None else
                         "published same-edition contrast" if prior["comparable"] else "existing policy gate")
            pairs.append(dict(block=block, left=a["trial"],right=b["trial"],comparison_status=eligibility,
                changed_rule="mount" if (left,right) in {("A","D"),("B","C")} else "named archive",
                **{f"{arm}_{m}":row[m] for arm,row in (("left",a),("right",b)) for m in METRICS},
                **{f"delta_{m}": (prior["metrics"].get(m,{}) or {}).get("delta") if prior and prior["comparable"] else None
                   for m in METRICS}))
    write_csv(destination/"paired-arms.csv",pairs)
    print(f"{len(trials)} assigned, {sum(r['closure']=='closed' for r in trials)} closed, "
          f"{len(jobs)} accepted jobs, {len(members)} scientific-unit rows, "
          f"{len(old_d)} superseded D trials, {len(other)} separate revised A/B/C assignments")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--with-custody", action="store_true", help="rebuild ordinary packed journal excerpts")
    parser.add_argument("--corrected-replay", type=Path)
    parser.add_argument("--accounting", type=Path)
    args=parser.parse_args()
    if not args.destination.is_dir():
        parser.error("destination must be an existing directory")
    if bool(args.corrected_replay) != bool(args.accounting):
        parser.error("--corrected-replay and --accounting must be supplied together")
    if args.corrected_replay and args.with_custody:
        parser.error("restore the original ordinary-receipts export before adding the corrected replay")
    export(args.destination, with_custody=args.with_custody,
           corrected_replay=args.corrected_replay, accounting=args.accounting)
