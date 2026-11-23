"""Project checksummed Hermes v0.3 seeded heat receipts onto the v1 paper table."""
from __future__ import annotations

from .attributed_heat import heat_ranks
from .attributed_operations import Inputs, Table, checked, ref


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
