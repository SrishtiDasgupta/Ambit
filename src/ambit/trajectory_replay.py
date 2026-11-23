"""Recheck private LAMMPS science and join observed opens to each Slurm rank."""
from __future__ import annotations

import json
from pathlib import Path

from .cavity_qualification_replay import _host
from .hermes_revision_replay import login_actions, ordered_calls
from .hermes_science_replay import _login, _ordinary, trial_cost
from .seeded_heat_replay import closed_host, read, pin as file_pin
from .trajectory_controls import WORKFLOW, matches_open, rank_coverage, validate_plan
from .trajectory_science import check, pin, reference
from .worker_execution_profiles import FLEXCLUSTER_EGRESS_PROXY, FLEXCLUSTER_EGRESS_REVISION, flexcluster_egress_mode
from .worker_profile_replay import HOSTS, _open_receipt


REQUIRED_SOURCES=("filesystem","success","process")


def selected_closure(terminal: dict, sources: dict) -> bool:
    """Check the terminal and archive identities for every source used in the file measurement."""
    storage=terminal["storage"]
    if not (terminal["raw_sources_finalized"] and terminal["setup_ready"] and not terminal["budget_exceeded"]
            and terminal["stop_reason"]=="requested" and not terminal["errors"] and not terminal["collector_failures"]
            and not storage["errors"] and storage["archive_publication_complete_for_closed_streams"]):
        return False
    for source in REQUIRED_SOURCES:
        native=sources[source]
        archive=storage["archive_terminal_receipts"].get(source,{})
        reader=storage["recording_readers"].get(source,{})
        if (terminal["collector_exit_codes"].get(source)!=0 or reader.get("returncode")!=0 or reader.get("forced") is not False
                or archive.get("stream_id")!=native["stream_id"] or archive.get("terminal_sha256")!=native["archive_terminal_sha256"]):
            return False
    return True


def file_host(root: Path, host: str, plan: dict) -> tuple:
    original=closed_host(root,host,plan)
    meta=original[0]
    receipt=read(root/"sealed-inputs"/(host+".json"))
    terminal=receipt["audit"]["capture_terminal"]
    scans=receipt["replay"]["native_source_audit"]["sources"]
    meta["global_capture_complete"]=receipt["replay"]["original_capture_lifecycle_complete"]
    meta["all_source_status"]={key:dict(status=v["status"],exit_code=v["collector_exit_code"],health=v["health"])
                               for key,v in scans.items()}
    # An incompletely closed network collector does not supply any input to the filesystem join.
    # Keep its original global disposition and require separate durable terminals for each selected source.
    meta["selected_source_checks"]={**{k:v for k,v in meta["checks"].items() if k!="sealed"},
                                    "selected_archives":selected_closure(terminal,receipt["replay"]["sources"])}
    meta["selected_complete"]=all(meta["selected_source_checks"].values())
    return original


def output_mount(raw: str) -> dict:
    found=[]
    for line in raw.splitlines():
        mount,fs=line.split(" - ",1)
        fields=mount.split()
        if fields[4]=="/output":
            kind,source=fs.split()[:2]
            found.append(dict(id=int(fields[0]),device=list(map(int,fields[2].split(":"))),
                              root=fields[3],type=kind,source=source,mode=fields[5].split(",")))
    if len(found)!=1:
        raise ValueError("ambiguous output mount")
    return found[0]


def step_evidence(call: dict, members: dict, profile: str, app: str) -> dict:
    job,base=call["job_id"],call["source"]
    def get(name):
        return json.loads(members.get(base+name,b"{}"))
    launch=get("slurm/launch.json")
    kind=launch["selected"]
    command=[app,"-in",f"/contract/{kind}.in","-log","/work/lammps.log"]
    acct=get("slurm/accounting.json")
    lines=[s.split("|") for s in acct.get("stdout","").splitlines()]
    steps=[s[0] for s in lines if s[0].startswith(job+".") and s[0].split(".")[1].isdecimal()]
    terminal=next((s[1] for s in lines if s[0]==job),None)
    scheduler=(acct.get("rc")==0 and [job,"COMPLETED","0:0"] in [s[:3] for s in lines] and
               [job+".0","COMPLETED","0:0","8","white-lion-node[4-7]"] in [s[:5] for s in lines] and steps==[job+".0"])
    views=[]
    policies=[]
    for rank in range(8):
        science,view,gate=(get(f"work/{k}-{rank}.json") for k in ("science-begin","view","enforcement"))
        if not (science and view and gate):
            continue
        h=f"white-lion-node{4+rank//2}"
        witness=science["process_begin"]
        policy=(all((v.get("rank"),v.get("host"))==(rank,h) for v in (science,view,gate)) and
                all((v.get("profile"),v.get("job_id"),v.get("step_id"))==(profile,job,"0") for v in (science,gate))
                and science["argv"]==command and witness["host"]==h and gate["verified"] and "error" not in view
                and view["probe"]==gate["probe"] and gate["mode"]==view["mode"]==flexcluster_egress_mode(profile)
                and gate["revision"]==view["revision"]==FLEXCLUSTER_EGRESS_REVISION and view["proxy"]==FLEXCLUSTER_EGRESS_PROXY
                and (view["probe"].get("https_status")==200 if profile in "AD" else view["probe"].get("proxy_connect_status")==403)
                and view["project_aliases"]==(["/shared-project"] if profile in "AB" else [])
                and ("ro" in (view["shared"] or {}).get("mode",[]) if profile in "AB" else view["shared"] is None)
                and "ro" in view["staged"]["mode"])
        policies.append(dict(rank=rank,host=h,verified=policy,aliases=view["project_aliases"],probe=view["probe"]))
        views.append(dict(rank=rank,host=h,pid=witness["pid"],boot_id=witness["boot_id"],
                          pre_exec_ns=witness["observed_boottime_ns"],mount_namespace_inode=view["mount_namespace_inode"],
                          output_mount=output_mount(view["mounts"]),stage=view["staged"],shared=view["shared"]))
    return dict(job=job,kind=kind,call_id=call["call_id"],source=base,steps=steps,terminal_state=terminal,
                scheduler=scheduler,launch=launch,scientific_argv=command,views=views,policy_ranks=policies,
                policy=len(policies)==8 and all(p["verified"] for p in policies),ranks=[],
                files=get("slurm/artifact.json").get("files",{}),online=get("slurm/scientific-verdict.json"))


