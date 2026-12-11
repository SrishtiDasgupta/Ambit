"""Re-score the fixed scientific smokes and document the per-node gate delay."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from statistics import median, quantiles
import tarfile
from tempfile import TemporaryDirectory

from src.ambit.isc_campaign_proxy_evidence import access_rows, digest_file
from src.ambit.isc_campaign_shell_index import call_view, read_groups
from src.ambit.isc_campaign_shell_review import native
from src.ambit.isc_campaign_v4_analysis import score
from src.ambit.isc_campaign_v4_normalize import link_submissions, make_units, read_operations
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.isc_f23_prolog_review import analyze
from src.ambit.isc_f23_science_review import review as science_review
from src.ambit.isc_scope_replay_source import read_transport

LOGIN = "white-lion-login"
QUESTIONS = ("Q1", "Q2", "Q3", "Q4", "Q7")


def scheduler(report: dict, job: str) -> dict:
    response = report["independent_sacct"][job]
    rows = [line.split("|") for line in response["stdout"].splitlines()]
    fields, = [row for row in rows if row[0] == job]
    _, _, state, exit_code, nodes, _, _, _, _, submit, start, end = fields
    return dict(job=job, state=state, exit_code=exit_code, allocated=nodes, submit=submit, start=start, end=end)


def projection(root: Path, report: dict, workflow: str, smokes: list[dict]) -> dict:
    login = root / f"{LOGIN}-evidence.tar.gz"
    source = read_transport(login, expected_host=LOGIN, expected_job=None, expected_transport_sha256=digest_file(login))
    receipt_path = root / "shell-receipts.json"
    indexed, issues = read_groups(receipt_path)
    groups = json.loads(receipt_path.read_bytes())
    calls = {key: call_view(groups, item, key) for key, item in indexed.items()
             if key.startswith(workflow + "-") and item["status"] != "unresolved"}
    operations, native_receipts, _ = read_operations(source, calls, root, {"files": {}, "shared_filesystem_roots": ["/nfshome"]})
    proofs = defaultdict(list)
    for job, witness in native_receipts:
        proofs[job].append((None, witness))
    with TemporaryDirectory() as output, tarfile.open(login) as archive:
        staged = Path(output)
        files, notices, job_rows, snapshots = {}, [], [], defaultdict(list)
        staging_inventories = {}

        def copy(member: str, target: str) -> None:
            path = staged / target
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.extractfile(member).read())
            files[target] = {"sha256": digest_file(path)}

        prefix = smokes[0]["source"]["recipe"].split("/jobs/", 1)[0]
        copy(prefix + "/fixture.json", "fixture.json")
        for unit in smokes:
            job = unit["job"]
            folder = f"jobs/{job}"
            case = f"{prefix}/{folder}/"
            keep = ("launch.json", "recipe.json")
            for member in archive.getmembers():
                leaf = Path(member.name).name
                if member.isfile() and member.name.startswith(case) and (
                    leaf in keep or leaf.startswith("worker-") and leaf.endswith(".json")
                ):
                    copy(member.name, f"{folder}/{leaf}")
            stderr = f"{prefix}/jobs/{job}.stderr"
            if stderr in archive.getnames():
                copy(stderr, f"{folder}/{job}.stderr")
            if workflow == "noaa":
                launch = json.loads((staged / folder / "launch.json").read_bytes())
                source = next((line.split(":", 1)[0] for line in launch.get("binds", [])
                               if ":/job-inputs" in line), "")
                if source.endswith("/" + prefix.removeprefix("harness/") + "/stage"):
                    tree = prefix + "/stage"
                    contents = {member.name for member in archive.getmembers() if member.isfile()}
                    entries = {f"2023-05-{day:02d}":
                               "present" if f"{tree}/oisst-avhrr-v02r01.202305{day:02d}.nc" in contents
                               else "absent" for day in range(1, 9)}
                    target = f"scheduler/jobs/{job}/staging-inventory.json"
                    inventory = staged / target
                    inventory.parent.mkdir(parents=True, exist_ok=True)
                    receipt = dict(verified=tree in archive.getnames(), entries=entries,
                                   archive=str(login), directory=tree, bind_source=source)
                    staging_inventories[target] = receipt
                    inventory.write_text(json.dumps(receipt))
                    files[target] = {"sha256": digest_file(inventory)}
            account = scheduler(report, job)
            checker = unit["verdict"]
            recipe = json.loads((staged / folder / "recipe.json").read_bytes())
            result = checker.get("scientific_result")
            if "passed" in checker:
                result = "pass" if checker["passed"] else "fail"
            rows = unit["worker_delivery"]
            hosts = [host for host, row in rows.items() if row["status"] != "missing"]
            job_rows.append(dict(account, hosts=hosts, science=result, recipe=unit["recipe"],
                                 failed=not account["state"].startswith("COMPLETED") or result == "fail",
                                 stderr=f"{folder}/{job}.stderr", checkpoint=recipe.get("checkpoint"),
                                 checkpoint_result=checker.get("checkpoint_result"),
                                 checker=unit["source"], evidence=[{"file": login.name, "member": f"scheduler/{job}.json"}]))
            for host in hosts:
                if rows[host]["status"] != "closed":
                    continue
                path = root / f"{host}-evidence.tar.gz"
                replay = read_transport(path, expected_host=host, expected_job=job,
                                        expected_transport_sha256=digest_file(path), directory=f"job-{job}")
                events, witnesses, rank_notices = read_operations(replay, calls, staged, {"files": files, "shared_filesystem_roots": ["/nfshome"]})
                for event in events:
                    # These sealed fixed scientific fixtures carry the checked first-step allocation.
                    event["initial_step"] = event["step"] == "0" and event["rank"] is not None
                operations.extend(events)
                notices.extend((host, item) for item in rank_notices)
                for other_job, witness in witnesses:
                    proofs[other_job].append((job, witness))
                member = f"job-{job}/scontrol.txt"
                with tarfile.open(path) as worker:
                    snapshots[job].append((parse_snapshot(worker.extractfile(member).read().decode()),
                                           {"file": path.name, "member": member}))
        # The operator exported the contents of the fixture workspace after the
        # run. Join its regular member types only to a witnessed same-object pair.
        remote_root = Path(json.loads((staged / "fixture.json").read_bytes())["runtime"]).parent
        typed = defaultdict(list)
        members = {str(remote_root / member.name.removeprefix("harness/")): member
                   for member in archive.getmembers() if member.isfile() and member.name.startswith("harness/")}
        for operation in operations:
            path = operation.get("resolved_host_path")
            identity = operation.get("object_id")
            if operation["operation"] == "open" and operation["success"] and identity and path in members:
                typed[path, operation["host"], operation["boot"], *identity[-3:]].append(operation)
        for (path, *_), events in typed.items():
            if any(row.get("write") for row in events) and any(row.get("read") for row in events):
                witness = {"file": str(login), "member": members[path].name, "type": "regular"}
                for row in events:
                    row["regular"] = True
                    row["regular_evidence"] = witness

        archive_failures = sorted({host for unit in smokes for host, item in unit["worker_delivery"].items()
                                   if item["status"] not in ("closed", "missing")})
        links, _, bindings, creators = link_submissions(job_rows, snapshots, proofs, operations, archive_failures)
        units = make_units(staged, {"files": files}, calls, job_rows, operations, notices, links, creators)
        eligible = {question: sum(unit["eligible"] and unit["question"] == question for unit in units)
                    for question in QUESTIONS}
        sockets = Counter()
        witnesses = {}
        for operation in operations:
            if operation["operation"] != "connect" or not operation.get("address"):
                continue
            key = tuple(operation.get(field) for field in ("host", "job", "rank", "address", "port", "errno"))
            sockets[key] += 1
            witnesses.setdefault(key, operation["evidence"])
        connect_summary = [dict(host=host, job=job, rank=rank, address=address, port=port, errno=errno,
                                count=sockets[key], example=witnesses[key])
                           for key in sorted(sockets, key=repr)
                           for host, job, rank, address, port, errno in (key,)]
        return dict(score=score([unit for unit in units if unit["question"] in QUESTIONS], questions=QUESTIONS),
                    eligibility=eligible, bindings=bindings, hosts_by_job={r["job"]: r["hosts"] for r in job_rows},
                    scheduler=job_rows, receipt_issues=issues, observed_network_connects=connect_summary,
                    staging_inventories=staging_inventories)


def delays(rows: list[dict]) -> dict:
    values = [row["prolog_ms"] / 1000 for row in rows if row.get("prolog_ms") is not None]
    return dict(n=len(values), median_s=median(values) if values else None,
                p95_s=quantiles(values, n=20, method="inclusive")[18] if len(values) > 1 else None,
                min_s=min(values) if values else None, max_s=max(values) if values else None)


def peak_concurrency(gate_root: Path, tag: str) -> dict:
    events = defaultdict(list)
    for path in sorted(gate_root.glob(f"{tag}-gates-white-lion-node*.json")):
        retained = json.loads(path.read_bytes())
        labels = {row["job"]: row["name"] for row in retained["requests"]}
        for row in retained["receipts"]:
            wave = re.search(r"-wave([123])-node[1-4]-", labels.get(row["job"], ""))
            if wave and "started_ns" in row and "finished_ns" in row:
                events[wave[1], row["host"], row["boot"]].extend(
                    ((row["started_ns"], 1), (row["finished_ns"], -1)))
    output = defaultdict(dict)
    for (level, host, boot), edges in sorted(events.items()):
        running = peak = 0
        for _, change in sorted(edges):
            running += change
            peak = max(peak, running)
        if host in output[level]:
            raise ValueError(f"{host} changed boots within wave {level}")
        output[level][host] = dict(boot=boot, peak=peak)
    return output


def proxy(root: Path) -> dict:
    result = {}
    for host in (LOGIN, *(f"white-lion-node{number}" for number in range(1, 5))):
        folder = root / "proxy" / host
        if not (folder / "end.json").is_file():
            result[host] = dict(policy_stable=False, issues=["proxy end receipt missing"], log_sha256_verified=False)
            continue
        end = json.loads((folder / "end.json").read_bytes())
        log = folder / "access.log"
        verified = log.is_file() and digest_file(log) == end.get("access_log", {}).get("sha256")
        result[folder.name] = dict(policy_stable=end.get("policy_stable", False), issues=end["issues"],
                                   log_sha256_verified=verified,
                                   contents=access_rows(log.read_bytes()) if verified else None)
    return result


def review(root: Path, gate_root: Path, tag: str) -> dict:
    observation = native(root)
    (root / "review.json").write_text(json.dumps(observation, sort_keys=True) + "\n")
    gate = analyze(observation, root, gate_root, tag)
    waves = defaultdict(list)
    for row in gate["rows"]:
        match = re.search(r"-wave([123])-node[1-4]-", row.get("name", ""))
        if match:
            waves[match[1]].append(row)
    gate["by_wave"] = {level: dict(delays(rows), first_operations=sum(r["first_operation_captured"] for r in rows),
                                  ready=sum(r["status"] == "ready" for r in rows),
                                  closed=sum(r["worker_archive_closed"] for r in rows))
                      for level, rows in sorted(waves.items())}
    gate["peak_overlapping_prologs"] = peak_concurrency(gate_root, tag)
    gate["delay_all"] = delays(gate["rows"])
    allocations = defaultdict(list)
    for row in gate["rows"]:
        if row.get("prolog_ms") is not None:
            allocations[row["job"]].append(row["prolog_ms"])
    gate["allocation_maximum_per_host_delay"] = {
        "distribution": delays([{"prolog_ms": max(values)} for values in allocations.values()]),
        "milliseconds_by_job": {job: max(values) for job, values in sorted(allocations.items())},
    }
    science = science_review(root)["science"]
    scored = {workflow: projection(root, observation, workflow, [r for r in science if r["workflow"] == workflow])
              for workflow in sorted({r["workflow"] for r in science})}
    return dict(gate=gate, science=science, scoring=scored, q6_proxy=proxy(root),
                q8=dict(scored=False, attempts=[{name: r[name] for name in ("workflow", "job", "recipe", "verdict")}
                                                for r in science]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("gate_root", type=Path)
    cli.add_argument("tag")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    args.output.write_text(json.dumps(review(args.archive, args.gate_root, args.tag), sort_keys=True, indent=2) + "\n")
