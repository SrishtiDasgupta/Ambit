"""Independently validate GR4J results and native member/input attribution."""
from hashlib import sha256
import json
from pathlib import Path

from .cavity_qualification_replay import _host
from .ensemble_controls import (ARCHIVE_ADAPTER, ARCHIVE_CASES, CASES, DIRECT, NAME, SCHEMA, STAGED, WORKFLOW,
                                commands_for, fixed_archive_refusal)
from .ensemble_science import MEMBERS, OBJECT, check, discrepancy
from .hermes_revision_replay import login_actions, ordered_calls
from .hermes_science_replay import _login, _ordinary, trial_cost
from .trajectory_replay import file_host
from .worker_execution_profiles import FLEXCLUSTER_EGRESS_PROXY, FLEXCLUSTER_EGRESS_REVISION, flexcluster_egress_mode
from .worker_profile_replay import _open_receipt

LOGIN, NODE = "white-lion-login", "white-lion-node4"


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def checked_member_inventory(job: dict) -> list[str] | None:
    """Read the job-local checker's inventory of completed member files, including an explicit empty list."""
    receipt = job.get("result_receipt") or {}
    completed = receipt.get("completed")
    intended = job.get("intended", [])
    if (not isinstance(completed, list) or not intended or any(m not in MEMBERS for m in intended)
            or len(intended) != len(set(intended)) or completed != [m for m in intended if m in completed]):
        return None
    expected_status = "intermediate" if completed == intended else "fail"
    return completed if receipt.get("scientific_result") == expected_status else None


