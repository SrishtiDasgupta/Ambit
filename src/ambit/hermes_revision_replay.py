"""Ordered trial history and evidence coverage for every confirmed allocation."""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re

from .common_agent_terminal import save_record
from .hermes_science_replay import _login, _ordinary, observed_traffic, trial_cost
from .noaa_oisst_worker_profile_replay import _host
from .worker_profile_replay import HOSTS


def ordered_calls(members: dict[str, bytes]) -> list[dict]:
    rows = []
    for name, raw in members.items():
        if not re.fullmatch(r"journal/call-[^/]+/request.json", name):
            continue
        req = json.loads(raw)
        prefix = name.removesuffix("request.json")
        row = dict(call_id=req["call_id"], sequence=req["sequence"], command=req["command"], components=[])
        if prefix+"slurm/accepted.json" in members:
            row["job_id"] = json.loads(members[prefix+"slurm/accepted.json"])["job_id"]
        elif prefix+"slurm/submission.json" in members:
            stdout = json.loads(members[prefix+"slurm/submission.json"])["stdout"]
            matched = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", stdout)
            if matched:
                row["job_id"] = matched[1]
        if prefix+"result.json" in members:
            row["result"] = json.loads(members[prefix+"result.json"])
        plan = json.loads(members.get(prefix+"components.json", b"[]"))
        dirs = {p[:p.index("/",len(prefix))+1] for p in members if p.startswith(prefix+"component-")}
        dirs.update(prefix+f"component-{n:04d}/" for n in range(1,len(plan)+1))
        for ordinal, directory in enumerate(sorted(dirs),1):
            item = dict(ordinal=ordinal, outcome="unavailable")
            if ordinal <= len(plan):
                item["argv"] = plan[ordinal-1]
            for key in ("begin", "end", "result"):
                if directory+key+".json" in members:
                    value = json.loads(members[directory+key+".json"])
                    if key == "result":
                        item.update(value)
                    else:
                        item[key] = value
            if directory+"transfer-exit.json" in members:
                item["transfer_exit"] = json.loads(members[directory+"transfer-exit.json"])["rc"]
            item["source"] = directory
            row["components"].append(item)
        row["source"] = prefix
        rows.append(row)
    return sorted(rows, key=lambda r: r["sequence"])


def network_measurement(expected: dict[str, int], ranks: list[dict], field: str, *, uncertain: bool = False) -> dict:
    units = {(job,i) for job, count in expected.items() for i in range(count)}
    covered = set()
    sockets = []
    for r in ranks:
        identity = (r["job_id"], r["rank"])
        if identity not in units or field not in r or "exec_sequence" not in r or r.get("unresolved"):
            continue
        sockets.extend((r["host"], s) for s in r[field])
        if r.get("clean", True):
            covered.add(identity)
    observed = observed_traffic(sockets)
    missing = [list(unit) for unit in sorted(units - covered)]
    return dict(actor="worker rank", operation=field, resource="worker archive proxy", unit="connections and bytes",
                observed=observed if sockets or covered else None, covered_ranks=[list(unit) for unit in sorted(covered)],
                unavailable_ranks=missing, unresolved_allocation=uncertain, whole_trial=None if missing or uncertain else observed)


def object_record(members: dict[str, bytes], name: str) -> dict:
    try:
        item = json.loads(members[name])
        return item if isinstance(item,dict) else {}
    except (KeyError, ValueError, UnicodeError):
        return {}


def witness(value: object, host: str) -> bool:
    return (isinstance(value,dict) and value.get("host")==host and bool(value.get("boot_id"))
            and all(type(value.get(key)) is int and value[key]>0 for key in ("pid","start_ticks","observed_boottime_ns")))


def jobs_for_replay(members: dict[str, bytes], calls: list[dict], profile: str) -> list[dict]:
    jobs = []
    for call in calls:
        if "job_id" not in call:
            continue
        prefix, job = call["source"], call["job_id"]
        get = lambda suffix: object_record(members, prefix+suffix)
        plan = get("slurm/input-plan.json")
        launch = get("slurm/launch.json")
        count = next((int(v.split("=")[1]) for v in launch.get("sbatch", []) if v.startswith("--ntasks=")), None)
        if count is None or count <= 0:
            raise ValueError("confirmed allocation lacks its requested rank count")
        row = dict(job_id=job, profile=profile, rank_count=count, launch=launch, workers=[], access_checks=[],
                   scientific_verdict=get("slurm/scientific-verdict.json"), terminal_call=call["call_id"])
        for i in range(count):
            view = get(f"work/view-{i}.json")
            host=view.get("host")
            if (type(view.get("rank")) is not int or view["rank"]!=i or host not in HOSTS[1:]
                    or not all(witness(view.get(k),host) for k in ("begin","end"))
                    or not isinstance(view.get("staged"),dict) or not isinstance(view.get("probe"),dict)
                    or any(type(view.get(k)) is not int for k in ("netns_inode","mount_namespace_inode"))):
                continue
            old = get(f"work/worker-{i}.json")
            begin, end = get(f"work/science-begin-{i}.json"), get(f"work/science-end-{i}.json")
            if witness(begin.get("process_begin"),host) and witness(end.get("process_end"),host) and all(
                                     (w.get("job_id"), w.get("step_id"), w.get("rank"), w.get("host")) ==
                                      (job, "0", i, view["host"]) for w in (begin,end)):
                worker = dict(**begin, process_end=end["process_end"])
            elif (old.get("job_id"),old.get("step_id"),old.get("rank"),old.get("host")) == (job,"0",i,host) and all(
                    witness(old.get(k),host) for k in ("process_begin","process_end")):
                worker = old
            else:
                worker = dict(rank=i, host=view["host"], step_id="0", job_id=job, probe_only=True,
                              process_begin=view["end"], process_end=view["end"], input_sources={})
            if any(plan.get(d) != source for d,source in worker["input_sources"].items()):
                raise ValueError("rank's requested inputs disagree with the submitted plan")
            row["workers"].append(worker)
            row["access_checks"].append(view)
        jobs.append(row)
    return jobs


