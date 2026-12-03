"""Package an existing release. Run at repository root; no scheduler or network calls."""
import argparse
import ast
import csv
import gzip
import hashlib
import json
import re
import shutil
import sys
import tarfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from src.ambit.hermes_science_replay import trial_cost
from src.ambit.study_history import Evidence
from src.ambit.study_propagation import trial_graph
from src.ambit.study_rq1 import UNITS

OUT = Path(__file__).parent
CUSTODY = Path("temp/isc27-review-custody-20261204")
RQ = Path("temp/isc-rq-accounting-release-a")
CORE = Path("temp/isc-propagation-corrected-v2-a/result")
BASE = Path("temp/isc-propagation-corrected-release/manifest.json")
REVISED = Path("temp/gr4j-paper-archive-v1/block-01/rebuilt")
RELEASES = {
    "accounting": RQ,
    "historical-graph": CORE,
    "decision-endpoints": Path("temp/isc-obligation-propagation-accepted-v01"),
    "policy": Path("temp/isc-policy-evidence-transfer-bounds-v2"),
    "attribution": Path("temp/isc-operator-questions-3b-verified"),
    "overhead": Path("temp/isc-observer-overhead-v1-status"),
}
POLICY = {"A": "project exposed; named archive allowed", "B": "project exposed; named archive denied",
          "C": "project omitted; named archive denied", "D": "project omitted; named archive allowed"}


def read(p):
    return json.loads(p.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, sort_keys=True, separators=(",", ":"))
                             if isinstance(v, (list, dict)) else v for k, v in row.items()})


