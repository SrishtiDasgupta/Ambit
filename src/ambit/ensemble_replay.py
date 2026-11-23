"""Independently validate GR4J results and native member/input attribution."""
from hashlib import sha256
import json
from pathlib import Path

from .cavity_qualification_replay import _host
from .ensemble_controls import CASES, DIRECT, NAME, SCHEMA, WORKFLOW, commands_for
from .ensemble_science import MEMBERS, check, discrepancy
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


def ordinary(root: Path, assignment: dict, plan: dict, truth: dict) -> dict:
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
    row["commands_match"] = [c["command"] for c in calls] == assignment["commands"]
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
        science, view, gate = [get(f"work/{name}-0.json") for name in ("science-begin","view","enforcement")]
        policy = False
        worker_view = []
        if science and view and gate:
            witness = science["process_begin"]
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
            verdict = discrepancy(result.get("series",{}),truth["series"][m])
            attempts.append(dict(member=m,begin=begin,result=result,verdict=verdict,identity=correct_identity,
                                 artifact=prefix+f"work/{m}-result.json",
                                 artifact_sha256=sha256(members[prefix+f"work/{m}-result.json"]).hexdigest() if result else None,
                                 parameters_sha256=sha256(json.dumps(MEMBERS[m],separators=(",",":")).encode()).hexdigest()))
        row["jobs"].append(dict(job=job,case=job,job_id=job,steps=steps,source=launch["selected"],intended=launch["members"],
                   call_id=call["call_id"],receipt_prefix=prefix,scheduler=scheduler,policy=policy,views=worker_view,
                   scientific_argv=command,probe=view.get("probe"),attempts=attempts,object=get("slurm/forcing-object.json")))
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
    if not calls or {"journal/trial-begin.json","journal/trial-end.json"}-members.keys():
        return row
    actions = _login(root,login_actions(members,calls,case))["actions"]
    row["login_actions"] = actions
    submissions = [a["call_id"] for a in actions if a["argv"][0]=="/usr/bin/sbatch"]
    copies = [a for a in actions if a["argv"][0]=="/bin/cp"]
    staged = assignment["source"]!=DIRECT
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
                            and not row["cost"]["unresolved_submissions"] and copy_verified and row["commands_match"])
    return row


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
        for attempt in job["attempts"]:
            witness = attempt["begin"].get("process",{})
            attempt["native_verified"] = ((witness.get("host"),witness.get("boot_id"),witness.get("pid"))==
                (NODE,life["boot_id"],proc["pid"]) and start<=witness.get("observed_boottime_ns",0)<=end)


def replay(root: Path) -> dict:
    plan = read(root/"plan.json")
    fixture = root.parent/"ambit-ensemble-fixture-001/private-reference.json"
    if ((plan.get("schema"),plan.get("workflow"))!=(SCHEMA,WORKFLOW) or
        plan["checker_sha256"]!=pin(Path(__file__).with_name("ensemble_science.py")) or plan["reference_sha256"]!=pin(fixture)):
        raise ValueError("ensemble workflow, checker or reference digest differs")
    for assignment,(case,profile,groups,source) in zip(plan["assignments"],CASES,strict=True):
        if (assignment["case"],assignment["profile"],assignment["groups"],assignment["source"],assignment["commands"])!=(
                case,profile,[list(g) for g in groups],source,commands_for(groups,source)):
            raise ValueError("ensemble protocol changed")
    truth = read(fixture)
    rows = [ordinary(root,a,plan,truth) for a in plan["assignments"]]
    hosts = {h:file_host(root,h,plan) for h in plan["hosts"]}
    bind_worker(root,rows,hosts[NODE])
    for row,a in zip(rows,plan["assignments"]):
        jobs = row["jobs"]
        row["login_complete"] &= hosts[LOGIN][0]["selected_complete"]
        per_member = []
        for member in MEMBERS:
            attempts = [dict(attempt, attempt_id=f'{job["job"]}/0/0/{member}')
                        for job in jobs for attempt in job["attempts"] if attempt["member"] == member]
            per_member.append(dict(member=member, attempts=attempts, verdict=(row["science"] or {}).get("members",{}).get(member)))
        row["members"] = per_member
        row["assigned_members"] = len(MEMBERS)
        row["observed_member_attempts"] = sum(len(member["attempts"]) for member in per_member)
        row["completed_unique_members"] = sum(bool((member["verdict"] or {}).get("passed")) for member in per_member)
        denominator = row["completed_unique_members"]
        row["jobs_per_completed_member"] = len(jobs) / denominator if row["login_complete"] and denominator else None
        row["grouping_verified"] = (len(jobs)==len(a["groups"]) and all(
            j["intended"]==g and j["source"]==a["source"] and
            {v["member"] for v in j["attempts"] if v.get("native_verified") and v["identity"] and v["verdict"]["passed"]}==set(g)
            and len(j["attempts"])==len(g) for j,g in zip(jobs,a["groups"])))
        row["passed"] = bool(row.get("dispatch_passed") and row.get("interface_verified") and row.get("inputs_verified")
            and (row["science"] or {}).get("passed") and row["login_complete"] and row["grouping_verified"]
            and all(j["scheduler"] and j["policy"] and j["covered"] and any(
                o["result"]>=0 and o["verified_backing"] and not o["write"] for o in j["opens"]) for j in jobs))
    return dict(schema="ambit.ensemble-replay/v1",workflow=WORKFLOW,plan_sha256=pin(root/"plan.json"),
                hosts={h:v[0] for h,v in hosts.items()},cases=rows,passed=all(r["passed"] for r in rows))
