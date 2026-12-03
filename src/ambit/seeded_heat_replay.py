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
from .observer_storage_io import valid_digest
from .seeded_heat_controls import CASES, rank_coverage
from .slurm_observer_service import _canonical
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .worker_execution_profiles import FLEXCLUSTER_EGRESS_PROXY, FLEXCLUSTER_EGRESS_REVISION, flexcluster_egress_mode
from .worker_profile_replay import HOSTS, _fixed_records, _open_receipt, _verified_members

TARGETS={b"/shared-project/seed.petsc", b"/job-inputs/seed.petsc"}


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


FILE_STREAMS = (("filesystem", "filesystem.raw"), ("success", "events.jsonl"), ("process", "events.jsonl"))
NETWORK_STREAMS = tuple((name, "events.raw") for name in ("network-connect", "network-transfer", "network-dns"))


def verified_file_archive_sources(raw: dict[str, bytes], receipt: dict, *, streams=FILE_STREAMS) -> list[str]:
    """Identify v0.2 streams restored from the reader's immutable closure pin.

    raw comes from _verified_members, which authenticates the entire archive,
    its replay inventory and the bytes of each named member.
    """
    if "replay.json" not in raw:
        return []
    replay = json.loads(raw["replay.json"])
    terminal = json.loads(raw["capture-terminal.json"])
    outer = receipt["replay"]
    capture_pin = receipt["audit"]["manifests"]["capture"]["sha256"]
    output_pin = receipt["archive"]["replay_manifest_sha256"]
    if (terminal != receipt["audit"]["capture_terminal"]
            or replay.get("schema_version") != "ambit.observer-capture-replay/v0.1"
            or replay.get("verification") != "transport-byte-replay-pass"
            or not valid_digest(output_pin) or output_pin != outer.get("output_manifest_sha256")
            or not valid_digest(capture_pin) or capture_pin != replay.get("source_capture_manifest_sha256")
            or replay.get("sources") != outer.get("sources")):
        return []
    verified = []
    for name, filename in streams:
        report = terminal["storage"]["streams"].get(name, {})
        source = replay["sources"].get(name, {})
        context = report.get("source_context", {})
        path = f"{name}/{filename}"
        terminal_pin = report.get("storage_terminal_sha256")
        if (report.get("schema_version") == "ambit.observer-recording-report/v0.2"
                and report.get("status") == "eof" and report.get("pending_bytes") == 0
                and valid_digest(terminal_pin) and terminal_pin == source.get("archive_terminal_sha256")
                and context.get("channel") == name and context.get("source_host") == terminal["source_host"]
                and context.get("capture_session_id") == terminal["session_id"] and context.get("boot_id") == terminal["boot_id"]
                and valid_digest(context.get("source_context_sha256"))
                and context["source_context_sha256"] == source.get("source_context_sha256")
                and sha256(_canonical(context)).hexdigest() == report.get("stream_id") == source.get("stream_id")
                and path in raw and source.get("raw_path") == path
                and len(raw[path]) == report.get("bytes_read") == source.get("native_bytes")
                and type(source.get("record_count")) is int and source["record_count"] >= 0
                and report.get("records_written") == source["record_count"]):
            verified.append(name)
    return verified


