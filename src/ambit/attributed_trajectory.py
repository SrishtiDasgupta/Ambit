"""Read the trajectory v1 receipts into the common detached operation table."""
from __future__ import annotations

import json
from pathlib import Path

from .attributed_analysis import measure
from .attributed_operations import Table, ref, encode, digest, publication, worker_policy_fields
from .trajectory_controls import WORKFLOW


def project_case(table: Table, run: str, assigned: dict, row: dict, index: int, paths: dict, *,
                 live: bool = False, interface: str = "hermes-trajectory/v0.3") -> None:
    if row["assignment"]!=assigned["id"]:
        raise ValueError("trajectory assignment identity changed")
    pointer=f"/cases/{index}"
    sources=[ref(paths["plan"],"/agent_assignment" if live else f"/assignments/{index}"),ref(paths["replay"],pointer)]
    policy = worker_policy_fields([j["policy"] if j.get("policy_ranks") else None for j in row["jobs"]],
                                  metadata_only=interface == "ambit.measured-execution/v1") if live else {}
    key=table.trial(dict(id=assigned["id"],case=assigned["case"],profile=assigned["profile"],campaign=run,
                         block=run,interface=interface,
                         group="qualification" if live else "route-check" if row["route"]=="in-run" else "fixed-reference",
                         workload=WORKFLOW,controller="agent" if live else "fixed",start="frozen-particles",
                         state="closed" if (row.get("journal_closed") if live else row["dispatch_passed"]) else "partial",
                         science="pass" if (row["science"] or {}).get("passed") else "fail" if row["science"] else "unknown",
                         **policy),sources)
    expected=[]
    covered=[]
    attempts_covered=[]
    for n,j in enumerate(row["jobs"]):
        job=j["job"]
        addr=[ref(paths["replay"],f"{pointer}/jobs/{n}")]
        if row.get("source_sha256",{}).get("ordinary"):
            addr.append(ref(run+"/"+row["case"]+"-records.tar.gz",member=j["source"]+"slurm/accepted.json"))
        jid=table.record(key,["job",job],addr,stage="scheduler",actor="scheduler",operation="accept",outcome="success",
                         item=job,context="scheduler",job=job,call=j["call_id"],scheduler_state=j.get("terminal_state"))
        for step in j["steps"]:
            table.record(key,["step",step],addr,stage="scheduler",actor="scheduler",operation="step",outcome="success",
                         item=step,context=j["kind"],job=job,step=step,call=j["call_id"],parents=[jid])
        expected.extend(f"{job}/{r}" for r in range(8))
        covered.extend(f"{job}/{r}" for r in j["coverage"]["covered"])
        for ri,r in enumerate(j["ranks"]):
            if r["rank"] in j["coverage"]["covered"] and not r.get("unidentified_paths"):
                attempts_covered.append(f"{job}/{r['rank']}")
            for oi,o in enumerate(r["opens"]):
                evidence=[ref(paths["replay"],f"{pointer}/jobs/{n}/ranks/{ri}/opens/{oi}")]
                if paths.get("hosts"):
                    evidence.append(ref(paths["hosts"][r["host"]],"/replay/sources/filesystem"))
                table.record(key,["open",r["host"],o["source_sha256"],o["record"]],evidence,stage="workload",
                             actor="worker",operation="open",outcome="success" if o["result"]>=0 and o["verified_backing"]
                             else "failed" if o["result"]<0 else "unresolved",job=job,step=job+".0",rank=r["rank"],
                             process={k:r[k] for k in ("host","pid","cgroup_id")},call=j["call_id"],
                             item=o["path"],context=j["kind"],target=o,mode="write" if o["write"] else "read",parents=[jid])
        for r in j.get("policy_ranks",[]):
            operation = "launch-metadata" if j.get("policy_probe") == "not_applicable" else "worker-probe"
            table.record(key,["policy",job,r["rank"]],addr,stage="policy",actor="harness",operation=operation,
                         outcome="pass" if r["verified"] else "fail",job=job,rank=r["rank"],context=j["kind"],item=r["host"])
        if j.get("online"):
            table.record(key,["check",job],addr,stage="validation",actor="harness",operation="checker",
                         outcome=j["online"]["scientific_result"],job=job)
    have=row["login_complete"]
    table.cover(key,"jobs",["trial"],["trial"] if have else [],sources)
    table.cover(key,"steps",["trial"],
                ["trial"] if have and all(j.get("terminal_state") is not None for j in row["jobs"]) else [],sources,
                None if have and all(j.get("terminal_state") is not None for j in row["jobs"]) else
                "incomplete scheduler accounting or submission history")
    if not expected:
        expected=["unresolved allocation"]
    table.cover(key,"trajectory_opens",expected,covered,sources,None if have else "incomplete submission history")
    table.cover(key,"trajectory_attempts",expected,attempts_covered,sources,None if have else "incomplete submission history")
    if row["frame_bytes"]:
        table.record(key,["file","frames.dump"],sources,stage="workspace",actor="harness",operation="artifact",
                     outcome="verified",value=row["frame_bytes"],unit="bytes",item="/output/frames.dump",context="final workspace",
                     target={"sha256":row.get("frame_sha256")})
    table.cover(key,"frame_bytes",["workspace"],["workspace"] if row["workspace_complete"] else [],sources)


