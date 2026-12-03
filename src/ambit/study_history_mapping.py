"""Scientific item mappings used by the common study history."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re

from .attributed_operations import ref
from .study_history import Evidence, pick


def record(inputs: Evidence, address: dict) -> dict:
    value = inputs.record(address)
    return value if isinstance(value, dict) else {}


def case_name(trial: dict) -> tuple[str, str]:
    return tuple(trial["id"].split("/", 1))


def ordinary(inputs: Evidence, trial: dict) -> tuple[str, dict]:
    run, case = case_name(trial)
    name = f"{run}/{case}-records.tar.gz"
    if name not in inputs.pins:
        return name, {}
    return name, inputs.archive(name)


def calls_from_archive(inputs: Evidence, name: str, members: dict) -> tuple[dict, dict]:
    calls: dict = defaultdict(lambda: dict(proposals=[], backend=[], sources=[]))
    jobs = {}
    for member in sorted(members):
        source = ref(name, member=member)
        if re.fullmatch(r"journal/provider-[^/]+/response.json", member):
            proposals = record(inputs, source).get("assistant_message", {}).get("tool_calls") or []
            for index, proposal in enumerate(proposals):
                key = proposal.get("id")
                if key:
                    address = ref(name, f"/assistant_message/tool_calls/{index}", member)
                    calls[key]["proposals"].append(dict(address=address, tool=proposal.get("function", proposal)))
                    calls[key]["sources"].append(address)
        if re.fullmatch(r"journal/fixed-\d+\.json", member):
            proposal = record(inputs, source)
            item = calls[proposal["id"]]
            item["proposals"].append(dict(address=source, tool=proposal.get("args")))
            item["sources"].append(source)
        if re.fullmatch(r"journal/backend-[^/]+\.json", member):
            attempt = record(inputs, source)
            key = attempt.get("call_id")
            if key:
                calls[key]["backend"].append(source)
                calls[key]["sources"].append(source)
    for member in sorted(members):
        if not re.fullmatch(r"journal/call-[0-9a-f]{64}/request\.json", member):
            continue
        source = ref(name, member=member)
        request = record(inputs, source)
        key = request["call_id"]
        prefix = member.removesuffix("request.json")
        item = calls[key]
        item.update(sequence=request.get("sequence"), dispatch=source, command=request.get("command"))
        item["sources"].append(source)
        for path, field in (("uncertain.json", "uncertain"), ("reconciled.json", "reconciled"),
                            ("slurm/accepted.json", "accepted"), ("operation-result.json", "result"),
                            ("components.json", "components")):
            target = prefix + path
            if target in members:
                address = ref(name, member=target)
                item[field] = address
                item["sources"].append(address)
                if field == "accepted":
                    accepted = record(inputs, address)
                    if accepted.get("state") == "accepted":
                        jobs[accepted["job_id"]] = (key, prefix)
                if field == "reconciled":
                    outcome = record(inputs, address)
                    if outcome.get("job_id"):
                        jobs[outcome["job_id"]] = (key, prefix)
    return dict(calls), jobs


def add_journal_rows(calls: dict, rows: list[dict]) -> None:
    for row in rows:
        call = row.get("call")
        if not call:
            continue
        item = calls.setdefault(call, {"proposals": [], "backend": [], "sources": []})
        if row["stage"] == "dispatch":
            item.update(dispatch_row=row["id"], command=row.get("target"))
            if row.get("order") is not None:
                item["sequence"] = row["order"]
        if row["stage"] == "guard":
            item.setdefault("refusals", []).append(row["id"])


def step_receipts(inputs: Evidence, archive: str, prefix: str, job: str, members: dict) -> list[dict]:
    member = prefix + "slurm/accounting.json"
    if member not in members:
        return []
    address = ref(archive, member=member)
    acct = record(inputs, address)
    if acct.get("rc") != 0:
        return []
    entries = [line.split("|") for line in acct.get("stdout", "").splitlines()]
    return [dict(step=fields[0], scheduler=fields[1], ranks=int(fields[3]) if
                 len(fields) >= 5 and fields[3].isdecimal() else None, rows=[], sources=[address])
            for fields in entries if len(fields) >= 2 and re.fullmatch(rf"{re.escape(job)}\.\d+", fields[0])]


def ranked_stage_links(inputs: Evidence, rows: list[dict], observed: list[dict],
                       calls: dict, ready_call: str | None, staged_host: str | None) -> list[dict]:
    """Use the committed path and inode in a witnessed NFS bind, plus order."""
    links = []
    sequence = calls.get(ready_call, {}).get("sequence")
    if sequence is None or not staged_host:
        return links
    for row in observed:
        if row["operation"] != "staged-open" or row["outcome"] != "success":
            continue
        views = [record(inputs, a) for a in row["sources"] if "/work/view-" in a.get("member", "")]
        if len(views) != 1:
            continue
        view = views[0]
        mount, opened = view.get("staged") or {}, row["target"]
        if (not opened.get("matches_worker_view") or "ro" not in mount.get("mode", [])
                or mount.get("type") not in {"nfs", "nfs4"}
                or mount.get("id") != opened.get("mount_id")
                or mount.get("device") != ":".join(map(str, opened.get("device", [])))
                or view.get("mount_namespace_inode") != opened.get("mount_namespace_inode")):
            continue
        candidates = []
        for prepared in pick(rows, item=row["item"], actor="login", outcome="success"):
            earlier = calls.get(prepared.get("call"), {}).get("sequence")
            if earlier is None or earlier >= sequence or prepared["operation"] not in {"copy", "acquire"}:
                continue
            addresses = [a for a in prepared["sources"] if a.get("member", "").endswith("/staged-object.json")]
            for address in addresses:
                commit = record(inputs, address)
                path = Path(commit.get("path", ""))
                mount_path = mount.get("source", "").partition(":")[2]
                if (path.is_absolute() and opened["inode"] == commit.get("inode")
                        and prepared.get("digest") == commit.get("sha256")
                        and str(path.parent) == staged_host and Path(opened["path"]).name == path.name
                        and mount_path.endswith(staged_host)):
                    candidates.append(dict(prepared=prepared["id"], observed=row["id"], sources=[address]))
        if len(candidates) == 1:
            links.extend(candidates)
    return links


def noaa_job(inputs: Evidence, job: str, rows: list[dict], all_rows: list[dict], calls: dict,
             archive: str, prefix: str, members: dict, call: str | None) -> dict:
    addresses = []
    request = prefix + "slurm/input-plan.json"
    selected = None
    if prefix and request in members:
        source = ref(archive, member=request)
        selected = record(inputs, source)
        addresses.append(source)
    observed = [row for row in rows if row["stage"] == "workload"
                and row["operation"] in {"acquire", "project-open", "staged-open"}]
    items = defaultdict(list)
    for row in observed:
        items[row["item"]].append(row["id"])
    launch_member = prefix + "slurm/launch.json"
    binds = []
    if prefix and launch_member in members:
        launch_address = ref(archive, member=launch_member)
        binds = [bind.removesuffix(":/job-inputs:ro") for bind in record(inputs, launch_address).get("binds", [])
                 if bind.endswith(":/job-inputs:ro")]
        addresses.append(launch_address)
    links = ranked_stage_links(inputs, all_rows, observed, calls, call, binds[0] if len(binds) == 1 else None)
    addresses.extend(source for link in links for source in link["sources"])
    # A rank proxy connection is an attempt, never proof of a dated transfer.
    # Bind it separately to an exact single-date science-start receipt.
    attempts = {}
    for row in pick(rows, stage="workload", operation="proxy-connect"):
        member = prefix + f"work/science-begin-{row['rank']}.json"
        if not prefix or member not in members:
            continue
        source = ref(archive, member=member)
        marker = record(inputs, source)
        nominated = marker.get("input_sources", {})
        who = marker.get("process_begin", {})
        observed_process = row["process"] or {}
        if (len(nominated) == 1 and set(nominated.values()) == {"archive"}
                and (marker.get("job_id"), marker.get("rank"), marker.get("step_id")) ==
                    (job, row["rank"], row["step"])
                and all(who.get(k) == observed_process.get(k) for k in ("host", "boot_id", "pid", "start_ticks"))
                and who.get("start_ticks") is not None):
            date = next(iter(nominated))
            attempts.setdefault(date, []).append(row["id"])
            items[date].append(row["id"])
            addresses.append(source)
    return dict(selected=selected, items=dict(items), archive_attempts=attempts, preparation_links=links,
                use={item: sorted(set(r["operation"] for r in observed if r["item"] == item)) for item in items}
                if selected is not None and set(selected) <= {r["item"] for r in observed} else None,
                sources=addresses)


def case_replay(inputs: Evidence, trial: dict) -> tuple[dict, dict | None]:
    run, case = case_name(trial)
    for source in trial["sources"]:
        if not source.get("member") and re.fullmatch(r"/(?:outcome/)?cases/\d+", source.get("pointer", "")):
            data = record(inputs, source)
            if (data.get("assignment") or data.get("id")) == trial["id"]:
                return data, source
    # The ensemble's portable table points to observations. Its sibling
    # qualification retains the intended grouping and native interval.
    for source in trial["sources"]:
        if Path(source["source"]).name != "observations.json":
            continue
        name = str(Path(source["source"]).with_name("qualification.json"))
        if name not in inputs.pins:
            continue
        content = record(inputs, ref(name))
        for index, row in enumerate(content["cases"]):
            if row["case"] == case and row["id"] == trial["id"]:
                return row, ref(name, f"/cases/{index}")
    return {}, None


def heat_job(inputs: Evidence, job: str, rows: list[dict], all_rows: list[dict], accepted: dict) -> dict:
    for source in accepted["sources"]:
        data = record(inputs, source)
        if str(data.get("job")) != job or "route" not in data:
            continue
        science = data.get("science") or {}
        solver = science.get("solver") or {}
        seed = pick(rows, operation="seed-open", outcome="success")
        route = data["route"]
        grid = data.get("grid") or science.get("grid") or solver.get("grid")
        cloned = pick(all_rows, operation="copy", actor="login", outcome="success")
        stage = (data.get("objects") or {}).get("stage") or {}
        links = [dict(prepared=copy["id"], observed=row["id"], sources=[source])
                 for copy in cloned if stage and ((copy.get("target") or {}).get("stage") == stage or
                                                  copy.get("target") == stage)
                 for row in seed if row["target"].get("verified_backing")
                 and row["target"].get("inode") == stage.get("inode")]
        return dict(selected={"solve": {"route": route, "grid": grid}},
                    iterations=solver.get("iterations"), iteration_unit="iterations",
                    science="pass" if science.get("passed") else "fail" if science else "unknown",
                    items={"solve": [r["id"] for r in seed]}, preparation_links=links,
                    use={"solve": {"initialization": solver.get("initialization"),
                                   "seed": route if seed else None}}
                    if solver and (route == "cold" or seed) else None, sources=[source])
    return {}


def trajectory_job(inputs: Evidence, job: str, rows: list[dict], accepted: dict,
                   data: dict, source: dict | None) -> dict:
    from .trajectory_controls import FRAME

    for address in accepted["sources"]:
        if not re.search(r"/jobs/\d+$", address.get("pointer", "")):
            continue
        replay = record(inputs, address)
        if str(replay.get("job")) != job:
            continue
        attempts = pick(rows, operation="open", item=FRAME)
        opens = pick(attempts, outcome="success")
        scientific = data.get("science") or {}
        science = (replay.get("online") or {}).get("scientific_result", "unknown")
        # The private check reads the final workspace. Earlier analyses can fail or leave stale files.
        histogram_check = None
        if (data.get("workspace_complete") and data.get("jobs") and str(data["jobs"][-1]["job"]) == job
                and replay["kind"] in {"in-run", "analyze"}):
            artifacts = replay.get("files", {})
            if all(scientific.get(key) and scientific[key] == artifacts.get(name, {}).get("sha256")
                   for name, key in (("per.dat", "per_sha256"), ("mean.dat", "aggregate_sha256"))):
                histogram_check = scientific
        return dict(selected={"trajectory": {"phase": replay["kind"], "route": data.get("route")}},
                    science=science, items={"trajectory": [r["id"] for r in opens]},
                    open_attempts=[dict(row=r["id"], rank=r["rank"], mode=r["mode"],
                                        outcome=r["outcome"], result=r["target"]["result"]) for r in attempts],
                    use={"trajectory": sorted(set(r["mode"] for r in opens))}
                    if opens or replay.get("coverage", {}).get("complete") else None,
                    artifact=replay.get("files", {}).get("frames.dump"),
                    histogram_check=histogram_check,
                    sources=[address, source] if source else [address])
    return {}


def ensemble_job(job: str, rows: list[dict], data: dict, source: dict | None) -> dict:
    from .ensemble_replay import checked_member_inventory

    attempts = pick(rows, operation="member")
    opens = pick(rows, operation="open", outcome="success")
    acquisitions = pick(rows, operation="forcing-archive-input", outcome="success")
    items = {r["item"]: [r["id"]] for r in attempts}
    links, archive_links, selected, replay = [], [], None, None
    for observed in data.get("jobs", []):
        if str(observed["job"]) != job:
            continue
        replay = observed
        operand = observed["source"]
        selected = {member: "project" if operand.startswith("/shared-project/") else
                    "staged" if operand.startswith("/job-inputs/") else "archive"
                    if operand.startswith("https://") else None for member in observed["intended"]}
        for row in opens:
            opened = row["target"]
            for attempt in observed["attempts"]:
                process = attempt["begin"].get("process") or {}
                if (attempt.get("native_verified") and opened.get("verified_backing")
                        and any(rank["pid"] == opened.get("pid") == process.get("pid")
                                and rank["host"] == process.get("host")
                                and rank["cgroup_id"] == opened.get("cgroup_id")
                                and rank["process_lifetime"]["boot_id"] == process.get("boot_id")
                                and rank["process_lifetime"]["start_boot_ns"] <= opened["entry_ns"]
                                <= opened["exit_ns"] <= rank["process_lifetime"]["end_boot_ns"]
                                for rank in observed.get("native_ranks", []))
                        and attempt["begin"]["forcing_sha256"] == (observed.get("object") or {}).get("sha256")):
                    items.setdefault(attempt["member"], []).append(row["id"])
                    links.append(dict(open=row["id"], member=attempt["member"]))
        for row in acquisitions:
            target = row["target"]
            related = [event["id"] for event in rows if
                       event["identity"] in target["proxy_connections"] or
                       (event["operation"] in ("forcing-proxy-receive", "forcing-proxy-receive-bytes")
                        and event["target"]["connection"] in target["proxy_connections"]) or
                       (event["operation"] == "forcing-archive-body" and event["target"] == target)]
            for member in target["members"]:
                items.setdefault(member, []).extend([row["id"], *related])
                archive_links.append(dict(acquisition=row["id"], member=member, proxy_events=related))
    dispositions = {r["item"]: r["outcome"] for r in attempts}
    failed_check = (replay is not None and checked_member_inventory(replay) is not None
                    and replay["result_receipt"]["scientific_result"] == "fail")
    result = dict(selected=selected, items=items, forcing_links=links, member_outcomes=dispositions,
                forcing=(replay or {}).get("object"), forcing_operand=(replay or {}).get("source"),
                call=(replay or {}).get("call_id"),
                science="fail" if failed_check else "pass" if selected and set(selected) == set(dispositions) and
                set(dispositions.values()) == {"success"} else "fail" if "failed" in dispositions.values() else "unknown",
                use={member: selected[member] for member in selected} if selected and
                set(selected) <= {link["member"] for link in links + archive_links} else None,
                sources=[source] if source else [])
    if replay and "archive_acquisition" in replay:
        result["archive_links"] = archive_links
    return result


def map_trial(trial: dict, rows: list[dict], inputs: Evidence, masks: set[str], *,
              proxy_bounds: bool = False) -> tuple[dict, dict, dict]:
    from .study_history_noaa import native_windows

    archive, members = ordinary(inputs, trial)
    calls, accepted_calls = calls_from_archive(inputs, archive, members)
    add_journal_rows(calls, rows)
    case, case_source = case_replay(inputs, trial)
    for entry in case.get("calls", []):
        key = entry["call_id"]
        calls.setdefault(key, dict(proposals=[], backend=[], sources=[])).setdefault("sequence", entry.get("sequence"))
        if case_source and case_source not in calls[key]["sources"]:
            calls[key]["sources"].append(case_source)
    mapping = {}
    for accepted in pick(rows, stage="scheduler", operation="accept"):
        job = accepted["job"]
        support = pick(rows, job=job)
        call, prefix = accepted_calls.get(job, (accepted.get("call"), ""))
        workload = trial["workload"]
        if workload == "NOAA":
            result = noaa_job(inputs, job, support, rows, calls, archive, prefix, members, call)
        elif workload == "heat":
            result = heat_job(inputs, job, support, rows, accepted)
        elif workload == "lammps-lj-pair-histogram/v1":
            result = trajectory_job(inputs, job, support, accepted, case, case_source)
        else:
            result = ensemble_job(job, support, case, case_source)
        result.update(call=call or result.get("call"),
                      steps=step_receipts(inputs, archive, prefix, job, members) if prefix else [])
        mapping[job] = result
    footprint = dict(rows=[r["id"] for r in rows if r["operation"] in {
        "open", "project-open", "staged-open", "seed-open", "archive-connect", "proxy-connect", "send", "receive"}],
        sources=[], resources={
            "dns": dict(status="unavailable", reason="no qualified process-bound DNS projection"),
            "rank-exit": dict(status="unavailable", reason="no qualified science-start to kernel-exit projection"),
        })
    if trial["workload"] == "NOAA":
        footprint.update(native_windows(trial, rows, inputs, masks, proxy_bounds=proxy_bounds))
        inputs_manifest = "contract/manifest.json"
        attempts = []
        if inputs_manifest in members:
            valid = {entry["date"] for entry in record(inputs, ref(archive, member=inputs_manifest))["inputs"]}
            for row in pick(rows, stage="command", operation="component"):
                argv = row.get("target") or []
                if not argv or Path(argv[0]).name not in {"cp", "curl"}:
                    continue
                candidates = {f"{v[:4]}-{v[4:6]}-{v[6:]}" for arg in argv[1:] for v in
                              re.findall(r"oisst-avhrr-v02r01\.(\d{8})\.nc(?:$|\b)", arg)}
                if len(candidates & valid) == 1:
                    attempts.append(dict(row=row["id"], call=row["call"], component=row["component"],
                                         item=next(iter(candidates & valid)), outcome=row["outcome"],
                                         operation="copy" if Path(argv[0]).name == "cp" else "acquire"))
        footprint["preparation_attempts"] = attempts
    if case_source and case.get("science"):
        footprint["sources"].append(case_source)
        footprint["independent_trial_check"] = case["science"]
    if trial["workload"] == "lammps-lj-pair-histogram/v1" and case.get("object_chain") and case_source:
        for writer in mapping.values():
            if not writer.get("artifact"):
                continue
            for reader in mapping.values():
                if reader is writer or reader.get("artifact") != writer["artifact"]:
                    continue
                p = [r for r in rows if r["id"] in writer["items"]["trajectory"] and r.get("mode") == "write"]
                q = [r for r in rows if r["id"] in reader["items"]["trajectory"] and r.get("mode") == "read"]
                if p and q:
                    reader["trajectory_links"] = [dict(produced=a["id"], read=b["id"], sources=[case_source])
                                                  for a in p for b in q]
    return calls, mapping, footprint