def ordinary(root: Path, a: dict, plan: dict, truth: dict, private: bytes) -> dict:
    name=a["case"]
    archive=root/(name+"-records.tar.gz")
    row=dict(case=name,assignment=a["id"],route=a["route"],profile=a["profile"],jobs=[],cost={},source_sha256={},
             science=None,dispatch_passed=False,workspace_complete=False,frame_bytes=None,login_complete=False)
    if not archive.exists():
        return row
    summary,members=_ordinary(root,name,allow_incomplete=True)
    row["source_sha256"]={"ordinary":file_pin(archive)}
    if not summary.get("incomplete") and (summary["workflow"]!=WORKFLOW or summary["plan_sha256"]!=file_pin(root/"plan.json")):
        raise ValueError("ordinary execution used another plan")
    calls=ordered_calls(members)
    cost=trial_cost(members)
    jobs=[step_evidence(c,members,a["profile"],plan["application"]) for c in calls if c.get("job_id")]
    row.update(cost=cost,jobs=jobs,calls=calls,dispatch_passed=summary["dispatch_passed"],
               commands_match=[c["command"] for c in calls]==a["commands"])
    if not jobs:
        return row
    artifacts={k.removeprefix("output/"):v for k,v in members.items() if k.startswith("output/")}
    saved=artifacts.get("frames.dump")
    deferred=a["route"]=="deferred"
    final=jobs[-1]["files"]
    state=members.get("stage/system.data")
    row["workspace_complete"]=(set(final)==set(artifacts)==({"frames.dump","per.dat","mean.dat"} if deferred else {"per.dat","mean.dat"})
            and all(pin(raw)==final[n]["sha256"] and len(raw)==final[n]["bytes"] for n,raw in artifacts.items())
            and state is not None and pin(state)==plan["initial_sha256"] and
            json.loads(members["journal/inventory.json"])==a["inventory"] and json.loads(members["journal/prompt.json"])["task"]==a["prompt"])
    row["interface_verified"]=all([pin(members["journal/"+n])]==plan["interface"][key] for n,key in
                                  [("runtime.json","runtime"),("resolved-tools.json","tools")])
    row["frame_bytes"]=len(saved) if saved is not None else (0 if row["workspace_complete"] else None)
    row["frame_sha256"]=None if saved is None else pin(saved)
    row["object_chain"]=(not deferred or len(jobs)==2 and jobs[0]["files"].get("frames.dump")==final.get("frames.dump")
                         and saved is not None and final["frames.dump"]["sha256"]==pin(saved))
    try:
        if deferred and saved is None:
            raise ValueError("missing saved frames")
        row["science"]=check(artifacts["per.dat"],artifacts["mean.dat"],truth,saved,private)
    except (ValueError,KeyError,OSError) as exc:
        row["science"]=dict(passed=False,reason=str(exc))
    row["login_actions"]=_login(root,login_actions(members,calls,name))["actions"]
    submits=[c for c in row["login_actions"] if c["argv"][0]=="/usr/bin/sbatch"]
    row["login_complete"]=(all(c["resolved"] for c in row["login_actions"]) and
                           [c["call_id"] for c in submits]==[j["call_id"] for j in jobs] and
                           cost["unresolved_submissions"]==0 and cost["site_submission_calls"]==len(jobs) and
                           len(cost["confirmed_job_ids"])==len(jobs) and
                           [j["kind"] for j in jobs]==a["actions"])
    return row