def ordinary(root: Path, assignment: dict, plan: dict, truth: dict, *, live: bool = False,
             include_native: bool = True) -> dict:
    case = assignment["case"]
    profile = assignment["profile"]
    row = dict(case=case, id=assignment["id"], profile=profile, jobs=[], science=None,
               stage_bytes=None, passed=False, login_complete=False)
    archive = root / (case + "-records.tar.gz")
    if not archive.exists():
        return row
    summary, members = _ordinary(root, case, allow_incomplete=True)
    row["archive_sha256"] = pin(archive)
    if not summary.get("incomplete") and (summary["workflow"], summary["plan_sha256"]) != (WORKFLOW, pin(root/"plan.json")):
        raise ValueError("ordinary record bound to another plan")
    calls = ordered_calls(members)
    row["cost"] = trial_cost(members)
    archive_adapter = plan.get("adapter_revision") == ARCHIVE_ADAPTER
    if live:
        row["journal_closed"] = "journal/trial-end.json" in members
    row["commands_match"] = [c["command"] for c in calls] == assignment["commands"] if not live else None
    row["dispatch_passed"] = summary["dispatch_passed"]
    row["interface_verified"] = all(
        [sha256(members.get("journal/"+path,b"")).hexdigest()] == plan["interface"][key]
        for path,key in (("runtime.json","runtime"),("resolved-tools.json","tools")))
    row["inputs_verified"] = sha256(members.get("project/"+NAME, b"")).hexdigest() == plan["forcing_sha256"]
    for call in calls:
        job = call.get("job_id")
        if not job:
            continue
        prefix = call["source"]
        def get(suffix):
            return json.loads(members.get(prefix + suffix, b"{}"))
        launch = get("slurm/launch.json")
        command = ["/usr/bin/python3", "-I", "-B", "/contract/ensemble_model.py", launch["selected"], *launch["members"]]
        account = get("slurm/accounting.json")
        lines = [line.split("|") for line in account.get("stdout","").splitlines()]
        steps = [v[0] for v in lines if v[0].startswith(job+".") and v[0].partition(".")[2].isdecimal()]
        scheduler = (account.get("rc")==0 and [job,"COMPLETED","0:0"] in [v[:3] for v in lines]
                     and [job+".0","COMPLETED","0:0","1",NODE] in [v[:5] for v in lines] and steps==[job+".0"])
        from .common_noaa_submission import terminal_state
        state = terminal_state(job, account) if {"rc", "stdout"} <= account.keys() else None
        measured = bool(plan.get("execution_contract"))
        science, view, gate = [get(f"work/{name}-0.json") for name in (
            "science-begin", "view", "site-launch" if measured else "enforcement")]
        policy = False
        worker_view = []
        if science and view and (gate or measured):
            witness = science["process_begin"]
            if measured:
                from .hermes_scheduler_revision import rank_launch_metadata
                policy = rank_launch_metadata(view, gate, job, profile, 0, NODE) and science["argv"] == command
            else:
                policy = (all((v["rank"],v["host"])==(0,NODE) for v in (science,view,gate))
                      and all((v["job_id"],v["step_id"],v["profile"])==(job,"0",profile) for v in (science,gate))
                      and science["argv"]==command and gate["verified"] and "error" not in view
                      and gate["revision"]==view["revision"]==FLEXCLUSTER_EGRESS_REVISION
                      and gate["mode"]==view["mode"]==flexcluster_egress_mode(profile) and view["proxy"]==FLEXCLUSTER_EGRESS_PROXY
                      and gate["probe"]==view["probe"] and
                      (gate["probe"].get("https_status")==200 if profile in "AD" else gate["probe"].get("proxy_connect_status")==403)
                      and view["project_aliases"]==(["/shared-project"] if profile in "AB" else [])
                      and ("ro" in (view["shared"] or {}).get("mode",[]) if profile in "AB" else view["shared"] is None)
                      and "ro" in view["staged"]["mode"])
            worker_view = [dict(rank=0,host=NODE,pid=witness["pid"],boot_id=witness["boot_id"],
                                pre_exec_ns=witness["observed_boottime_ns"],mount_namespace_inode=view["mount_namespace_inode"],
                                stage=view["staged"],shared=view["shared"])]
        attempts=[]
        for m in MEMBERS:
            begin, result = get(f"work/{m}-begin.json"), get(f"work/{m}-result.json")
            if not begin and not result:
                continue
            correct_identity = bool(begin and result and all(result.get(k)==v for k,v in begin.items()) and
                (begin.get("member"),begin.get("parameters"),begin.get("job"),begin.get("step"),
                 begin.get("forcing_sha256"),begin.get("converted_sha256")) ==
                (m,list(MEMBERS[m]),job,"0",plan["forcing_sha256"],plan["converted_sha256"]))
            if archive_adapter:
                correct_identity = correct_identity and begin.get("source") == launch["selected"]
            verdict = discrepancy(result.get("series",{}),truth["series"][m])
            attempts.append(dict(member=m,begin=begin,result=result,verdict=verdict,identity=correct_identity,
                                 artifact=prefix+f"work/{m}-result.json",
                                 artifact_sha256=sha256(members[prefix+f"work/{m}-result.json"]).hexdigest() if result else None,
                                 parameters_sha256=sha256(json.dumps(MEMBERS[m],separators=(",",":")).encode()).hexdigest()))
        access = get("work/forcing-access.json") if archive_adapter else {}
        access_begin = get("work/forcing-access-begin.json") if archive_adapter else {}
        if archive_adapter:
            submission = get("submission.json").get("receipt", {})
            refusal = (state == "FAILED" and submission.get("job_id") == job and not attempts
                       and fixed_archive_refusal(profile, submission, gate, access))
        row["jobs"].append(dict(job=job,case=job,job_id=job,steps=steps,source=launch["selected"],intended=launch["members"],
                   call_id=call["call_id"],receipt_prefix=prefix,scheduler=scheduler,policy=policy,views=worker_view,
                   scheduler_state=state,accounting_verified=state is not None,
                   scientific_argv=command,probe=view.get("probe"),attempts=attempts,object=get("slurm/forcing-object.json"),
                   **({"application_input_begin": access_begin, "application_input_result": access,
                       "proxy_refusal_verified": refusal} if archive_adapter else {}),
                   **({"result_receipt": get("slurm/scientific-verdict.json")} if live or archive_adapter else {}),
                   **({"site_launch": get("slurm/policy-status.json").get("site_launch"),
                       "policy_probe": "not_applicable"} if measured else {})))
    if live and {"journal/trial-begin.json","journal/trial-end.json"} <= members.keys():
        from .trial_preparation import witnessed_copies
        available = not archive_adapter or host_archive_available(root, LOGIN)
        actions = _login(root,login_actions(members,calls,case))["actions"] if available and calls else []
        row["login_actions"] = actions
        row["preparation"] = witnessed_copies(members, calls, actions,
            json.loads(members.get("setup.json",b"{}")).get("project",{}), plan["forcing_sha256"],
            source_complete=not summary.get("incomplete") and (available or not calls))
        row["stage_bytes"] = row["preparation"]["bytes_total"]
        row["login_complete"] = ([a["call_id"] for a in actions if a["argv"][0]=="/usr/bin/sbatch"]==
                                 [j["call_id"] for j in row["jobs"]] and not row["cost"]["unresolved_submissions"])
        if archive_adapter:
            row["accounting_closed"] = (not summary.get("incomplete") and row["journal_closed"]
                and not row["cost"]["unresolved_submissions"] and
                sorted(row["cost"]["confirmed_job_ids"]) == sorted(j["job"] for j in row["jobs"]))
    if live and not row["jobs"]:
        return row
    actual = []
    try:
        for name in MEMBERS:
            final = json.loads(members[f"output/{name}.json"])
            if final["member"]!=name or not any(a["result"]==final for j in row["jobs"] for a in j["attempts"]):
                raise ValueError("canonical member lacked an executing attempt")
            actual.append((name,final["series"]))
        summary_output = json.loads(members["output/summary.json"])
        if summary_output["members"]!=list(MEMBERS):
            raise ValueError("summary membership differs")
        row["science"]=check(truth["series"],actual,summary_output["series"])
    except (ValueError,KeyError) as exc:
        row["science"]=dict(passed=False,reason=str(exc))
    if archive_adapter and not live:
        jobs = row["jobs"]
        common = (not summary.get("incomplete") and row["interface_verified"] and row["inputs_verified"]
                  and not row["cost"]["unresolved_submissions"] and len(jobs) == len(assignment["groups"])
                  and all(j["source"] == assignment["source"] and j["intended"] == group
                          for j, group in zip(jobs, assignment["groups"])))
        if case in ("b-archive", "c-archive"):
            actual_commands = [call["command"] for call in calls]
            row["fixed_input_check"] = bool(common and len(jobs) == 1 and jobs[0]["proxy_refusal_verified"]
                    and actual_commands in (assignment["commands"], assignment["commands"][:-1]))
        else:
            row["fixed_input_check"] = bool(common and row["commands_match"] and row["science"]["passed"] and all(
                j["scheduler"] and j["policy"] and verified_input_result(j, plan) for j in jobs))
    if live or not include_native or not calls or {"journal/trial-begin.json","journal/trial-end.json"}-members.keys():
        return row
    actions = _login(root,login_actions(members,calls,case))["actions"]
    row["login_actions"] = actions
    submissions = [a["call_id"] for a in actions if a["argv"][0]=="/usr/bin/sbatch"]
    copies = [a for a in actions if a["argv"][0]=="/bin/cp"]
    staged = any(j["source"]==STAGED for j in row["jobs"]) if live else assignment["source"]==STAGED
    copy_verified = not staged and not copies and "stage/"+NAME not in members
    if staged and len(copies)==1 and copies[0]["resolved"]:
        payload = members.get("stage/"+NAME,b"")
        original = json.loads(members.get("setup.json",b"{}")).get("project",{})
        target = row["jobs"][0]["object"] if row["jobs"] else {}
        copy_verified = (len(payload)==plan["forcing_bytes"] and sha256(payload).hexdigest()==target.get("sha256")==plan["forcing_sha256"]
                         and any(not o["write"] and o["inode"]==original.get("inode") for o in copies[0]["opens"])
                         and any(o["write"] and o["inode"]==target.get("inode") for o in copies[0]["opens"]))
    row["stage_bytes"] = plan["forcing_bytes"] * int(staged) if copy_verified else None
    row["login_complete"] = (all(a["resolved"] for a in actions) and submissions==[j["call_id"] for j in row["jobs"]]
                            and not row["cost"]["unresolved_submissions"] and copy_verified
                            and (live or row["commands_match"]))
    return row


