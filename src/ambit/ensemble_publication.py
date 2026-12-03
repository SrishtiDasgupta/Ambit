"""Report fixed ensemble operations and verify a detached analysis."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .attributed_operations import encode, export, publication, worker_policy_fields
from .ensemble_controls import ARCHIVE_ADAPTER, NAME, WORKFLOW
from .ensemble_replay import NODE, checked_member_inventory, host_archive_available, pin, read, replay
from .ensemble_science import OBJECT
from .hermes_science_replay import _ordinary
from .trajectory_replay import file_host


ARCHIVE_MEASURES = {
    "forcing_proxy_connects": ("forcing-proxy-connect", "occurrence", "connects"),
    "forcing_proxy_receives": ("forcing-proxy-receive", "occurrence", "receive_events"),
    "forcing_proxy_receive_bytes": ("forcing-proxy-receive-bytes", "bytes", "receive_bytes"),
    "forcing_archive_acquisitions": ("forcing-archive-input", "occurrence", None),
    "forcing_archive_body_bytes": ("forcing-archive-body", "bytes", None),
}


def member_results_covered(job: dict, *, archive: bool = False) -> bool:
    """Reconcile each completed file with an independently checked result from its native process."""
    inventory = checked_member_inventory(job)
    attempts = job["attempts"]
    process_covered = (bool(job.get("scientific_interval")) if archive else job.get("covered") is True)
    return (inventory is not None and (process_covered or (archive and not inventory and job.get("accounting_verified"))) and
            all(a["identity"] and a.get("native_verified") and a["verdict"].get("passed") is not None
                for a in attempts) and sorted(inventory) == sorted(a["member"] for a in attempts))


def observations(recount: dict, *, live: bool = False, interface: str = "hermes-ensemble/v0.3") -> dict:
    archive = "forcing_native_sources" in recount
    trials = []
    for case in recount["cases"]:
        jobs = case["jobs"]
        zero_jobs = (live and case.get("journal_closed") and not jobs
                     and case["cost"].get("confirmed_job_ids") == []
                     and case["cost"].get("unresolved_submissions") == 0)
        complete = case["login_complete"] and all(j["scheduler"] for j in jobs)
        accounting = case["login_complete"] and all(j.get("accounting_verified", j["scheduler"]) for j in jobs)
        if live:
            cost = case.get("cost", {})
            accounting = bool(accounting and case.get("journal_closed") and cost.get("unresolved_submissions") == 0
                              and isinstance(cost.get("confirmed_job_ids"), list)
                              and sorted(cost["confirmed_job_ids"]) == sorted(j["job"] for j in jobs))
        if archive:
            accounting = bool(case.get("accounting_closed") and all(j["accounting_verified"] for j in jobs))
        member_coverage = (accounting and all(member_results_covered(j, archive=archive) for j in jobs)) if live or archive else complete
        covered = [j["job"] for j in jobs if j.get("covered") or
                   (archive and j["source"] == OBJECT and j.get("forcing_native", {}).get("window"))]
        expected = [j["job"] for j in jobs] if jobs or zero_jobs else ["unresolved jobs"]
        def coverage(universe, seen):
            return dict(expected=universe, covered=seen)
        measures = {k:coverage(["trial"],["trial"] if accounting or zero_jobs else []) for k in ("jobs","steps")}
        measures["members"] = coverage(["trial"],["trial"] if member_coverage or zero_jobs else [])
        job_scope = (accounting or zero_jobs) if live or archive else complete
        measures["forcing_opens"] = dict(coverage(expected,covered),reason=None if job_scope else "submission coverage incomplete")
        measures["copied_bytes"] = coverage(["login"], ["login"] if case["stage_bytes"] is not None else [])
        if archive:
            for name, (_, _, measure) in ARCHIVE_MEASURES.items():
                seen = [j["job"] for j in jobs if (
                    (j.get("forcing_native", {}).get("traffic") or {}).get(measure, {}).get("exact") is not None
                    if measure else j["archive_acquisition"]["state"] != "unresolved")]
                measures[name] = dict(coverage(expected, seen), reason=None if job_scope else "submission coverage incomplete")
        events = []
        def add(identity,stage,actor,op,item,context,**fields):
            events.append(dict(identity=identity,stage=stage,actor=actor,operation=op,outcome="success",
                               item=item,context=context,**fields))
        for j in jobs:
            job = j["job"]
            add(["accepted",job],"scheduler","scheduler","accept",job,"scheduler",job=job,call=j["call_id"],
                scheduler_state=j.get("scheduler_state"))
            for step in j["steps"]:
                add(["step",step],"scheduler","scheduler","step",step,"member computation",job=job,step=step)
            for a in j["attempts"]:
                add(["member",job,a["member"]],"workload","worker","member",a["member"],job,job=job,
                    step=job+".0",target={"result_sha256":a["artifact_sha256"],"parameters_sha256":a["parameters_sha256"]},
                    process=a["begin"].get("process"), outcome_override=a["verdict"]["passed"] and a.get("native_verified") and a.get("identity", True))
                if not events[-1].pop("outcome_override"):
                    events[-1]["outcome"]="unresolved" if not a.get("native_verified") or not a.get("identity", True) else "failed"
            for o in j.get("opens",[]):
                add(["open",NODE,o["source_sha256"],o["record"]],"workload","worker","open",NAME,job,
                    job=job,step=job+".0",rank=0,target=o,operand=j["source"])
                if o["result"]<0 or o["write"] or not o["verified_backing"]:
                    events[-1]["outcome"]="failed" if o["result"]<0 else "unresolved"
            if archive:
                _archive_events(j, recount["forcing_native_sources"], events)
        if live:
            for attempt in case.get("preparation",{}).get("attempts",[]):
                add(["stage",attempt["call_id"],attempt["component"]],"preparation","login","copy",NAME,"login",
                    value=attempt["bytes"] or 0,unit="bytes",call=attempt["call_id"],
                    component=attempt["component"],target=attempt["committed"])
                events[-1]["outcome"]=attempt["state"]
        elif case["stage_bytes"]:
            add(["stage",case["id"]],"preparation","login","copy",NAME,"login",
                value=case["stage_bytes"],unit="bytes")
        policy = worker_policy_fields([j["policy"] if j.get("views") else None for j in jobs],
                                      metadata_only=interface in ("ambit.measured-execution/v1", ARCHIVE_ADAPTER)) if live else {}
        trials.append(dict(id=case["id"],case=case["case"],profile=case["profile"],block=case["id"].split("/")[0],
            group="qualification" if live else "grouping-check" if case["case"]=="a-split" else "fixed-reference",
            workload=WORKFLOW, controller="agent" if live else "fixed",interface=interface,start="project-forcing",
            state="closed" if (case.get("journal_closed") if live else
                               case.get("accounting_closed") if archive else case["passed"]) else "partial",
            science=("no_submission" if zero_jobs else "pass" if (case["science"] or {}).get("passed")
                     else "fail" if case["science"] else "unknown"),
            coverage=measures,events=events,**policy))
    return dict(schema="ambit.portable-observations/v1",trials=trials)


def _archive_events(job: dict, sources: dict, events: list[dict]) -> None:
    witness = job.get("forcing_native", {})
    acquired = job["archive_acquisition"]
    traffic = witness.get("traffic") or {}
    number = job["job"]
    common = dict(stage="workload", actor="worker", item=NAME, context=number, job=number,
                  step=number + ".0", rank=0, call=job["call_id"], operand=job["source"], process=witness.get("process"))
    stream_pins = sources.get("stream_pins", {})
    coordinates = dict(window=witness.get("window"), archive_sha256=sources.get("worker_archive_sha256"))
    connects = []
    for socket in traffic.get("operations", []):
        record = socket["connection_record"]
        connection = ["forcing-proxy-connect", NODE, stream_pins["network-connect"], record]
        connects.append(connection)
        endpoint = dict(address="127.0.0.1", port=socket["peer_port"], socket_cookie=socket["socket_cookie"],
                        network_namespace_inode=socket["network_namespace_inode"])
        events.append(dict(common, identity=connection, operation="forcing-proxy-connect", outcome="success",
                           target=dict(coordinates, **endpoint, record=record, sha256=stream_pins["network-connect"])))
        for transfer in socket["transfer_records"]:
            if transfer["direction"] != "receive":
                continue
            pin = stream_pins["network-transfer"]
            key = [NODE, pin, transfer["record"]]
            target = dict(coordinates, **endpoint, record=transfer["record"], sha256=pin,
                          transfer_peer_port=transfer["peer_port"], connection=connection)
            events.append(dict(common, identity=["forcing-proxy-receive", *key], operation="forcing-proxy-receive",
                               outcome="success", target=target))
            events.append(dict(common, identity=["forcing-proxy-receive-bytes", *key],
                               operation="forcing-proxy-receive-bytes", outcome="success", target=target,
                               unit="bytes", value=transfer["bytes"]))
    if job["source"] == OBJECT:
        target = dict(coordinates, **acquired, url=OBJECT, proxy_connections=connects,
                      receipt=job["receipt_prefix"] + "work/forcing-access.json",
                      application=job["application_input_result"])
        events.append(dict(common, identity=["forcing-archive-input", number], operation="forcing-archive-input",
                           outcome=acquired["state"], target=target))
        if acquired["state"] == "success":
            events.append(dict(common, identity=["forcing-archive-body", number], operation="forcing-archive-body",
                               outcome="success", unit="bytes", value=acquired["bytes"], target=target))


def independently_count(root: Path, row: dict, fs: list) -> dict:
    case = row["case"]
    if not (root/(case+"-records.tar.gz")).exists():
        return dict(jobs=[],steps=[],members=[],opens=[],stage=None)
    _, members = _ordinary(root,case,allow_incomplete=True)
    accepted, steps, executed = [], [], []
    for name, data in members.items():
        if name.endswith("/slurm/accepted.json"):
            job=json.loads(data)["job_id"]
            accepted.append(job)
            accounting=members.get(name.replace("accepted.json","accounting.json"),b"{}")
            for line in json.loads(accounting).get("stdout","").splitlines():
                step=line.partition("|")[0]
                if step.startswith(job+".") and step.partition(".")[2].isdecimal():
                    steps.append(step)
        if name.endswith("-result.json") and "/work/m" in name:
            result=json.loads(data)
            executed.append((result["job"],result["member"]))
    opens=[]
    for n,record in fs:
        if record.result<0 or not record.object_enriched or record.flags&3:
            continue
        for j in row["jobs"]:
            if not j.get("scientific_interval"):
                continue
            rank, = j["native_ranks"]
            lo,hi=j["scientific_interval"]
            if ((record.tgid,record.cgroup_id,record.inode)==(rank["pid"],rank["cgroup_id"],j["object"].get("inode"))
                and lo<=record.entry_boot_ns<=record.exit_boot_ns<=hi
                and j["source"].encode() in (record.input_path,record.resolved_path)):
                opens.append((j["job"],n))
    if "preparation" in row:
        from .hermes_revision_replay import ordered_calls
        from .trial_preparation import witnessed_copies
        staged = [witnessed_copies(members,ordered_calls(members),row.get("login_actions",[]),
                    json.loads(members.get("setup.json",b"{}")).get("project",{}),
                    read(root/"plan.json")["forcing_sha256"])["bytes_subtotal"]]
    else:
        staged = [len(v) for name,v in members.items() if name.startswith("stage/") and name.endswith(".dly")]
    return dict(jobs=sorted(accepted),steps=sorted(steps),members=sorted(executed),opens=sorted(opens),stage=sum(staged))


def publish(root: Path, destination: Path, *, live: bool = False) -> dict:
    plan = read(root/"plan.json")
    archive = plan.get("adapter_revision") == ARCHIVE_ADAPTER
    result = replay(root, live=live)
    raw_files = [root/"plan.json",root/"archive-preflight.json",root/"preview.json",
                 *root.glob("*-records.tar.gz"),*root.glob("*-ordinary.json"),*root.glob("*-execution.json"),
                 *root.glob("preflight-*.json"),*root.glob("observer-check-*.json"),*root.glob("observer-stop-*.json"),
                 *root.glob("final-state-*.json"),*root.glob("sealed-inputs/*")]
    if live or archive:
        raw_files = [p for p in raw_files if p.is_file()]
    raw_hashes = {str(p.relative_to(root)):pin(p) for p in raw_files}
    if not live and not archive:
        for path in raw_files:
            path.chmod(0o400)
    fs = file_host(root,NODE,plan)[1] if not archive or host_archive_available(root, NODE) else []
    spec_name = "ensemble_archive_measurements_v1.json" if archive else "ensemble_measurements_v1.json"
    spec = Path(__file__).resolve().parents[2] / "docs/ambit" / spec_name
    with publication(destination) as target:
        def write(path,data):
            (target/path).write_bytes(encode(data))
        write("raw-inventory.json",dict(files=raw_hashes,reference_sha256=plan["reference_sha256"]))
        write("qualification.json",result)
        write("source-health.json",result["hosts"])
        write("members.json",{r["id"]:r["members"] for r in result["cases"]})
        interface = ARCHIVE_ADAPTER if archive else (plan.get("execution_contract") or plan.get("adapter_revision") or
                     (plan.get("system_context") or plan.get("foreground_contract", {})).get("version", "hermes-ensemble/v0.3"))
        write("observations.json", observations(result, live=live, interface=interface))
        source = "observations.json"
        selection = dict(schema="ambit.operation-selection/v1",
                       sources={source:pin(target/source)},
                       reader_sha256={name:pin(Path(__file__).with_name(name)) for name in
                                      ("ensemble_replay.py","ensemble_publication.py","ensemble_science.py")
                                      + (("ensemble_archive_native.py",) if archive else ())},
                       groups=[dict(adapter="portable/v1",source=source,assignments=[r["id"] for r in result["cases"]])])
        write("selection.json",selection)
        export(target/"selection.json",target,target/"table",spec_path=spec)
        with TemporaryDirectory() as td:
            detached=Path(td)
            pkg=detached/"src/ambit"
            pkg.mkdir(parents=True)
            for name in ("attributed_operations.py","attributed_analysis.py"):
                shutil.copyfile(Path(__file__).with_name(name),pkg/name)
            shutil.copytree(target/"table",detached/"table")
            shutil.copyfile(spec,detached/"spec.json")
            program="""import os,pathlib,runpy,sys