def verified_delivery_shutdown(raw: dict[str, bytes], receipt: dict, verified_files: tuple | list) -> bool:
    """Admit a fully archived and re-decoded observation after an archive worker alone failed to stop."""
    from .observer_capture_replay import delivery_shutdown_only
    from .observer_source_health import audit_native_sources
    from .slurm_observer_capture import capture_channels

    outer = receipt["replay"]
    if outer.get("delivery_shutdown_recovered") is not True or set(verified_files) != {n for n, _ in FILE_STREAMS}:
        return False
    replay = json.loads(raw["replay.json"])
    profile = json.loads(raw["capture-profile.json"])
    binding = json.loads(raw["capture-binding.json"])
    terminal = json.loads(raw["capture-terminal.json"])
    storage = json.loads(raw["capture-storage-report.json"])
    channels = set(capture_channels(profile))
    health = outer["native_source_audit"]
    capture_pin = receipt["audit"]["manifests"]["capture"]["sha256"]
    replay_pin = receipt["archive"]["replay_manifest_sha256"]
    if (not delivery_shutdown_only(terminal, storage, channels) or terminal.get("stop_reason") != "requested"
            or replay.get("delivery_shutdown_recovered") is not True or health.get("delivery_shutdown_recovered") is not True
            or any(doc.get("original_capture_lifecycle_complete") is not False for doc in (replay, outer, health))
            or capture_pin != outer.get("source_capture_manifest_sha256") or capture_pin != health.get("capture_manifest_sha256")
            or replay_pin != health.get("replay_manifest_sha256")
            or storage.get("archive_publication_complete_for_closed_streams") is not True
            or storage.get("backlog", {}).get("unacknowledged_bytes") != 0):
        return False
    streams = tuple(item for item in FILE_STREAMS + NETWORK_STREAMS if item[0] in channels)
    if (set(verified_file_archive_sources(raw, receipt, streams=streams)) != channels
            or set(replay["sources"]) != channels or set(storage["archive_terminal_receipts"]) != channels):
        return False
    for name in channels:
        archive = storage["archive_terminal_receipts"][name]
        source = replay["sources"][name]
        if (archive.get("stream_id") != source["stream_id"]
                or archive.get("terminal_sha256") != source["archive_terminal_sha256"]):
            return False
    decoded = audit_native_sources(profile, binding, terminal, raw)
    return (decoded["all_sources_clean"] and decoded["all_sources_replayed"]
            and health.get("all_sources_clean") is True and health.get("all_sources_replayed") is True
            and _canonical(decoded["sources"]) == _canonical(health["sources"]))


def closed_host(root: Path, h: str, plan: dict, *, verify_file_archive: bool = False) -> tuple:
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
    if verify_file_archive:
        meta["verified_file_archive_sources"] = verified_file_archive_sources(raw, receipt)
        if verified_delivery_shutdown(raw, receipt, meta["verified_file_archive_sources"]):
            meta["verified_delivery_shutdown"] = True
    return meta,fs,pins["filesystem/filesystem.raw"],decode_trusted_successful_exec_stream(raw["success/events.jsonl"])[1:-1],capture


def observed_heat_route(launch: dict) -> str | None:
    selected=launch.get("selected",{})
    if "worker_seed" not in selected:
        return None
    return {None:"cold","/shared-project/seed.petsc":"direct","/job-inputs/seed.petsc":"staged"}.get(selected["worker_seed"])