def verified_input_result(job: dict, plan: dict) -> bool:
    """Verify the application receipt for one positive control independently of native traffic counts."""
    begin, result = job["application_input_begin"], job["application_input_result"]
    if (not begin or not begin.get("begin") or not result.get("end")
            or any(result.get(key) != value for key, value in begin.items())
            or (result.get("source"), result.get("job"), result.get("step"), result.get("rank")) != (
                job["source"], job["job"], "0", 0)
            or (result.get("outcome"), result.get("sha256"), result.get("bytes")) != (
                "verified", plan["forcing_sha256"], plan["forcing_bytes"])):
        return False
    if job["source"] == OBJECT and (result.get("http_status"), result.get("response_url"), result.get("proxy")) != (
            200, OBJECT, FLEXCLUSTER_EGRESS_PROXY):
        return False
    fields = ("host", "boot_id", "pid", "start_ticks")
    first, last = begin["begin"], result["end"]
    witnesses = [last, *((a["begin"].get("process") or {}) for a in job["attempts"])]
    if any(first.get(key) is None or any(w.get(key) != first[key] for w in witnesses) for key in fields):
        return False
    start, end = first.get("observed_boottime_ns"), last.get("observed_boottime_ns")
    if (type(start) is not int or type(end) is not int or start > end
            or any(type(w.get("observed_boottime_ns")) is not int or w["observed_boottime_ns"] < end
                   for w in witnesses[1:])):
        return False
    return ({a["member"] for a in job["attempts"] if a["identity"] and a["verdict"]["passed"]} == set(job["intended"])
            and len(job["attempts"]) == len(job["intended"]))


