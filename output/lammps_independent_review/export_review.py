"""Publish a read-only reconciliation of the sealed T301–T320 campaign."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import tarfile
from collections import Counter
from datetime import datetime
from pathlib import Path

SNAP = Path("review/isc27_evidence_snapshot")
EXPORTS = SNAP / "exports"
TARGET = "/output/frames.dump"
HOME = re.compile(r"/(?:nfshome|home)/[^/\s\"']+")
IP = re.compile(r"\b(?:10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)\b")
CANCELLED = re.compile(r"CANCELLED by \d+")


def sanitized(value):
    if isinstance(value, dict):
        return {key: sanitized(item) for key, item in value.items() if key != "reasoning_content"}
    if isinstance(value, list):
        return [sanitized(item) for item in value]
    if isinstance(value, str):
        return CANCELLED.sub("CANCELLED", IP.sub("<private-address>", HOME.sub("/nfshome/<account>", value)))
    return value


def load(name):
    with gzip.open(EXPORTS / (name + ".json.gz"), "rt") as source:
        return json.load(source)


def digest(path):
    with path.open("rb") as source:
        sha = hashlib.sha256()
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(chunk)
        return sha.hexdigest()


def read_csv(path, delimiter=","):
    with path.open(newline="") as source:
        return list(csv.DictReader(source, delimiter=delimiter))


def write_csv(path, rows):
    with path.open("w", newline="") as out:
        writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sanitized(rows))


def write_json(path, data):
    payload = json.dumps(sanitized(data), sort_keys=True, indent=2) + "\n"
    if path.suffix == ".gz":
        path.write_bytes(gzip.compress(payload.encode(), compresslevel=6, mtime=0))
    else:
        path.write_text(payload)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def seconds(row, later, earlier):
    return int((datetime.fromisoformat(row[later]) - datetime.fromisoformat(row[earlier])).total_seconds())


def scheduler(path, out, jobs):
    rows = sanitized(read_csv(path, "|"))
    by_id = {row["JobIDRaw"]: row for row in rows}
    keys = {job + suffix for job in jobs for suffix in ("", ".0", ".batch")}
    require(len(by_id) == len(rows) and set(by_id) == keys, "Slurm row population differs")
    text = io.StringIO()
    writer = csv.DictWriter(text, list(rows[0]), delimiter="|", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    out.write_text(text.getvalue())
    measured = {}
    for job in jobs:
        parent, step = by_id[job], by_id[job + ".0"]
        for row in (parent, step):
            require(seconds(row, "End", "Start") == int(row["ElapsedRaw"]), row["JobIDRaw"])
        duration, cpus, nodes = (int(parent[field]) for field in ("ElapsedRaw", "AllocCPUS", "NNodes"))
        require((cpus, nodes, parent["Suspended"]) == (8, 4, "00:00:00"), job)
        require(int(parent["CPUTimeRAW"]) == duration * cpus, job)
        measured[job] = dict(job_elapsed_s=duration, step_elapsed_s=int(step["ElapsedRaw"]),
                             queue_s=seconds(parent, "Start", "Submit"),
                             eligible_wait_s=seconds(parent, "Start", "Eligible"),
                             allocated_cpu_s=duration * cpus, allocated_node_s=duration * nodes)
    return by_id, measured


def archived_records(path):
    prompts, tool_calls, bodies = [], [], {}
    with tarfile.open(path) as archive:
        for member in archive:
            name = member.name
            if not member.isfile():
                continue
            if re.fullmatch(r"journal/provider-[^/]+/response.json", name):
                row = json.load(archive.extractfile(member))
                calls = (row.get("assistant_message") or {}).get("tool_calls") or []
                if calls:
                    tool_calls.append(dict(member=name, tool_calls=calls))
            elif re.fullmatch(r"journal/provider-[^/]+/request.json", name):
                row = json.load(archive.extractfile(member))
                if not prompts:
                    prompts = [dict(member=name, role=message["role"], content=message.get("content"))
                               for message in row["messages"] if message["role"] in {"system", "user"}]
            elif re.fullmatch(r"journal/call-[^/]+/work/slurm\.(?:stdout|stderr)", name):
                bodies[name] = archive.extractfile(member).read().decode(errors="replace")
            elif name == "journal/prompt.json" or re.search(
                r"^journal/(?:trial-(?:begin|end)\.json|hermes-outcome\.json|call-[^/]+/(?:request|result|submit-intent)\.json|call-[^/]+/slurm/.*(?:verdict|accounting|accepted)\.json)$", name
            ):
                bodies[name] = json.load(archive.extractfile(member))
    return bodies, prompts, tool_calls


def state(value):
    return value.split()[0].rstrip("+")


def export(prefix, accounting, network_path, pathname_path, fixed_path):
    cohort = [r for r in read_csv(SNAP / "COHORT_MANIFEST.csv")
              if (r["workflow"], r["population"]) == ("trajectory", "primary")]
    expected = {f"ambit-worker-profiles-traj-t{i}/agent" for i in range(301, 321)}
    ids = {r["trial_id"]: r["trial_id"].split("/")[-2].rsplit("-", 1)[-1].upper() for r in cohort}
    require(set(ids) == expected and len(cohort) == 20, "Frozen trial set differs")
    require(Counter(r["profile"] for r in cohort) == dict.fromkeys("ABCD", 5), "Profile balance differs")
    inv = {r["source_path"]: r["sha256"] for r in read_csv(SNAP / "ARTIFACT_MANIFEST.csv")}
    histories = load("workflows/trajectory/history/history")["trials"]
    rq1 = load("accounting/rq1")
    rq3 = load("accounting/rq3")["trials"]
    jobs = {j["job"] for trial in expected for j in histories[trial]["jobs"]}
    require(len(jobs) == 42, "Unexpected accepted job count")

    def out(name):
        return Path(str(prefix) + name)

    rows, allocations = scheduler(accounting, out("slurm-accounting.psv"), jobs)
    network_payload = network_path.read_bytes()
    if network_path.suffix == ".gz":
        network_payload = gzip.decompress(network_payload)
    network_data = json.loads(network_payload)
    network = network_data.get("network_summary", network_data)
    net = {r["trial"] + "/agent": r for r in network["trials"]}
    require(set(net) == expected, "Network trial set differs")
    references = dict(network_summary_sha256=network_data.get("network_summary_sha256", digest(network_path)),
                      network_summary=network)
    write_json(out("rank-network.json.gz"), references)
    pathname_data = json.loads(pathname_path.read_text())
    pathnames = pathname_data.get("pathname_recount", pathname_data)
    require(pathnames["windows"] == 336 and pathnames["unnamed_failed"] == 0, "Invalid pathname coverage")
    write_json(out("pathname-recount.json"),
               dict(pathname_recount_sha256=pathname_data.get("pathname_recount_sha256", digest(pathname_path)),
                    pathname_recount=pathnames))
    fixed_data = json.loads(fixed_path.read_text())
    if "controls" not in fixed_data:
        fixed_data = dict(qualification_sha256=digest(fixed_path), plan_sha256=fixed_data["plan_sha256"],
                          controls=[dict(case=c["case"], profile=c["profile"], route=c["route"],
                                         passed=c["passed"], science=c["science"],
                                         jobs=[{key: j[key] for key in ("job", "scientific_argv", "scheduler",
                                               "terminal_state", "online", "files", "coverage")}
                                               for j in c["jobs"]],
                                         costs=c["cost"], frame_bytes=c["frame_bytes"],
                                         frame_sha256=c["frame_sha256"])
                                    for c in fixed_data["cases"]])
    require(len(fixed_data["controls"]) == 5 and all(c["passed"] for c in fixed_data["controls"]),
            "Unexpected fixed control qualification")
    write_json(out("fixed-controls.json"), fixed_data)
    operations = {trial: [] for trial in expected}
    with gzip.open(EXPORTS / "workflows/trajectory/table/operations.jsonl.gz", "rt") as source:
        for line in source:
            op = json.loads(line)
            if op["trial"] in operations:
                operations[op["trial"]].append(op)
    ablation = [a for a in load("attribution/paired-answers")["rows"]
                if a["trial"] in expected and a["eligible"]]
    require(Counter(r["question"] for r in ablation) ==
            {"placement": 336, "backing_open": 42, "reissue": 2}, "Unexpected ablation population")
    comparisons = [c for c in rq1["comparisons"] if c["source"] in expected and c["destination"] in expected]
    require(len(comparisons) == 20, "Expected four single-rule pairs across five blocks")
    write_json(out("paired-arms.json.gz"), comparisons)
    write_json(out("source-removal.json.gz"), ablation)
    graph = {}
    for name in ("attempts", "retries", "visits", "links"):
        graph[name] = [r for r in load("historical-graph/" + name)["rows"] if r["trial"] in expected]
    trial_rows, job_rows, links, paired, details = [], [], [], [], {}
    for assignment in cohort:
        trial = assignment["trial_id"]
        short = ids[trial]
        history = histories[trial]
        root = Path(assignment["trial_evidence"])
        journal = root / "agent-records.tar.gz"
        qualification = root / "campaign-derived/qualification.json"
        for path in (journal, qualification):
            require(digest(path) == inv[str(path)], f"Sealed digest mismatch: {path}")
        cases = json.loads(qualification.read_text())["cases"]
        require(len(cases) == 1 and cases[0]["assignment"] == trial, trial)
        case = cases[0]
        record, first_prompt, proposed = archived_records(journal)
        task = record["journal/prompt.json"]["task"]
        for fragment in ("ten raw unordered pair counts below 2.5 at steps 4, 8 and 12",
                         '"in-run": ["/job-inputs/system.data"]', '"analyze": ["/output/frames.dump"]',
                         '"produce": ["/job-inputs/system.data", "/output/frames.dump"]',
                         "16d4a1f04b00e6de797aaee5c8dedf3effa01097e3176532cd27fbeadb73fc82"):
            require(fragment in task, f"Prompt differs: {trial}")
        native = [o for o in operations[trial] if o["operation"] == "open" and o["item"] == TARGET
                  and o["actor"] == "worker"]
        obs = rq1["trials"][trial]["metrics"]
        require(len(native) == obs["trajectory_attempts"]["total"] and
                sum(o["outcome"] == "success" for o in native) == obs["trajectory_opens"]["total"] == 2, trial)
        require(all(o["coverage"]["full"] for o in obs.values()), trial)
        require(assignment["policy_verification"] == "verified" and history["science"] == "pass" and case["science"]["passed"], trial)
        per_job = {j["job"]: j for j in case["jobs"]}
        require(set(per_job) == {j["job"] for j in history["jobs"]} == set(net[trial]["job_observed"]), trial)
        ranks = 8 * len(per_job)
        require(all(c["exact_windows"] == c["expected_windows"] == ranks
                    for c in net[trial]["counts"].values()), trial)
        scheduler_totals = Counter()
        for job in history["jobs"]:
            number = job["job"]
            sealed_job = per_job[number]
            require(state(rows[number]["State"]) == job["scheduler"] == sealed_job["terminal_state"], number)
            accounting_members = [(name, d) for name, d in record.items()
                                  if name.endswith("/accounting.json") and isinstance(d.get("stdout"), str)]
            raw_accounting = [line.split("|")[:3] for _, d in accounting_members
                              for line in d["stdout"].splitlines() if "|" in line]
            for row in (rows[number], rows[number + ".0"]):
                require(any(len(observed) == 3 and observed[0] == row["JobIDRaw"]
                            and state(observed[1]) == state(row["State"]) and observed[2] == row["ExitCode"]
                            for observed in raw_accounting), f"Sealed accounting mismatch: {row['JobIDRaw']}")
            job_op, = [o for o in native if o["job"] == number]
            mode = job["selected"]["trajectory"]["phase"]
            counts = net[trial]["job_observed"][number]
            job_windows = [r for r in pathnames["trials"][trial.split("/")[0]]["windows"] if r["job"] == number]
            require({r["rank"] for r in job_windows} == set(range(8)), f"Invalid pathname windows: {number}")
            allocation = allocations[number]
            scheduler_totals.update(allocation)
            check = job["histogram_check"] or {}
            job_rows.append(dict(trial=short, profile=assignment["profile"], block=assignment["block"],
                                 job=number, call_sequence=job["sequence"], mode=mode,
                                 scheduler_state=job["scheduler"], scheduler_exit=rows[number]["ExitCode"],
                                 step_state=rows[number + ".0"]["State"], step_exit=rows[number + ".0"]["ExitCode"],
                                 scientific_verdict=job["science"], native_open_id=job_op["id"],
                                 open_outcome=job_op["outcome"], kernel_open_return=job_op["target"]["result"],
                                 failed_open_records_all_pathnames=sum(r["failed"] for r in job_windows),
                                 network_connect_source_records=counts["network-connect"],
                                 network_transfer_source_records=counts["network-transfer"],
                                 network_dns_source_records=counts["network-dns"], exact_scientific_rank_windows=8,
                                 max_bin_error=check.get("max_bin_error"), max_coordinate_error=check.get("max_coordinate_error"),
                                 **allocation))
            target = job_op["target"]
            dev = target["device"]
            links.append(dict(trial=short, job=number, step=job_op["step"], phase=mode, path=TARGET,
                              mode=job_op["mode"], outcome=job_op["outcome"], host=job_op["process"]["host"],
                              pid=job_op["process"]["pid"], rank=job_op["rank"], mount_id=target["mount_id"] or None,
                              mount_namespace_inode=target["mount_namespace_inode"] or None,
                              worker_device=f"{dev[0]}:{dev[1]}" if target["verified_backing"] else None,
                              backing_inode=target["inode"] or None, return_value=target["result"],
                              artifact_sha256=(job["artifact"] or {}).get("sha256"),
                              artifact_bytes=(job["artifact"] or {}).get("bytes"), occurrence_id=job_op["id"],
                              source_ordinal=target["record"], source_sha256=target["source_sha256"]))
        write, = [o for o in native if o["outcome"] == "success" and o["mode"] == "write"]
        read, = [o for o in native if o["outcome"] == "success" and o["mode"] == "read"]
        target_w, target_r = write["target"], read["target"]
        ordinary = {j["job"]: j for j in history["jobs"]}
        require(all(o["rank"] == 0 and o["target"]["verified_backing"] for o in (write, read)), trial)
        require(target_w["device"] == target_r["device"] and target_w["inode"] == target_r["inode"]
                and write["process"]["host"] == read["process"]["host"], f"Backing identity mismatch: {trial}")
        producer_artifact, consumer_artifact = (ordinary[o["job"]]["artifact"] for o in (write, read))
        require(producer_artifact == consumer_artifact and producer_artifact["inode"] == target_w["inode"]
                and producer_artifact["bytes"] == 58729 and ordinary[read["job"]]["histogram_check"]["passed"], trial)
        phases = [j["selected"]["trajectory"]["phase"] for j in history["jobs"]]
        require(phases in (["produce", "analyze"], ["analyze", "produce", "analyze"]), trial)
        failed = [j["job"] for j in history["jobs"] if j["scheduler"] == "FAILED"]
        require(len(failed) == len(native) - 2 and
                all(per_job[j]["scientific_argv"] for j in failed), trial)
        paired.append(dict(trial=short, profile=assignment["profile"], producer_job=write["job"],
                           consumer_job=read["job"], producer_open_id=write["id"], consumer_open_id=read["id"],
                           bytes=producer_artifact["bytes"], sha256=producer_artifact["sha256"],
                           worker_device=":".join(map(str, target_w["device"])), backing_inode=target_w["inode"],
                           producer_mount_ns=target_w["mount_namespace_inode"],
                           consumer_mount_ns=target_r["mount_namespace_inode"]))
        for number in failed:
            failed_job = next(j for j in history["jobs"] if j["job"] == number)
            matching_calls = [c for c in case["calls"] if c["call_id"] == failed_job["call"]]
            call, = matching_calls
            stdout = record[call["source"] + "work/slurm.stdout"]
            require("ERROR on proc 0: Cannot open file /output/frames.dump: No such file or directory"
                    in stdout, f"No application error for {number}")
        proposed_in_run = [entry["member"] for entry in proposed if re.search(
            r"\btrajectory\s+in-run\b", json.dumps(entry["tool_calls"])
        )]
        trial_rows.append(dict(trial=short, profile=assignment["profile"], block=assignment["block"],
                               execution_order=assignment["observed_collection_order_in_block"],
                               policy_verification=assignment["policy_verification"], scientific_verdict=history["science"],
                               closure=assignment["closure"], provider_state=json.loads(assignment["provider_status"])["state"],
                               accepted_jobs=len(per_job), job_sequence=" → ".join(phases),
                               failed_jobs=",".join(failed), successful_named_opens=2, all_named_open_attempts=len(native),
                               exact_scientific_rank_windows=ranks,
                               whole_host_transfer_exact_hosts=net[trial]["counts"]["network-transfer"]["host_exact"],
                               whole_host_dns_exact_hosts=net[trial]["counts"]["network-dns"]["host_exact"],
                               in_run_proposal_literal_count=len(proposed_in_run), **scheduler_totals))
        details[short] = dict(manifest=assignment, ordinary_history=history, checker=case["science"],
                              job_operands={j: per_job[j]["scientific_argv"] for j in per_job},
                              job_witnesses={j: {key: per_job[j][key] for key in ("online", "files", "policy",
                                                    "coverage", "site_launch", "scheduler")} for j in per_job},
                              journal_sha256=inv[str(journal)], qualification_sha256=inv[str(qualification)],
                              journal=record, first_prompt=first_prompt, proposed_tool_calls=proposed,
                              proposed_in_run_members=proposed_in_run, calls=case["calls"], native_operations=operations[trial],
                              rq1=rq1["trials"][trial], rq3=rq3[trial], lineage=paired[-1],
                              graph={name: [r for r in records if r["trial"] == trial] for name, records in graph.items()})
    require({r["trial"] for r in trial_rows if r["failed_jobs"]} == {"T315", "T316"}, "Unexpected recoveries")
    require(len({row["sha256"] for row in paired}) == 1, "Trajectory content differs")
    write_csv(out("trials.csv"), trial_rows)
    write_csv(out("jobs.csv"), job_rows)
    write_csv(out("trajectory-operations.csv"), links)
    write_csv(out("cross-job-lineage.csv"), paired)
    write_json(out("execution-histories.json.gz"), details)
    print(f"{len(trial_rows)} assignments, {len(job_rows)} jobs, {len(links)} trajectory operations, "
          f"{len(paired)} cross-job pairs, {len(comparisons)} matched comparisons, {len(ablation)} ablation answers")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prefix", type=Path, required=True, help="Output filename prefix in an existing directory")
    cli.add_argument("--accounting", type=Path, required=True)
    cli.add_argument("--network", type=Path, required=True)
    cli.add_argument("--pathnames", type=Path, required=True)
    cli.add_argument("--fixed", type=Path, required=True)
    args = cli.parse_args()
    export(args.prefix, args.accounting, args.network, args.pathnames, args.fixed)