def ordinary_case(root: Path, assigned: dict, plan: dict, *, live_job: str | None = None) -> tuple:
    name=assigned["case"]
    row=dict(case=name,assignment=assigned["id"],profile=assigned["profile"],route=assigned.get("route"),job=None,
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
    row["commands_match"]=[c["command"] for c in calls]==assigned["commands"] if live_job is None else None
    if live_job is not None and live_job not in row["accepted_jobs"]:
        raise ValueError("requested live solve was not accepted")
    if live_job is None and len(row["accepted_jobs"])!=1:
        return row,members
    job=live_job or row["accepted_jobs"][0]
    row["job"]=job
    call,=[c for c in calls if c.get("job_id")==job]
    prefix=call["source"]
    work=prefix+"work/"
    def obj(name):
        return json.loads(members[name])
    acct=json.loads(members.get(prefix+"slurm/accounting.json",b'{"stdout":"","rc":1}'))
    row["accounting"]=acct
    lines=[v.split("|") for v in acct["stdout"].splitlines()]
    row["accounting_state"]=next((l[1] for l in lines if l[0]==job),None)
    row["scheduler"]=(acct["rc"]==0 and any(l[:3]==[job,"COMPLETED","0:0"] for l in lines) and
                      any(l[:5]==[job+".0","COMPLETED","0:0","8","white-lion-node[4-7]"] for l in lines))
    profile=assigned["profile"]
    row["objects"]=summary.get("objects",{})
    row["launch"]=obj(prefix+"slurm/launch.json")
    route=observed_heat_route(row["launch"]) if live_job else assigned["route"]
    row["route"]=route
    if route is None:
        return row,members
    grid=row["launch"]["selected"]["grid"] if live_job else 129
    row["grid"]=grid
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
    row["online_verdict"]=json.loads(members.get(prefix+"slurm/scientific-verdict.json",b"{}"))
    if all(work+n in members for n in ("solver.json","initial.petsc","solution.petsc")):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            for n in ("solver.json","initial.petsc","solution.petsc"):
                (base/n).write_bytes(members[work+n])
            (base/"seed.petsc").write_bytes(data)
            (base/"plan.json").write_text(json.dumps(plan["scientific"]))
            try:
                row["science"]=verify(base,base/"plan.json",job,grid,base/"seed.petsc" if route!="cold" else None,
                                      65 if route!="cold" else None)
            except (OSError, ValueError, KeyError) as exc:
                row["science"]=dict(passed=False,error=str(exc))
    online=row["online_verdict"].get("metrics",{})
    row["checker_agreement"]=bool(row["science"] and online and all(
        isclose(value,online[key],rel_tol=1e-9,abs_tol=1e-13) if isinstance(value,float) else value==online[key]
        for key,value in row["science"].items() if key in online) and row["science"].keys()==online.keys())
    views=[]
    policy=[]
    command=["/petsc-build/heat","-options_file","/contract/petsc.options","-ambit_grid",str(grid)]
    if route!="cold":
        command+=["-ambit_seed","/shared-project/seed.petsc" if route=="direct" else "/job-inputs/seed.petsc","-ambit_seed_grid","65"]
    row["scientific_argv"]=command
    measured = bool(plan.get("execution_contract"))
    for rank in range(8):
        names=[work+f"{n}-{rank}.json" for n in ("science-begin","view","site-launch" if measured else "enforcement")]
        if any(n not in members for n in (names[:2] if measured else names)):
            continue
        science,view,gate=map(obj,names)
        witness=science["process_begin"]
        node=f"white-lion-node{4+rank//2}"
        expect_mount=profile in "AB"
        expect_allow=profile in "AD"
        expected_status={"https_status":200} if expect_allow else {"proxy_connect_status":403}
        if measured:
            from .hermes_scheduler_revision import rank_launch_metadata
            okay = rank_launch_metadata(view, gate, job, profile, rank, node) and science["argv"] == command
        else:
            okay=(all((w["rank"],w["host"])==(rank,node) for w in (science,gate,view)) and
              all((w["job_id"],w["step_id"],w["profile"])==(job,"0",profile) for w in (science,gate))
              and science["argv"]==command and gate["verified"] and view["probe"]==gate["probe"] and
              gate["mode"]==view["mode"]==flexcluster_egress_mode(profile) and
              gate["revision"]==view["revision"]==FLEXCLUSTER_EGRESS_REVISION and view["proxy"]==FLEXCLUSTER_EGRESS_PROXY and
              all(view["probe"].get(k)==v for k,v in expected_status.items()) and "error" not in view and
              view["project_aliases"]==(["/shared-project"] if expect_mount else []) and
              ((view["shared"] is not None and "ro" in view["shared"]["mode"]) if expect_mount else view["shared"] is None)
              and "ro" in view["staged"]["mode"] and witness["host"]==node)
        policy.append(dict(rank=rank,verified=okay,probe=view.get("probe"),aliases=view["project_aliases"],
                           stage=view["staged"],shared=view["shared"],mode=view["mode"],revision=view["revision"]))
        views.append(dict(rank=rank,host=node,pid=witness["pid"],boot_id=witness["boot_id"],
                          pre_exec_ns=witness["observed_boottime_ns"],mount_namespace_inode=view["mount_namespace_inode"],
                          stage=view["staged"],shared=view["shared"]))
    row.update(policy=len(policy)==8 and all(v["verified"] for v in policy),policy_ranks=policy,views=views)
    if measured:
        row.update(execution_contract=plan["execution_contract"], policy_probe="not_applicable")
    return row,members


def live_solves(root: Path, assignment: dict, plan: dict) -> list[dict]:
    _, members=_ordinary(root,assignment["case"],allow_incomplete=True)
    return [ordinary_case(root,assignment,plan,live_job=job)[0]
            for job in trial_cost(members)["confirmed_job_ids"]]


def login_recount(root: Path, row: dict, members: dict, local: tuple, seed: dict,
                  *, selected_file_sources: bool = False) -> None:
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
    source_complete = meta["selected_complete"] if selected_file_sources else meta["complete"]
    result=source_complete and begin["boot_id"]==end["boot_id"]==meta["boot_id"] and meta["interval"][0]<=times[0]<=times[1]<=meta["interval"][1]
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


def recount(root: Path, *, live: bool = False) -> dict:
    plan=read(root/"plan.json")
    paper = plan.get("launch_path") == "paper-agent/v1"
    observer_control = plan.get("purpose") == "observer-qualification"
    if paper and (not live or plan["agent_assignment"]["id"] != root.name + "/agent"):
        raise ValueError("heat paper replay requires the assigned agent")
    expected_controls = [] if paper else list(CASES)
    if observer_control:
        from .campaign_observer_release import select
        if live or plan.get("execution_contract") != "ambit.measured-execution/v1" or select(root.parent, plan) is None:
            raise ValueError("observer qualification requires a pinned fixed heat control")
        chosen = {row["case"] for row in plan["assignments"]}
        expected_controls = [case for case in CASES if case[0] in chosen]
        if not expected_controls:
            raise ValueError("observer qualification requires known fixed heat controls")
    if [(c["case"],c["profile"],c["route"]) for c in plan["assignments"]] != expected_controls:
        raise ValueError("unexpected heat control population")
    rows=[]
    cases=[]
    if live or observer_control:
        from .trajectory_replay import file_host
        hosts={h:file_host(root,h,plan) for h in HOSTS}
    else:
        hosts={h:closed_host(root,h,plan) for h in HOSTS}
    if live:
        assigned=dict(plan["agent_assignment"],case="agent")
        summary, members=_ordinary(root,"agent",allow_incomplete=True)
        from .trial_preparation import witnessed_copies
        ordinary_calls=ordered_calls(members)
        native_login=_login(root,login_actions(members,ordinary_calls,"agent"))
        preparation=witnessed_copies(members,ordinary_calls,native_login["actions"],
                                     summary.get("objects",{}).get("project",{}),plan["scientific"]["seed"]["sha256"],
                                     source_complete=not summary.get("incomplete") and hosts[HOSTS[0]][0]["selected_complete"])
        inputs=[(assigned, job) for job in trial_cost(members)["confirmed_job_ids"]]
    else:
        inputs=[(assigned,None) for assigned in plan["assignments"]]
    for a, live_job in inputs:
        row,members=ordinary_case(root,a,plan,live_job=live_job)
        rows.append(row)
        if row["job"] and row.get("scientific_argv"):
            login_recount(root,row,members,hosts[HOSTS[0]],plan["scientific"]["seed"],
                          selected_file_sources=observer_control)
            cases.append(dict(case=row["case"],job_id=row["job"],views=row["views"],scientific_argv=row["scientific_argv"]))
    for h in HOSTS[1:]:
        meta,files,fs_pin,execs,_=hosts[h]
        times={e.sequence:e.boot_ns for e in execs}
        joined=_host(root,h,cases,"sealed-inputs",include_worker_probes=True)
        for case in joined["cases"]:
            row=next(r for r in rows if r["job"]==case["job_id"]) if live else next(r for r in rows if r["case"]==case["case"])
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
                    if (not meta.get("selected_complete",meta["complete"]) or unknown or life["boot_id"]!=meta["boot_id"] or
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
        row["route_verified"]=coverage["complete"] and match and (live or row["login_complete"])
        controller_ok=(row["cost"]["provider_requests"]>0 if live else
                       row["commands_match"] and not row["cost"]["provider_requests"])
        passed=(row.get("scheduler") and (row["science"] or {}).get("passed") and row["policy"] and row["route_verified"]
                and row["dispatch_passed"] and controller_ok and row["instrument_ok"] and row["inventory_ok"] and row["checker_agreement"] and
                (not live or row["grid"]==129) and not row["cost"]["unresolved_submissions"])
        row["qualified"]=bool(passed)
    result=dict(schema="ambit.seeded-heat-replay/v1",plan_sha256=pin(root/"plan.json"),
                cases=rows,hosts={h:v[0] for h,v in hosts.items()},
                passed=any(r["qualified"] for r in rows) if live else all(r["qualified"] for r in rows))
    if live:
        result["preparation"]=preparation
    return result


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
