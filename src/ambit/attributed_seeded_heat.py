"""Project checksummed Hermes v0.3 seeded heat receipts onto the v1 paper table."""
from __future__ import annotations

from .attributed_heat import heat_ranks
from .attributed_operations import Inputs, Table, checked, ref, worker_policy_fields


def project_case(table: Table, run: str, assigned: dict, row: dict, seed: str, index: int, paths: dict) -> None:
    sources=[ref(paths["plan"],f"/assignments/{index}"),ref(paths["replay"],f"/cases/{index}")]
    if row["assignment"]!=assigned["id"]:
        raise ValueError("replayed heat assignment changed")
    science=row.get("science") or {}
    key=table.trial(dict(id=assigned["id"],campaign=run,block=run,case=assigned["case"],profile=assigned["profile"],
                         group="fixed-control",controller="fixed",workload="heat",start="verified-seed",
                         interface="hermes-heat/v0.3",state="closed",science=("pass" if science.get("passed") else
                         "fail" if science else "unknown")),sources)
    jobs=row.get("accepted_jobs", [row["job"]] if row["job"] else [])
    for job in jobs:
        table.record(key,["job",job],sources,stage="scheduler",actor="scheduler",operation="accept",
                     outcome="success",job=job,item=job,context="scheduler",scheduler_state=row["accounting_state"])
    certain=row["cost"].get("unresolved_submissions")==0
    table.cover(key,"jobs",["trial"],["trial"] if certain else [],sources)
    job=row["job"]
    if job and science:
        table.record(key,["check",job],sources,stage="validation",actor="harness",operation="checker",
                     outcome="pass" if science["passed"] else "fail",job=job)
    heat_ranks(table,key,job,row["ranks"],paths["replay"],f"/cases/{index}/ranks",seed)
    coverage=row["rank_coverage"]
    expected=[f"{job}/{n}" for n in range(8)] if job else ["unresolved allocation"]
    table.cover(key,"seed_opens",expected,[f"{job}/{n}" for n in coverage["covered"]],sources,
                None if coverage["complete"] else "incomplete solver rank or allocation")
    if row["copy_bytes"]:
        table.record(key,["copy",assigned["case"]],sources,stage="preparation",actor="login",operation="copy",outcome="success",
                     value=row["copy_bytes"],unit="bytes",item=seed,context="login",job=job,
                     target=row.get("objects"),process=row["copy_process"])
    table.cover(key,"logical_copy_bytes",["login"],["login"] if row["login_complete"] else [],sources)


def seeded_heat(table: Table, inputs: Inputs, group: dict) -> None:
    plan=checked(inputs.json(group["plan"]),"ambit.seeded-heat-fixed/v1")
    replay=checked(inputs.json(group["replay"]),"ambit.seeded-heat-replay/v1")
    if replay["plan_sha256"]!=inputs.used[group["plan"]]:
        raise ValueError("seeded replay bound to another assignment plan")
    for host,path in group["hosts"].items():
        inputs.json(path)
        if replay["hosts"][host]["receipt_sha256"]!=inputs.used[path]:
            raise ValueError("native source receipt changed")
    if set(group["hosts"])!=set(plan["hosts"]):
        raise ValueError("missing host receipt in selection")
    for i,(assigned,row) in enumerate(zip(plan["assignments"],replay["cases"],strict=True)):
        if row["source_sha256"].get("ordinary"):
            path=group["ordinary"][assigned["case"]]
            inputs.bytes(path)
            if row["source_sha256"]["ordinary"]!=inputs.used[path]:
                raise ValueError("ordinary archive changed")
        project_case(table,plan["run_id"],assigned,row,plan["scientific"]["seed"]["sha256"],i,group)