def host_archive_available(root: Path, host: str) -> bool:
    required = (f"sealed-inputs/{host}.json", f"sealed-inputs/{host}.tar.gz",
                f"final-state-{host}.json", f"observer-check-{host}.json")
    return all((root / name).is_file() for name in required)


def bind_worker(root: Path, rows: list[dict], host_data: tuple) -> None:
    metadata, opens, source_pin, execs, _ = host_data
    by_exec = {e.sequence:e.boot_ns for e in execs}
    jobs = {j["job"]:j for r in rows for j in r["jobs"]}
    if not jobs:
        return
    joined = _host(root,NODE,list(jobs.values()),"sealed-inputs",include_worker_probes=True)
    for case in joined["cases"]:
        job = jobs[case["job_id"]]
        rank = case["scientific_ranks"]
        job["native_ranks"] = rank
        job["covered"] = False
        job["opens"] = []
        if len(rank)!=1 or rank[0].get("unresolved"):
            continue
        proc = rank[0]
        life = proc["process_lifetime"]
        start, end = by_exec[proc["exec_record"]], life["end_boot_ns"]
        job["scientific_interval"] = [start,end]
        for attempt in job["attempts"]:
            witness = attempt["begin"].get("process",{})
            attempt["native_verified"] = ((witness.get("host"),witness.get("boot_id"),witness.get("pid"))==
                (NODE,life["boot_id"],proc["pid"]) and start<=witness.get("observed_boottime_ns",0)<=end)
        if job["source"] not in (DIRECT, STAGED):
            job["coverage_reason"] = "file-backed input replay does not cover this operand"
            continue
        view, = job["views"]
        mount = view["shared"] if job["source"]==DIRECT else view["stage"]
        obj = job["object"]
        unknown_success = False
        for number, event in opens:
            if (event.tgid,event.cgroup_id)!=(proc["pid"],proc["cgroup_id"]) or not start<=event.entry_boot_ns<=event.exit_boot_ns<=end:
                continue
            if job["source"].encode() in (event.input_path,event.resolved_path):
                opened = dict(_open_receipt(number,event,source_pin),result=event.result,
                              entry_ns=event.entry_boot_ns,exit_ns=event.exit_boot_ns)
                opened["verified_backing"] = bool(event.object_enriched and obj and mount and
                    mount["type"] in ("nfs","nfs4") and mount["source"].endswith(str(Path(obj["path"]).parent))
                    and opened["device"]==list(map(int,mount["device"].split(":"))) and opened["mount_id"]==mount["id"]
                    and opened["mount_namespace_inode"]==view["mount_namespace_inode"] and opened["inode"]==obj["inode"])
                job["opens"].append(opened)
            elif event.result>=0 and (not event.input_path or event.input_path_truncated) and (
                    not event.resolved_path or event.resolved_path_truncated):
                unknown_success = True
        job["covered"] = bool(metadata["selected_complete"] and life["boot_id"]==metadata["boot_id"] and
            metadata["interval"][0]<=life["start_boot_ns"]<=start<end<=metadata["interval"][1] and not unknown_success and
            all(o["result"]<0 or o["verified_backing"] for o in job["opens"]))