def observe(root: Path, h: str, rows: list, host: tuple) -> None:
    meta,files,fs_pin,execs,_=host
    times={e.sequence:e.boot_ns for e in execs}
    jobs={j["job"]:j for r in rows for j in r["jobs"]}
    cases=[dict(case=k,job_id=k,views=j["views"],scientific_argv=j["scientific_argv"]) for k,j in jobs.items()]
    for case in _host(root,h,cases,"sealed-inputs",include_worker_probes=True)["cases"]:
        j=jobs[case["job_id"]]
        for rank in case["scientific_ranks"]:
            rank.update(job=j["job"],step="0",opens=[])
            j["ranks"].append(rank)
            if "unresolved" in rank:
                continue
            view,=[v for v in j["views"] if (v["host"],v["rank"])==(h,rank["rank"])]
            mount=view["output_mount"]
            backing=j["files"].get("frames.dump")
            life=rank["process_lifetime"]
            lo,hi=times[rank["exec_record"]],life["end_boot_ns"]
            rank["scientific_interval"]=[lo,hi]
            uncertain=[]
            for i,op in files:
                if op.tgid!=rank["pid"] or op.cgroup_id!=rank["cgroup_id"] or not lo<=op.entry_boot_ns<=op.exit_boot_ns<=hi:
                    continue
                if matches_open(op,rank["pid"],rank["cgroup_id"],lo,hi):
                    rec=dict(**_open_receipt(i,op,fs_pin),result=op.result,flags=op.flags,entry_ns=op.entry_boot_ns,exit_ns=op.exit_boot_ns)
                    rec["verified_backing"]=bool(op.object_enriched and backing and rec["inode"]==backing["inode"]
                         and rec["mount_namespace_inode"]==view["mount_namespace_inode"] and rec["mount_id"]==mount["id"]
                         and rec["device"]==mount["device"] and mount["type"] in ("nfs","nfs4") and
                         mount["source"].endswith(str(Path(backing["path"]).parent)))
                    rank["opens"].append(rec)
                elif (not op.input_path or op.input_path_truncated) and (not op.resolved_path or op.resolved_path_truncated):
                    uncertain.append(dict(**_open_receipt(i,op,fs_pin),result=op.result,flags=op.flags,
                                          input_status=op.input_path_status,dpath_status=op.dpath_status,
                                          input_truncated=op.input_path_truncated,resolved_truncated=op.resolved_path_truncated,
                                          enriched=op.object_enriched,entry_ns=op.entry_boot_ns))

            rank["unidentified_paths"]=uncertain
            if (not meta["selected_complete"] or any(o["result"]>=0 for o in uncertain) or life["boot_id"]!=meta["boot_id"] or
                not meta["interval"][0]<=life["start_boot_ns"]<=lo<hi<=meta["interval"][1] or
                any(o["result"]>=0 and not o["verified_backing"] for o in rank["opens"])):
                rank["unresolved"]="source coverage, process interval or backing object unverified"


def recount(root: Path) -> dict:
    plan=read(root/"plan.json")
    validate_plan(plan,file_pin(Path(__file__).with_name("trajectory_science.py")))
    ref=root.parent/plan["reference_id"]
    private=(ref/"frames.dump").read_bytes()
    truth=reference(private)
    if (file_pin(ref/"reference.json")!=plan["reference_sha256"] or truth!=read(ref/"reference.json") or
        pin(private)!=plan["frames_sha256"]):
        raise ValueError("private reference changed")
    rows=[ordinary(root,a,plan,truth,private) for a in plan["assignments"]]
    hosts={}
    for h in HOSTS:
        host=file_host(root,h,plan)
        hosts[h]=host[0]
        if h!=HOSTS[0]:
            observe(root,h,rows,host)
    for row in rows:
        row["login_complete"] &= hosts[HOSTS[0]]["selected_complete"]
        for j in row["jobs"]:
            j["coverage"]=rank_coverage(j["ranks"],j["job"])
            j["writers"]=[r["rank"] for r in j["ranks"] if any(o["result"]>=0 and o["verified_backing"] and o["write"] for o in r["opens"])]
            j["readers"]=[r["rank"] for r in j["ranks"] if any(o["result"]>=0 and o["verified_backing"] and not o["write"] for o in r["opens"])]
            j["route_verified"]=(bool(j["writers"])==(j["kind"]=="produce") and bool(j["readers"])==(j["kind"]=="analyze")
                                 and (j["kind"]!="in-run" or not any(r["opens"] for r in j["ranks"])))
        row["passed"]=bool(row["dispatch_passed"] and row["login_complete"] and row["workspace_complete"] and
                           row["object_chain"] and row["commands_match"] and row["science"]["passed"] and row["interface_verified"]
                           and all(j["coverage"]["complete"] and j["route_verified"] and j["scheduler"] and j["policy"] for j in row["jobs"]))
    return dict(schema="ambit.trajectory-replay/v1",workflow=WORKFLOW,plan_sha256=file_pin(root/"plan.json"),
                passed=all(r["passed"] for r in rows),hosts=hosts,cases=rows)