def live_heat(table: Table, inputs: Inputs, group: dict) -> None:
    plan=checked(inputs.json(group["plan"]),"ambit.seeded-heat-fixed/v1")
    replay=checked(inputs.json(group["replay"]),"ambit.workflow-agent-qualification-result/v1")
    ordinary=group["ordinary"]
    inputs.bytes(ordinary)
    if replay["plan_sha256"]!=inputs.used[group["plan"]] or replay["archive_sha256"]!=inputs.used[ordinary]:
        raise ValueError("heat result is bound to different plan or ordinary evidence")
    assigned=plan["agent_assignment"]
    outcome=replay["outcome"]
    for host,path in group.get("hosts",{}).items():
        inputs.json(path)
        if outcome["hosts"][host]["receipt_sha256"]!=inputs.used[path]:
            raise ValueError("native heat source receipt changed")
    rows=outcome["cases"]
    jobs={str(j) for j in replay["cost"]["confirmed_job_ids"]}
    if jobs != {row["job"] for row in rows}:
        raise ValueError("accepted heat job inventory disagrees with scientific replay")
    refs=[ref(group["plan"],"/agent_assignment"),ref(group["replay"],"/cost"),
          *(ref(path,"/archive") for path in group.get("hosts",{}).values())]
    pending=replay["cost"]["unresolved_submissions"]
    closed=replay["ordinary_complete"]
    verdicts={row["job"]:"pass" if (row["science"] or {}).get("passed") else
              "fail" if row["science"] or row["accounting_state"]=="FAILED" else "unknown" for row in rows}
    science=("pass" if any(verdicts[r["job"]]=="pass" and r.get("grid")==129 for r in rows)
             else "unknown" if pending or not closed or "unknown" in verdicts.values()
             else "fail" if jobs else "no_submission")
    key=table.trial(dict(id=assigned["id"],campaign=plan["run_id"],block=plan["run_id"],case="agent",
                         profile=assigned["profile"],group="qualification",controller="agent",workload="heat",
                         start="verified-seed",interface=plan.get("execution_contract") or plan.get("adapter_revision") or
                         plan.get("foreground_contract",{}).get("version","hermes-heat/v0.3"),
                         state="uncertain" if pending else "closed" if closed else "open",science=science,
                         job_verdicts=verdicts,policy={r["job"]:r["policy"] for r in rows},
                         dispatch_integrity=replay["proposal_audit"]["dispatch_join_passed"],
                         **worker_policy_fields([r["policy"] if r.get("policy_ranks") else None for r in rows],
                                                metadata_only=bool(plan.get("execution_contract")))),refs)
    expected,covered=[],[]
    seed=plan["scientific"]["seed"]["sha256"]
    for i,row in enumerate(rows):
        job=row["job"]
        source=group["replay"]
        path=f"/outcome/cases/{i}"
        evidence=[ref(source,path)]
        table.record(key,["job",job],evidence,stage="scheduler",actor="scheduler",operation="accept",
                     outcome="success",job=job,item=job,context="scheduler",scheduler_state=row["accounting_state"])
        if row["science"]:
            table.record(key,["check",job],evidence,stage="validation",actor="harness",operation="checker",
                         outcome=verdicts[job],job=job,target={"grid":row.get("grid"),"route":row["route"],**row["science"]})
        heat_ranks(table,key,job,row["ranks"],source,path+"/ranks",seed)
        expected.extend(f"{job}/{rank}" for rank in range(8))
        covered.extend(f"{job}/{rank}" for rank in row["rank_coverage"]["covered"])
    preparation=outcome.get("preparation",{})
    for i,attempt in enumerate(preparation.get("attempts",[])):
        table.record(key,["copy",attempt["call_id"],attempt["component"]],[ref(group["replay"],f"/outcome/preparation/attempts/{i}")],
                     stage="preparation",actor="login",operation="copy",outcome=attempt["state"],value=attempt["bytes"] or 0,
                     unit="bytes",item=seed,context="login",call=attempt["call_id"],component=attempt["component"],
                     target=attempt["committed"])
    table.cover(key,"jobs",["trial"],["trial"] if closed and not pending else [],refs)
    table.cover(key,"seed_opens",expected or ["trial"],[] if pending else covered if expected else ["trial"] if closed else [],
                refs,"unresolved submission" if pending else None)
    table.cover(key,"logical_copy_bytes",["login"],["login"] if preparation.get("bytes_total") is not None else [],refs)