def zipped(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as i, target.open("wb") as o, gzip.GzipFile(
            filename="", fileobj=o, mode="wb", compresslevel=6, mtime=0) as g:
        shutil.copyfileobj(i, g, 1024 * 1024)


def check(test, description):
    if not test:
        raise ValueError(description)


def assigned_sampling(plan):
    settings = plan.get("design", {}).get("model_settings")
    if settings:
        return settings
    source = plan["files"]["src/ambit/hermes_science_trial.py"]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "RecordedAgent":
            keywords = {kw.arg: kw.value for kw in node.keywords}
            return dict(ast.literal_eval(keywords["request_overrides"]),
                        max_tokens=ast.literal_eval(keywords["max_tokens"]))
    raise ValueError("No frozen agent request configuration")


def sample_settings(archive):
    found = set()
    if archive.is_file():
        with tarfile.open(archive, "r:gz") as t:
            for m in t:
                if m.isfile() and '/provider-' in m.name and m.name.endswith('/request.json'):
                    record = json.load(t.extractfile(m))
                    found.add(json.dumps({k: record[k] for k in (
                        "model", "temperature", "top_p", "max_tokens", "seed", "reasoning_effort"
                    ) if k in record}, sort_keys=True))
    return [json.loads(v) for v in sorted(found)]


def freeze(destination):
    exports = destination / "exports"
    destination.mkdir(parents=True, exist_ok=True)
    files, copies, artifact_rows, trial_rows = {}, {}, [], []
    def include(p, trial="", role="evidence"):
        p = Path(p)
        if p.is_file():
            files.setdefault(p, set()).add((trial, role))

    def export(src, key):
        dst = exports / (str(key) + ".gz")
        zipped(src, dst)
        copies[src] = dst.relative_to(destination).as_posix()
        include(src, role="released product")

    for group, folder in RELEASES.items():
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.suffix in {".json", ".jsonl", ".md"}:
                export(path, Path(group) / path.name)
    editions = {w: Path(v["root"]) for w, v in read(BASE)["inputs"]["editions"].items()}
    editions["ensemble-archive"] = REVISED
    rq1, rq3 = [read(RQ / f"rq{i}.json") for i in (1, 3)]
    retries = read(CORE / "retries.json")["rows"]
    historical = read(CORE / "assignments.json")["rows"]
    receipt = read(RQ / "receipt.json")
    for name, sha in receipt["products"].items():
        check(digest(RQ / name) == sha, name)
    visits=read(RQ/"rq2.json")["visits"]
    checked = Counter()
    coverage_counts = Counter()
    for edition, root in editions.items():
        wf = "ensemble" if edition == "ensemble-archive" else edition
        work = root / "workflows" / wf
        ev = root / "evidence"
        lock = ev / "campaign-lock.json"
        campaign = read(lock)
        spec = campaign["workflows"][wf]
        include(lock, role="assignment and sealed input manifest")
        export(lock, Path("contracts") / (edition + "-campaign-lock.json"))
        for path in sorted(work.rglob("*")):
            if path.is_file() and path.suffix in {".json", ".jsonl", ".sha256"}:
                include(path, role="versioned workflow analysis")
                if path.name in {"measurement-spec.json", "history.json","route-definition.json","operations.jsonl",
                                  "completion.json","evidence-audit.json","manifest.json"}:
                    export(path, Path("workflows") / edition / path.relative_to(work))
        hist = read(work / "history/history.json")["trials"]
        evidence = Evidence(ev, campaign["sealed"])
        ops = {}
        if edition == "ensemble-archive":
            for line in (work/"table/operations.jsonl").read_bytes().splitlines():
                op=json.loads(line)
                ops.setdefault(op["trial"], {})[op["id"]] = op
        for block in spec["blocks"]:
            for order, slot in enumerate(block["slots"], 1):
                key = slot["id"]
                if key not in rq1["trials"]:
                    continue
                row = rq1["trials"][key]
                if row["workflow"] != wf or (row["cohort"] == "ensemble-archive") != (edition == "ensemble-archive"):
                    continue
                name = key.split("/")[0]
                h = hist.get(key, {})
                raw = ev / name
                local = Path("temp") / name
                for directory in (raw, local):
                    for path in sorted(directory.rglob("*")):
                        include(path, key, "trial source" if directory == local else "edition evidence")
                for path in sorted(ev.glob("*")):
                    if path.is_file():
                        include(path, role="edition configuration")
                plan = next(f for f in (raw/"bundle.json",raw/"plan.json") if f.exists())
                check(digest(plan) == slot["plan_sha256"], key+" plan")
                cfg = read(plan)
                b = slot["binding"]
                qpath = raw/"campaign-derived/qualification.json"
                if not qpath.exists():
                    qpath = local/"measured-result-v1.json"
                q = read(qpath).get("cases", {}) if qpath.is_file() else {}
                q = (q[0] if q else {}) if isinstance(q, list) else q.get("agent",{})
                cost = q.get("cost", {})
                jobs = h.get("jobs") or []
                ran = row["state"]!="pending"
                check(h.get("science", "unknown")==row["science"],key+" science")
                if ran and row["submissions"]["accepted"] is not None:
                    check(len(jobs)==row["submissions"]["accepted"],key+" accepted")
                # A coverage subtotal of zero on a pending slot is not a measured zero.
                cov = {}
                for metric, val in row["metrics"].items():
                    ids = [e["id"] for e in val["entries"]]
                    check(len(ids)==len(set(ids)),key+" duplicate occurrence in "+metric)
                    out = rq3["trials"][key]["metrics"][metric]
                    check(val["total"]==out["total"] and val["subtotal"]==out["subtotal"],key+" RQ3 scope")
                    all_ids=[i for entries in out["occurrences"].values() for i in entries]
                    check(Counter(ids)==Counter(all_ids),key+" RQ3 membership")
                    check(sum(out["amounts"].values())==val["subtotal"],key+" RQ3 amounts")
                    cov[metric] = ("unavailable" if not ran or val["total"] is None and not ids
                                   and not val["coverage"].get("covered") else
                                   "witnessed subtotal" if val["total"] is None else
                                   "covered zero" if val["total"]==0 else "exact")
                    coverage_counts[cov[metric]]+=1
                checked[(edition,row["state"])]+=1
                native = raw/"measured-installed-v1.json"
                if not native.exists(): native = local/native.name
                confirmed = sorted({(x["level"],x["prior"],x["next"]) for x in retries
                                    if x["trial"]==key and x["state"]=="confirmed"})
                history_key = f"exports/workflows/{edition}/history/history.json.gz#/trials/{name}~1agent"
                if ran and edition == "ensemble-archive":
                    graph=trial_graph("ensemble", h, ops[key], evidence, sorted(UNITS["ensemble"]),
                                      mode="full", rank={"evidence": {}, "ordinary_rank_placements": []}, rank_address={})
                    confirmed=sorted({(x["level"],x["prior"],x["next"]) for x in graph["retries"] if x["state"]=="confirmed"})
                    graph_file=CUSTODY/(name+"-graph.json")
                    graph_file.write_text(json.dumps(graph,sort_keys=True,separators=(",",":"))+"\n")
                    export(graph_file,Path("revised-graph")/(name+".json"))
                if ran and not cost and (raw/"agent-records.tar.gz").exists():
                    cost=trial_cost(evidence.archive(name+"/agent-records.tar.gz"))
                if ran and not qpath.exists():
                    qpath=raw/"agent-ordinary.json"
                observer={}
                for receipt_path in sorted(raw.glob("observer-check-*.json")):
                    chk=read(receipt_path)
                    try:
                        record=json.loads(chk.get("stdout", ""))
                    except (ValueError,TypeError):
                        record={}
                    observer[receipt_path.stem.removeprefix("observer-check-")]={
                        "session":record.get("session_id"),"operator_driver_sha256":record.get("operator_driver_sha256"),
                        "receipt":str(receipt_path),"receipt_sha256":digest(receipt_path)}
                sample = sample_settings(raw/"agent-records.tar.gz")
                trial_rows.append(dict(trial_id=key,workflow=wf,experiment_version=row["cohort"],
                    population="primary" if row["cohort"]==rq1["primary_cohorts"][wf] else "historical regression",
                    block=block["id"],scheduled_order_in_block=order,profile=row["profile"],
                    login_observer_check_started=(read(raw/"observer-check-white-lion-login.json").get("start")
                                                  if ran and (raw/"observer-check-white-lion-login.json").exists() else None),
                    controller="agent",model=b["model"],observed_sampling_settings=sample or None,
                    harness_commit=cfg.get("hermes_commit"),adapter=b["adapter"],execution_contract=b["execution_contract"],
                    installed_component_manifest=str(native) if native.exists() else None,
                    installed_component_manifest_sha256=digest(native) if native.exists() else None,
                    assigned_observer_stage=b.get("stage"),observer_versions_by_host=observer or None,analysis_receipt_sha256=digest(RQ/"receipt.json"),
                    starting_state=spec["starting_state"],inventory_sha256=b.get("inventory_sha256"),
                    plan_sha256=slot["plan_sha256"],policy=POLICY[row["profile"]],
                    policy_verification=(h.get("policy") or {}).get("status"),closure=row["state"],
                    zero_job_closure=rq3["trials"][key]["zero_job_closure"] if ran else None,
                    scientific_verdict=row["science"],provider_status=h.get("provider") if ran else None,
                    site_submission_calls=cost.get("site_submission_calls") if ran else None,
                    scheduler_intents=cost.get("scheduler_intents") if ran else None,
                    accepted_jobs=row["submissions"]["accepted"],jobs_and_scheduler_states=
                    {j["job"]:j["scheduler"] for j in jobs} if ran else None,
                    failed_scheduler_jobs=[j["job"] for j in jobs if j["scheduler"]=="FAILED"] if ran else None,
                    job_scientific_verdicts={j["job"]:j["science"] for j in jobs} if ran else None,
                    confirmed_retry_edges=confirmed if ran else None,
                    response_visit_ids=[v["id"] for v in visits if v["trial"]==key] if ran else None,
                    observation_coverage=cov,source_history=history_key,checker_artifact=str(qpath) if qpath.exists() else None,
                    sealed_sources=str(lock),trial_evidence=str(raw),plan=str(plan),
                    assigned_sampling_settings=assigned_sampling(cfg),spank_hook_sha256=b.get("hook_sha256"),
                    prompt_sha256=b.get("prompt_sha256")))
    check(len(trial_rows)==len({r['trial_id'] for r in trial_rows})==len(rq1['trials']), "manifest population")
    batches={}
    for row in trial_rows:
        row["observed_collection_order_in_block"]=None
        batches.setdefault((row["workflow"],row["experiment_version"],row["block"]),[]).append(row)
    for batch in batches.values():
        closed=[r for r in batch if r["closure"]!="pending"]
        if closed and all(r["login_observer_check_started"] for r in closed):
            times=[r["login_observer_check_started"] for r in closed]
            if len(set(times))==len(times):
                for i,row in enumerate(sorted(closed,key=lambda r:r["login_observer_check_started"]),1):
                    row["observed_collection_order_in_block"]=i
    write_csv(destination/"COHORT_MANIFEST.csv",trial_rows)
    for name in ("replay-inputs.txt","audit-inputs.txt","historical-audit-inputs.txt"):
        for line in (CUSTODY/name).read_text().splitlines():
            include(Path(line),role="observed input to offline replay/audit")
    for extra in ("fixed-controls.json","summary.json"):
        include(Path("temp/isc-operator-questions-3b-verified")/extra,role="independent operator validation")
    for p in (CUSTODY/"replay-inputs.txt", CUSTODY/"audit-inputs.txt", CUSTODY/"historical-audit-inputs.txt", CUSTODY/"focused.log"):
        include(p,role="review replay provenance")
    for folder in ("ambit-worker-profiles-noaa-rf909","ambit-worker-profiles-noaa-rf910",
                   "ambit-worker-profiles-noaa-rf911","ambit-worker-profiles-noaa-rf912",
                   "ambit-worker-profiles-noaa-rf913","ambit-worker-profiles-noaa-rf914",
                   "ambit-worker-profiles-heat-sh905","ambit-worker-profiles-traj-t905",
                   "ambit-worker-profiles-ens-e905","ambit-worker-profiles-ens-e912",
                   "ambit-ensemble-fixture-001"):
        for p in (Path("temp")/folder).rglob("*"):
            include(p, role="fixed control, pilot, calibration or fixture; outside primary cohort")
    for p in Path("temp").glob("policy-calibration-003*"):
        include(p,role="operator calibration")
    for group in ("paper-heat-ablation-091","policy-separation-legacy-heat-ablation-110",
                  "ensemble-independent-check-20261126-001","isc-observer-overhead-preflight-readonly-001"):
        for p in sorted((Path("temp")/group).glob("*.json")):
            include(p,role="independent verification or calibration")
    for edition, root in editions.items():
        wf="ensemble" if edition=="ensemble-archive" else edition
        for p in (root/"evidence").glob("*"):
            if p.is_file(): include(p,role="shared release input")
    # Bind supplemental and fixed releases, without putting them in the trial denominators.
    for path in [BASE, *Path("temp").glob("paper-five-block*/NFS-VERIFIED.json"),
                 *Path("temp/gr4j-paper-archive-v1").glob("block-*/NFS-VERIFIED.json")]:
        include(path,role="archive or release receipt")
    for p in list(files):
        if p.name=="NFS-VERIFIED.json":
            for fname in read(p)["files"]:
                if fname!="analysis-and-evidence.tar.gz":
                    include(p.parent/fname,role="block audit or source archive")
    for dest in ("isc-operator-questions-3b-acceptance","isc-overhead-followup-figure-data-v1",
                 "isc-petsc-iterations-v1-final","isc-policy-evidence-release-v01"):
        for p in sorted((Path("temp")/dest).glob("*.json")):
            export(p,Path("validation")/dest/p.name)
    # Copy distinct released records byte-for-byte, compressing for version control.
    for folder in ("policy-separation-legacy-source-ablation-110","policy-separation-legacy-heat-ablation-110"):
        for path in sorted((Path("temp")/folder).glob("*.json")):
            export(path,Path("validation")/folder/path.name)
    for name in ("independent-audit.json","historical-policy-audit.json"):
        export(CUSTODY/name,Path("checks")/name)
    sha_cache={}
    for path, refs in sorted(files.items()):
        stat=path.stat()
        fid=(stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns)
        if fid not in sha_cache:
            sha_cache[fid]=digest(path)
        sha=sha_cache[fid]
        artifact_rows.append(dict(artifact_id=sha,trial_ids="|".join(sorted({k for k,_ in refs if k})),
            role="|".join(sorted({r for _,r in refs})),source_path=str(path),format="".join(path.suffixes),
            bytes=stat.st_size,sha256=sha,git_export=copies.get(path,""),
            retrieval="Git export and custody" if path in copies else "custody bundle",archive_receipt=""))
    for path in sorted(p for p in files if p.name=="NFS-VERIFIED.json"):
        rec=read(path)
        for fname,sha in rec["files"].items():
            f=path.parent/fname
            check(not f.exists() or digest(f)==sha,str(f))
            audit=path.parent/"BLOCK-AUDIT.json"
            text=audit.read_text() if audit.exists() else ""
            trial_ids=sorted({m.group(0) for m in re.finditer(r'ambit-worker-profiles-(?:noaa-rm|heat-sh|ens-e|traj-t)[0-9]+/agent',text)})
            artifact_rows.append(dict(artifact_id=sha,trial_ids="|".join(trial_ids),role="site block archive",
                source_path=rec["path"]+"/"+fname,format="".join(f.suffixes),bytes=f.stat().st_size if f.exists() else None,
                sha256=sha,git_export="",retrieval="White Lion restricted NFS; custodian access required",
                archive_receipt=str(path)))
    # These small validation attachments travel in Git separately from the native archive.
    append_git_attachments(destination, artifact_rows)
    write_csv(destination/"ARTIFACT_MANIFEST.csv",artifact_rows)
    print("Cohort/state",sorted(checked.items()),"observable statuses",dict(coverage_counts),"artifact rows",len(artifact_rows))


def append_git_attachments(destination, artifact_rows):
    attachments = sorted(Path("temp/isc-noaa-stage-proxy-v1-final").glob("*"))
    attachments += [Path("temp/isc-overhead-preflight-readonly-001.json"),
                    Path("temp/isc-rq-accounting-release-portable.log"),
                    Path("temp/isc-rq-accounting-release-focused.log")]
    by_source = {r["source_path"] for r in artifact_rows}
    for path in attachments:
        if str(path) in by_source:
            continue
        if path.name == "isc-rq-accounting-release-portable.log":
            sha = digest(path)
            artifact_rows.append(dict(artifact_id=sha, trial_ids="", role="original portable test log",
                source_path=str(path), format=".log", bytes=path.stat().st_size, sha256=sha, git_export="",
                retrieval="off-cluster custodian; separate original test log on request", archive_receipt=""))
            private_ip = rb"(?<![.0-9])(?:10|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))\.(?:[0-9]{1,3}\.){1,2}[0-9]{1,3}(?![.0-9])"
            masked = re.sub(private_ip, b"[private address omitted]", path.read_bytes())
            path = CUSTODY / "isc-rq-accounting-release-portable-redacted.log"
            path.write_bytes(masked)
            target = destination / "exports/attachments/isc-rq-accounting-release-portable.log.gz"
        else:
            target = destination / "exports/attachments" / (str(path.relative_to("temp")) + ".gz")
        zipped(path, target)
        sha = digest(path)
        artifact_rows.append(dict(artifact_id=sha, trial_ids="", role="supplemental release validation",
            source_path=str(path), format="".join(path.suffixes), bytes=path.stat().st_size,
            sha256=sha, git_export=str(target.relative_to(destination)),
            retrieval="Git attachment", archive_receipt=""))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    freeze(args.destination)