def export(root: Path, output: Path, replay: dict, spec: Path, replay_name: str, *, live: bool = False) -> None:
    from .seeded_heat_replay import read, pin
    plan=read(root/"plan.json")
    if replay["schema"]!="ambit.trajectory-replay/v1" or replay["workflow"]!=WORKFLOW or replay["plan_sha256"]!=pin(root/"plan.json"):
        raise ValueError("wrong trajectory replay or plan")
    table=Table()
    paths=dict(plan=root.name+"/plan.json",replay=replay_name,hosts={})
    sources={paths["plan"]:replay["plan_sha256"],paths["replay"]:pin(output/"qualification.json")}
    for host,meta in replay["hosts"].items():
        name="sealed-inputs/"+host+".json"
        if pin(root/name)!=meta["receipt_sha256"]:
            raise ValueError("changed host receipt")
        sources[root.name+"/"+name]=meta["receipt_sha256"]
        paths["hosts"][host]=root.name+"/"+name
    assigned=[dict(plan["agent_assignment"],case="agent")] if live else plan["assignments"]
    for i,(a,row) in enumerate(zip(assigned,replay["cases"],strict=True)):
        if "ordinary" in row["source_sha256"]:
            name=a["case"]+"-records.tar.gz"
            if pin(root/name)!=row["source_sha256"]["ordinary"]:
                raise ValueError("changed ordinary receipt")
            sources[root.name+"/"+name]=row["source_sha256"]["ordinary"]
        interface = plan.get("execution_contract") or plan.get("foreground_contract", {}).get("version", "hermes-trajectory/v0.3")
        project_case(table,root.name,a,row,i,paths,live=live,interface=interface)
    reader={name:pin(Path(__file__).with_name(name)) for name in ("attributed_trajectory.py","trajectory_replay.py",
            "trajectory_science.py","attributed_operations.py","attributed_analysis.py","seeded_heat_replay.py","cavity_qualification_replay.py")}
    selection=dict(schema="ambit.operation-selection/v1",sources=sources,reader_sha256=reader,groups=[dict(adapter="trajectory/v1",**paths)])
    (output/"selection.json").write_bytes(encode(selection))
    specs=read(spec)["measures"]
    for key,t in table.trials.items():
        rows=[r for r in table.rows.values() if r["trial"]==key]
        for name,coverage in t["coverage"].items():
            result=measure(rows,t,specs[name])
            coverage.update(subtotal=result["subtotal"],unit=result["unit"],total=result["total"])
    with publication(output/"table") as dest:
        raw=b"".join(encode(table.rows[k]) for k in sorted(table.rows))
        manifest=dict(schema="ambit.attributed-operations/v1",exporter="ambit.trajectory-export/v1",
                      adapters=["trajectory/v1"],sources=sources,reader_sha256=reader,trials=table.trials,rows=len(table.rows),
                      operations_sha256=digest(raw),measurement_sha256=pin(spec),selection_sha256=pin(output/"selection.json"))
        data=encode(manifest)
        (dest/"operations.jsonl").write_bytes(raw)
        (dest/"manifest.json").write_bytes(data)
        (dest/"manifest.sha256").write_text(digest(data)+"\n")