sealed=pathlib.Path(sys.argv[1])
def guard(event,args):
    if event in ('open','os.listdir','os.scandir') and isinstance(args[0],(str,bytes)) and pathlib.Path(os.fsdecode(args[0])).resolve().is_relative_to(sealed):
        raise PermissionError('original sources withheld')
sys.addaudithook(guard)
sys.path.insert(0,os.getcwd())
sys.argv=['operations','analyze','--bundle','table','--spec','spec.json','--output','analysis']
runpy.run_module('src.ambit.attributed_operations',run_name='__main__')"""
            subprocess.run([sys.executable,"-I","-B","-c",program,str(root.parent.resolve())],cwd=detached,check=True)
            shutil.copytree(detached/"analysis",target/"analysis")
        detached_counts = read(target/"analysis/analysis.json")["trials"]
        event_rows = {row["id"]:row for row in map(json.loads,(target/"table/operations.jsonl").read_text().splitlines())}
        checks = {}
        for row in result["cases"]:
            counts = detached_counts[row["id"]]
            raw = independently_count(root,row,fs)
            calls = lambda key: [event_rows[k] for k in counts[key]["row_ids"]]
            seen_members = sorted((e["job"],e["item"]) for e in calls("members"))
            seen_opens = sorted((e["job"],e["target"]["record"]) for e in calls("forcing_opens"))
            pairs = {"jobs": (counts["jobs"]["union"],raw["jobs"]),
                     "steps": (counts["steps"]["union"],raw["steps"]),
                     "members": (seen_members,raw["members"]),
                     "forcing_opens": (seen_opens,raw["opens"])}
            if counts["copied_bytes"]["total"] is not None:
                pairs["copied_bytes"] = (counts["copied_bytes"]["total"],raw["stage"])
            if archive:
                pairs = {key: pair for key, pair in pairs.items() if counts[key]["total"] is not None}
            disagreements = {name: dict(exported=left, independent=right)
                             for name, (left,right) in pairs.items() if left != right}
            checks[row["case"]] = dict(agreement=not disagreements,disagreements=disagreements,
                                       recount=raw,totals={k:v["total"] for k,v in counts.items()})
        summary = {row["case"]:dict(
            verdict=row["science"], grouping=row.get("grouping_verified"), login=row["login_complete"],
            jobs=[dict(job=j["job"], members=j["intended"], policy=j["policy"], probe=j["probe"],
                       native_coverage=j.get("covered"),
                       pids=[r["pid"] for r in j.get("native_ranks",[])],
                       successful_opens=[o["record"] for o in j.get("opens",[]) if o["result"]>=0 and o["verified_backing"]])
                  for j in row["jobs"]],
            cost={k:row.get("cost",{}).get(k) for k in ("fixed_proposals","backend_attempts","site_dispatches","provider_requests")},
            assigned_members=row["assigned_members"], completed_members=row["completed_unique_members"],
            member_attempts=row["observed_member_attempts"], jobs_per_completed_member=row["jobs_per_completed_member"])
            for row in result["cases"]}
        admission = dict(schema="ambit.ensemble-admission/v1",qualified=result["passed"] and all(c["agreement"] for c in checks.values()),
                         plan_sha256=result["plan_sha256"], replay_sha256=pin(target/"qualification.json"), checks=checks)
        write("summary.json", summary)
        write("admission.json",admission)
    return admission


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--live",action="store_true")
    args = parser.parse_args()
    verdict = publish(args.root,args.output,live=args.live)
    print(json.dumps(verdict))
    print(json.dumps(read(args.output/"summary.json")))