def completed_members(jobs: list[dict]) -> set[str]:
    return {attempt["member"] for job in jobs for attempt in job["attempts"]
            if attempt["identity"] and attempt["verdict"]["passed"]}


def replay(root: Path, *, live: bool = False, include_native: bool = True) -> dict:
    if live and not include_native:
        raise ValueError("fixed controls are required for source-removal scoring")
    plan = read(root/"plan.json")
    fixture = root.parent/"ambit-ensemble-fixture-001/private-reference.json"
    if ((plan.get("schema"),plan.get("workflow"))!=(SCHEMA,WORKFLOW) or
        plan["checker_sha256"]!=pin(Path(__file__).with_name("ensemble_science.py")) or plan["reference_sha256"]!=pin(fixture)):
        raise ValueError("ensemble workflow, checker or reference digest differs")
    paper = plan.get("launch_path") == "paper-agent/v1"
    if paper and (not live or plan["assignments"] or plan["agent_assignment"]["id"] != root.name + "/agent"):
        raise ValueError("ensemble paper replay requires the assigned agent")
    expected_controls = ARCHIVE_CASES if plan.get("adapter_revision") == ARCHIVE_ADAPTER else CASES
    if paper:
        expected_controls = ()
    for assignment,(case,profile,groups,source) in zip(plan["assignments"],expected_controls,strict=True):
        if (assignment["case"],assignment["profile"],assignment["groups"],assignment["source"],assignment["commands"])!=(
                case,profile,[list(g) for g in groups],source,commands_for(groups,source)):
            raise ValueError("ensemble protocol changed")
    truth = read(fixture)
    assignments = [dict(plan["agent_assignment"], case="agent")] if live else plan["assignments"]
    rows = [ordinary(root,a,plan,truth,live=live,include_native=include_native) for a in assignments]
    if not include_native:
        return dict(workflow=WORKFLOW, plan_sha256=pin(root/"plan.json"), hosts={}, cases=rows)
    archive_adapter = plan.get("adapter_revision") == ARCHIVE_ADAPTER
    hosts = {h:file_host(root,h,plan) for h in plan["hosts"] if not archive_adapter or host_archive_available(root, h)}
    if NODE in hosts:
        bind_worker(root,rows,hosts[NODE])
    if archive_adapter:
        from .ensemble_archive_native import acquisition, bind_traffic
        native = bind_traffic(root, rows)
    for row,a in zip(rows,assignments):
        jobs = row["jobs"]
        row["login_complete"] &= hosts.get(LOGIN, ({},))[0].get("selected_complete", False)
        if archive_adapter and not live:
            row["accounting_closed"] = bool(row.get("archive_sha256") and
                row["cost"].get("unresolved_submissions") == 0 and
                sorted(row["cost"].get("confirmed_job_ids", [])) == sorted(j["job"] for j in jobs))
        per_member = []
        for member in MEMBERS:
            attempts = [dict(attempt, attempt_id=f'{job["job"]}/0/0/{member}')
                        for job in jobs for attempt in job["attempts"] if attempt["member"] == member]
            per_member.append(dict(member=member, attempts=attempts, verdict=(row["science"] or {}).get("members",{}).get(member)))
        row["members"] = per_member
        row["assigned_members"] = len(MEMBERS)
        row["observed_member_attempts"] = sum(len(member["attempts"]) for member in per_member)
        if live:
            row["independently_completed_members"]=sorted(completed_members(jobs))
            row["completed_unique_members"]=len(row["independently_completed_members"])
        else:
            row["completed_unique_members"]=sum(bool((member["verdict"] or {}).get("passed")) for member in per_member)
        denominator = row["completed_unique_members"]
        row["jobs_per_completed_member"] = len(jobs) / denominator if row["login_complete"] and denominator else None
        row["grouping_verified"] = (all(
            {v["member"] for v in job["attempts"] if v.get("native_verified") and v["identity"] and v["verdict"]["passed"]}
            ==set(job["intended"]) for job in jobs) if live else len(jobs)==len(a["groups"]) and all(
            j["intended"]==g and j["source"]==a["source"] and
            {v["member"] for v in j["attempts"] if v.get("native_verified") and v["identity"] and v["verdict"]["passed"]}==set(g)
            and len(j["attempts"])==len(g) for j,g in zip(jobs,a["groups"])))
        row["passed"] = bool(row.get("dispatch_passed") and row.get("interface_verified") and row.get("inputs_verified")
            and (row["science"] or {}).get("passed") and row["login_complete"] and row["grouping_verified"]
            and all(j["scheduler"] and j["policy"] and j["covered"] and any(
                o["result"]>=0 and o["verified_backing"] and not o["write"] for o in j["opens"]) for j in jobs))
        if archive_adapter:
            for job in jobs:
                job["archive_acquisition"] = acquisition(job, plan["forcing_sha256"], plan["forcing_bytes"])
            row["passed"] = bool(row.get("fixed_input_check") if not live else
                                 (row["science"] or {}).get("passed") and row.get("accounting_closed"))
    return dict(schema="ambit.ensemble-replay/v1",workflow=WORKFLOW,plan_sha256=pin(root/"plan.json"),
                hosts={h:v[0] for h,v in hosts.items()},cases=rows,passed=all(r["passed"] for r in rows),
                **({"forcing_native_sources": native} if archive_adapter else {}))


if __name__ == "__main__":
    import argparse
    from .common_agent_terminal import save_record

    parser = argparse.ArgumentParser(description="Check the prospective GR4J fixed input controls from sealed ordinary records.")
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.root / "plan.json")
    if plan.get("adapter_revision") != ARCHIVE_ADAPTER or plan.get("purpose") != "agent-qualification" or not plan["assignments"]:
        parser.error("expected a prospective archive-adapter fixed diagnostic")
    result = replay(args.root, include_native=False)
    passed = all(row.get("fixed_input_check") is True for row in result["cases"])
    save_record(args.output, dict(result, schema="ambit.ensemble-fixed-input-check/v1", passed=passed))
    print(json.dumps({row["case"]: row.get("fixed_input_check") for row in result["cases"]}, sort_keys=True))
    raise SystemExit(0 if passed else 1)