def login_actions(members: dict[str, bytes], calls: list[dict], kind: str) -> list[dict]:
    actions = []
    for call in calls:
        prefix = call["source"]
        req = object_record(members, prefix+"request.json")
        targets = [(prefix, req, prefix+"end.json", ("slurm/submit-intent.json","slurm/accounting-intent.json"))]
        if call["components"]:
            for component in call["components"]:
                sub = component["source"]
                begin = object_record(members, sub+"begin.json")
                if begin:
                    targets.append((sub, dict(req, witness=begin["witness"], dispatch_tid=begin["dispatch_tid"]),
                                    sub+"end.json", ("transfer-intent.json",)))
        else:
            targets.append((prefix, req, prefix+"end.json", ("transfer-intent.json",)))
        for path, start, finish, intents in targets:
            for intent in intents:
                command = object_record(members, path+intent)
                if command and finish in members and "journal/trial-end.json" in members:
                    actions.append(dict(kind=kind, request=start, end=object_record(members,finish),
                        trial_end=object_record(members,"journal/trial-end.json"), argv=command["argv"],
                        peer=object_record(members,path+"transfer-exit.json").get("peer"),
                        hash_read=object_record(members,path+"hash-read.json")))
    return actions


def report(root: Path) -> dict:
    bundle = json.loads((root/"bundle.json").read_bytes())
    reports = {}
    for kind in bundle["cases"]:
        if not (root/(kind+"-records.tar.gz")).is_file():
            reports[kind] = dict(coverage="unavailable")
            continue
        summary, members = _ordinary(root, kind, allow_incomplete=True)
        calls = ordered_calls(members)
        jobs = jobs_for_replay(members,calls,bundle["profile"])
        expected = {j["job_id"]:j["rank_count"] for j in jobs}
        hosts = {h:_host(root,root.name.removeprefix("ambit-"),h,jobs,include_attempts=True)
                 for h in HOSTS[1:] if jobs}
        ranks = []
        for host, native in hosts.items():
            clean = all(native["health"][s]["status"]=="clean" and
                        native["health"][s]["health"].get("ring_reservation_failures")==0
                        for s in ("network-connect","network-transfer"))
            ranks.extend(dict(**r,host=host,job_id=c["job_id"],clean=clean)
                         for c in native["cases"] for r in c["workers"])
        sources = {name:hashlib.sha256(members[name]).hexdigest() for name in ("setup.json","journal/prompt.json") if name in members}
        ordinary = hashlib.sha256((root/(kind+"-records.tar.gz")).read_bytes()).hexdigest()
        login = _login(root, login_actions(members,calls,kind))
        providers = {n:json.loads(v).get("assistant_message",{}).get("tool_calls",[])
                     for n,v in members.items() if n.startswith("journal/provider-") and n.endswith("/response.json")}
        backend = [json.loads(v) for n,v in members.items() if n.startswith("journal/backend-") and n.endswith(".json")]
        fixed = [json.loads(v) for n,v in members.items() if re.fullmatch(r"journal/fixed-[0-9]+\.json",n)]
        inventory_reads = json.loads(members.get("journal/inventory-reads.json",b"[]"))
        cost = trial_cost(members)
        unidentified = bool(set(cost["confirmed_job_ids"])-set(expected)) or any(
            c["source"]+"slurm/submit-intent.json" in members and not c.get("job_id") for c in calls)
        timeline = [json.loads(members[n]) for n in sorted(members) if re.fullmatch(r"journal/timeline/[0-9]+\.json", n)]
        reports[kind] = dict(calls=calls,cost=cost,jobs=jobs,hosts=hosts,login=login,timeline=timeline,
                             dispatch_passed=summary["dispatch_passed"], incomplete_summary=summary.get("incomplete",False),
                             proposals=providers, backend_attempts=backend, fixed_proposals=fixed,
                             initial_hash_bytes=sum(r["bytes"] for r in inventory_reads),
                             initial_inventory=json.loads(members.get("journal/inventory.json",b"null")),
                             ordinary_sha256=ordinary, source_sha256=sources,
                             network={f:network_measurement(expected,ranks,f,uncertain=unidentified)
                                      for f in ("policy_probe","science_network")})
    return dict(schema="ambit.hermes-attempt-replay/v0.3", run_id=root.name,
                bundle_sha256=hashlib.sha256((root/"bundle.json").read_bytes()).hexdigest(), cases=reports)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    save_record(args.output, report(args.root))


if __name__ == "__main__":
    main()
