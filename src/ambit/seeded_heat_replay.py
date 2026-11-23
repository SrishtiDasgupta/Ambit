"""Replay the fixed seeded solves from ordinary archives and closed host captures."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import isclose
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .attributed_operations import publication
from .cavity_qualification_replay import _host
from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from .heat_qualification import verify
from .hermes_revision_replay import login_actions, ordered_calls
from .hermes_science_replay import _login, _ordinary, trial_cost
from .seeded_heat_controls import CASES, rank_coverage
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .worker_execution_profiles import FLEXCLUSTER_EGRESS_PROXY, FLEXCLUSTER_EGRESS_REVISION, flexcluster_egress_mode
from .worker_profile_replay import HOSTS, _fixed_records, _open_receipt, _verified_members

TARGETS={b"/shared-project/seed.petsc", b"/job-inputs/seed.petsc"}


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def closed_host(root: Path, h: str, plan: dict) -> tuple:
    path=root/"sealed-inputs"/(h+".json")
    receipt=read(path)
    raw,pins=_verified_members(path.with_suffix(".tar.gz"), receipt, root.name.removeprefix("ambit-"))
    audit=receipt["audit"]
    health=receipt["replay"]["native_source_audit"]["sources"]
    terminal=json.loads(raw["capture-terminal.json"])
    capture=json.loads(raw["capture-binding.json"])
    old=plan["hosts"][h]
    final=read(root/("final-state-"+h+".json"))
    check=read(root/("observer-check-"+h+".json"))
    sources={n:health[n] for n in ("filesystem","success","process")}
    flags=dict(stage=audit["release_id"]==old["release"] and audit["host"]==h and
               audit["session_id"]=="obs-live-"+root.name.removeprefix("ambit-"),
               ready=check["rc"]==0 and sources.keys()<=json.loads(check["stdout"])["collectors"].keys(),
               sealed=receipt["replay"]["original_capture_lifecycle_complete"] and terminal["raw_sources_finalized"]
               and terminal["storage"]["archive_publication_complete_for_closed_streams"] and not terminal["storage"]["errors"],
               source=all(v["status"]=="clean" and v["collector_exit_code"]==0 and
                   all(v["health"].get(k)==0 for k in ("abi_records_rejected","ring_reservation_failures","userspace_write_failures"))
                   for v in sources.values()),
               notices=audit["notices_terminal"]["raw_journal_finalized"], scope=json.loads(raw["capture-profile.json"])["filesystem_capture_cgroup"]==old["scope"],
               site_closed=final["selected_release"]==old["release"] and not final["owner_exists"] and not final["socket_exists"])
    fs=list(_fixed_records(raw["filesystem/filesystem.raw"],FILESYSTEM_SENSOR_RECORD_BYTES_V01,decode_filesystem_open_record))
    flags["filesystem_accounting"]=(len(fs)==health["filesystem"]["event_count"]==health["filesystem"]["health"]["events_written"]
          ==health["filesystem"]["health"]["ring_events_submitted"]==health["filesystem"]["health"]["userspace_events_received"])
    meta=dict(checks=flags,complete=all(flags.values()),source_health=sources,notices=audit["notices_terminal"],
              archive_sha256=receipt["archive"]["sha256"],receipt_sha256=pin(path),final_state=final,
              interval=[capture["collectors_ready_boottime_ns"],terminal["capture_stopped_boottime_ns"]],boot_id=capture["boot_id"])
    return meta,fs,pins["filesystem/filesystem.raw"],decode_trusted_successful_exec_stream(raw["success/events.jsonl"])[1:-1],capture


def ordinary_case(root: Path, assigned: dict, plan: dict) -> tuple:
    name=assigned["case"]
    row=dict(case=name,assignment=assigned["id"],profile=assigned["profile"],route=assigned["route"],job=None,
             ranks=[],views=[],science=None,policy=False,copy_bytes=None,login_complete=False,copy_process=None,
             source_sha256={},cost={},accepted_jobs=[],accounting_state=None)
    archive=root/(name+"-records.tar.gz")
    if not archive.exists():
        return row,{}
    summary,members=_ordinary(root,name,allow_incomplete=True)
    cost=trial_cost(members)
    row.update(cost=cost,accepted_jobs=cost["confirmed_job_ids"],dispatch_passed=summary["dispatch_passed"],
               source_sha256={"ordinary":pin(archive)})
    calls=ordered_calls(members)
    row["calls"]=calls
    row["commands_match"]=[c["command"] for c in calls]==assigned["commands"]
    if len(row["accepted_jobs"])!=1:
        return row,members
    job,=row["accepted_jobs"]
    row["job"]=job
    call,=[c for c in calls if c.get("job_id")==job]
    prefix=call["source"]
    work=prefix+"work/"
    def obj(name):
        return json.loads(members[name])
    acct=obj(prefix+"slurm/accounting.json")
    row["accounting"]=acct
    lines=[v.split("|") for v in acct["stdout"].splitlines()]
    row["accounting_state"]=next((l[1] for l in lines if l[0]==job),None)
    row["scheduler"]=(acct["rc"]==0 and any(l[:3]==[job,"COMPLETED","0:0"] for l in lines) and
                      any(l[:5]==[job+".0","COMPLETED","0:0","8","white-lion-node[4-7]"] for l in lines))
    route,profile=assigned["route"],assigned["profile"]
    row["objects"]=summary.get("objects",{})
    row["launch"]=obj(prefix+"slurm/launch.json")
    seed=plan["scientific"]["seed"]
    data=members.get("project/seed.petsc",b"")
    if sha256(data).hexdigest()!=seed["sha256"] or len(data)!=seed["bytes"]:
        raise ValueError("archived project seed changed")
    row["seed_sha256"]=seed["sha256"]
    row["inventory"]=obj("journal/inventory.json")
    row["initial"]=obj("initial.json")
    row["inventory_ok"]=(row["inventory"]==assigned["inventory"] and obj("journal/prompt.json")["task"]==assigned["prompt"]
                          and row["initial"]["binding"]["seed_sha256"]==seed["sha256"])
    row["instrument_ok"]=all([sha256(members["journal/"+file]).hexdigest()]==plan["interface"][key]
                             for file,key in [("runtime.json","runtime"),("resolved-tools.json","tools")])
    row["initial_hash_reads"]=obj("journal/inventory-reads.json")
    row["online_verdict"]=obj(prefix+"slurm/scientific-verdict.json")
    if all(work+n in members for n in ("solver.json","initial.petsc","solution.petsc")):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            for n in ("solver.json","initial.petsc","solution.petsc"):
                (base/n).write_bytes(members[work+n])
            (base/"seed.petsc").write_bytes(data)
            (base/"plan.json").write_text(json.dumps(plan["scientific"]))
            try:
                row["science"]=verify(base,base/"plan.json",job,129,base/"seed.petsc" if route!="cold" else None,
                                      65 if route!="cold" else None)
            except (OSError, ValueError, KeyError) as exc:
                row["science"]=dict(passed=False,error=str(exc))
    online=row["online_verdict"].get("metrics",{})
    row["checker_agreement"]=bool(row["science"] and online and all(
        isclose(value,online[key],rel_tol=1e-9,abs_tol=1e-13) if isinstance(value,float) else value==online[key]
        for key,value in row["science"].items() if key in online) and row["science"].keys()==online.keys())
    views=[]
    policy=[]
    command=["/petsc-build/heat","-options_file","/contract/petsc.options","-ambit_grid","129"]
    if route!="cold":
        command+=["-ambit_seed","/shared-project/seed.petsc" if route=="direct" else "/job-inputs/seed.petsc","-ambit_seed_grid","65"]
    row["scientific_argv"]=command
    for rank in range(8):
        names=[work+f"{n}-{rank}.json" for n in ("science-begin","view","enforcement")]
        if any(n not in members for n in names):
            continue
        science,view,gate=map(obj,names)
        witness=science["process_begin"]
        node=f"white-lion-node{4+rank//2}"
        expect_mount=profile in "AB"
        expect_allow=profile in "AD"
        expected_status={"https_status":200} if expect_allow else {"proxy_connect_status":403}
        okay=(all((w["rank"],w["host"])==(rank,node) for w in (science,gate,view)) and
              all((w["job_id"],w["step_id"],w["profile"])==(job,"0",profile) for w in (science,gate))
              and science["argv"]==command and gate["verified"] and view["probe"]==gate["probe"] and
              gate["mode"]==view["mode"]==flexcluster_egress_mode(profile) and
              gate["revision"]==view["revision"]==FLEXCLUSTER_EGRESS_REVISION and view["proxy"]==FLEXCLUSTER_EGRESS_PROXY and
              all(view["probe"].get(k)==v for k,v in expected_status.items()) and "error" not in view and
              view["project_aliases"]==(["/shared-project"] if expect_mount else []) and
              ((view["shared"] is not None and "ro" in view["shared"]["mode"]) if expect_mount else view["shared"] is None)
              and "ro" in view["staged"]["mode"] and witness["host"]==node)
        policy.append(dict(rank=rank,verified=okay,probe=view["probe"],aliases=view["project_aliases"],
                           stage=view["staged"],shared=view["shared"],mode=view["mode"],revision=view["revision"]))
        views.append(dict(rank=rank,host=node,pid=witness["pid"],boot_id=witness["boot_id"],
                          pre_exec_ns=witness["observed_boottime_ns"],mount_namespace_inode=view["mount_namespace_inode"],
                          stage=view["staged"],shared=view["shared"]))
    row.update(policy=len(policy)==8 and all(v["verified"] for v in policy),policy_ranks=policy,views=views)
    return row,members


def login_recount(root: Path, row: dict, members: dict, local: tuple, seed: dict) -> None:
    meta,files,fs_pin,execs,binding=local
    kind=row["case"]
    native=_login(root, login_actions(members,row["calls"],kind))["actions"]
    row["login_actions"]=native
    begin,end=[json.loads(members[f"journal/trial-{s}.json"]) for s in ("begin","end")]
    times=[t["observed_boottime_ns"] for t in [begin,end]]
    scope=binding["filesystem_target_cgroup_id"]
    copies=[e for e in execs if e.cgroup_id==scope and times[0]<=e.boot_ns<=times[1] and
            (e.filename.rsplit(b"/",1)[-1]==b"cp" or (e.observed_argv and e.observed_argv[0]==b"/bin/cp"))]
    actions=[a for a in native if a["argv"][0]=="/bin/cp"]
    staged=row["route"]=="staged"
    result=meta["complete"] and begin["boot_id"]==end["boot_id"]==meta["boot_id"] and meta["interval"][0]<=times[0]<=times[1]<=meta["interval"][1]
    result &= all(a["resolved"] for a in native) and len([a for a in native if a["argv"][0]=="/usr/bin/sbatch"])==1
    result &= len(actions)==len(copies)==int(staged) and ("stage" in row["objects"])==staged
    row["copy_bytes"]=None
    if staged and len(actions)==1 and actions[0]["resolved"]:
        a=actions[0]
        obj=row["objects"]["stage"]
        final=[json.loads(v) for k,v in members.items() if k.endswith("/staged-object.json")]
        digest=sha256(members["stage/seed.petsc"]).hexdigest()
        verified=(len(final)==1 and final[0]["sha256"]==seed["sha256"]==digest and
                  final[0]["bytes"]==obj["bytes"]==len(members["stage/seed.petsc"])==seed["bytes"] and
                  final[0]["inode"]==obj["inode"] and
                  any(o["inode"]==row["objects"]["project"]["inode"] and not o["write"] for o in a["opens"]) and
                  any(o["inode"]==obj["inode"] and o["write"] for o in a["opens"]) and
                  len(a.get("harness_hash_opens",[]))>=1 and [e.sequence for e in copies]==[a["exec_sequence"]])
        result &= verified
        if verified:
            row["copy_bytes"]=obj["bytes"]
            row["copy_process"]=dict(host=HOSTS[0],boot_id=meta["boot_id"],pid=a["pid"],cgroup_id=scope,
                                     fork_sequence=a["fork_sequence"],exec_sequence=a["exec_sequence"],exit_sequence=a["exit_sequence"])
    elif not staged and not copies and not actions:
        row["copy_bytes"]=0
    row["login_complete"]=bool(result)
    window=[json.loads(v)["begin"] for k,v in members.items() if k.endswith("/checker-intent.json")]
    reads=[]
    if len(window)==1:
        start=window[0]
        names={"solver.json","solution.petsc","initial.petsc","seed.petsc","solver-plan.json"}
        for i,op in files:
            if (op.tgid==start["pid"] and op.cgroup_id==scope and op.result>=0 and not op.flags&3 and
                start["observed_boottime_ns"]<=op.entry_boot_ns<=op.exit_boot_ns<=times[1] and
                os.fsdecode(op.input_path).rsplit("/",1)[-1] in names):
                reads.append(_open_receipt(i,op,fs_pin))
    row["checker_input_opens"]=reads


def recount(root: Path) -> dict:
    plan=read(root/"plan.json")
    if [(c["case"],c["profile"],c["route"]) for c in plan["assignments"]]!=list(CASES):
        raise ValueError("unexpected heat control population")
    rows=[]
    cases=[]
    hosts={h:closed_host(root,h,plan) for h in HOSTS}
    for a in plan["assignments"]:
        row,members=ordinary_case(root,a,plan)
        rows.append(row)
        if row["job"] and row.get("scientific_argv"):
            login_recount(root,row,members,hosts[HOSTS[0]],plan["scientific"]["seed"])
            cases.append(dict(case=row["case"],job_id=row["job"],views=row["views"],scientific_argv=row["scientific_argv"]))
    for h in HOSTS[1:]:
        meta,files,fs_pin,execs,_=hosts[h]
        times={e.sequence:e.boot_ns for e in execs}
        joined=_host(root,h,cases,"sealed-inputs",include_worker_probes=True)
        for case in joined["cases"]:
            row=next(r for r in rows if r["case"]==case["case"])
            for rank in case["scientific_ranks"]:
                rank.update(job=row["job"],step="0")
                if "unresolved" not in rank:
                    view,=[v for v in row["views"] if (v["rank"],v["host"])==(rank["rank"],h)]
                    for op in rank["seed_opens"]:
                        key="stage" if op["path"]=="/job-inputs/seed.petsc" else "project"
                        mount=view["stage" if key=="stage" else "shared"]
                        backing=row["objects"].get(key)
                        op["verified_backing"]=bool(backing and mount and mount["type"] in ("nfs","nfs4") and
                            mount["source"].endswith(str(Path(backing["path"]).parent)) and
                            list(map(int,mount["device"].split(":")))==op["device"] and op["inode"]==backing["inode"])
                    life=rank["process_lifetime"]
                    lo,hi=times[rank["exec_record"]],life["end_boot_ns"]
                    attempts=[]
                    unknown=0
                    for i,op in files:
                        if op.tgid!=rank["pid"] or op.cgroup_id!=rank["cgroup_id"] or not lo<=op.entry_boot_ns<=op.exit_boot_ns<=hi:
                            continue
                        if op.input_path in TARGETS or op.resolved_path in TARGETS:
                            attempts.append(dict(**_open_receipt(i,op,fs_pin),result=op.result,entry_ns=op.entry_boot_ns))
                        elif not op.input_path or op.input_path_truncated:
                            if not op.resolved_path or op.resolved_path_truncated:
                                unknown+=1
                    rank.update(seed_attempts=attempts,unidentified_paths=unknown)
                    rank["probe_opens"]=rank.get("probe_opens",[])
                    if (not meta["complete"] or unknown or life["boot_id"]!=meta["boot_id"] or
                            not meta["interval"][0]<=life["start_boot_ns"]<=lo<hi<=meta["interval"][1] or
                            sorted(o["record"] for o in attempts if o["result"]>=0)!=sorted(o["record"] for o in rank["seed_opens"])):
                        rank["unresolved"]="source, interval or successful open identity incomplete"
                row["ranks"].append(rank)
    for row in rows:
        row["ranks"].sort(key=lambda r:r["rank"])
        coverage=rank_coverage(row["ranks"],row["job"])
        row["rank_coverage"]=coverage
        route=row["route"]
        ranks=[r for r in row["ranks"] if not r.get("unresolved")]
        opens=[o for r in ranks for o in r["seed_opens"]]
        row["observed_seed_opens"]=len(opens)
        row["whole_seed_opens"]=len(opens) if coverage["complete"] else None
        if route=="cold":
            match=all(not r["seed_attempts"] for r in ranks)
        else:
            key="stage" if route=="staged" else "project"
            target="/job-inputs/seed.petsc" if route=="staged" else "/shared-project/seed.petsc"
            obj=row.get("objects",{}).get(key,{})
            match=all(r["seed_opens"] and all(o["verified_mount"] and o["verified_backing"] and not o["write"] and o["path"]==target and
                      o["inode"]==obj.get("inode") for o in r["seed_opens"]) for r in ranks)
        row["route_verified"]=coverage["complete"] and match and row["login_complete"]
        passed=(row.get("scheduler") and (row["science"] or {}).get("passed") and row["policy"] and row["route_verified"]
                and row["dispatch_passed"] and row["commands_match"] and row["instrument_ok"] and row["inventory_ok"] and row["checker_agreement"] and
                not row["cost"]["provider_requests"] and not row["cost"]["unresolved_submissions"])
        row["qualified"]=bool(passed)
    return dict(schema="ambit.seeded-heat-replay/v1",plan_sha256=pin(root/"plan.json"),
                cases=rows,hosts={h:v[0] for h,v in hosts.items()},passed=all(r["qualified"] for r in rows))


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    with publication(args.output) as dest:
        result=recount(args.root)
        (dest/"qualification.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps([(r["case"],r["job"],r["qualified"]) for r in result["cases"]]))


if __name__=="__main__":
    main()
