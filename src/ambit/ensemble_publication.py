"""Report fixed ensemble operations and verify a detached analysis."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .attributed_operations import encode, export, publication
from .ensemble_controls import NAME, WORKFLOW
from .ensemble_replay import NODE, pin, read, replay
from .hermes_science_replay import _ordinary
from .trajectory_replay import file_host


def observations(recount: dict) -> dict:
    trials = []
    for case in recount["cases"]:
        jobs = case["jobs"]
        complete = case["login_complete"] and all(j["scheduler"] for j in jobs)
        covered = [j["job"] for j in jobs if j.get("covered")]
        expected = [j["job"] for j in jobs] or ["unresolved jobs"]
        def coverage(universe, seen):
            return dict(expected=universe, covered=seen)
        measures = {k:coverage(["trial"],["trial"] if complete else []) for k in ("jobs","steps","members")}
        measures["forcing_opens"] = dict(coverage(expected,covered),reason=None if complete else "submission coverage incomplete")
        measures["copied_bytes"] = coverage(["login"], ["login"] if case["stage_bytes"] is not None else [])
        events = []
        def add(identity,stage,actor,op,item,context,**fields):
            events.append(dict(identity=identity,stage=stage,actor=actor,operation=op,outcome="success",
                               item=item,context=context,**fields))
        for j in jobs:
            job = j["job"]
            add(["accepted",job],"scheduler","scheduler","accept",job,"scheduler",job=job,call=j["call_id"])
            for step in j["steps"]:
                add(["step",step],"scheduler","scheduler","step",step,"member computation",job=job,step=step)
            for a in j["attempts"]:
                add(["member",job,a["member"]],"workload","worker","member",a["member"],job,job=job,
                    step=job+".0",target={"result_sha256":a["artifact_sha256"],"parameters_sha256":a["parameters_sha256"]},
                    process=a["begin"].get("process"), outcome_override=a["verdict"]["passed"] and a.get("native_verified"))
                if not events[-1].pop("outcome_override"):
                    events[-1]["outcome"]="unresolved" if not a.get("native_verified") else "failed"
            for o in j.get("opens",[]):
                add(["open",NODE,o["source_sha256"],o["record"]],"workload","worker","open",NAME,job,
                    job=job,step=job+".0",rank=0,target=o,operand=j["source"])
                if o["result"]<0 or o["write"] or not o["verified_backing"]:
                    events[-1]["outcome"]="failed" if o["result"]<0 else "unresolved"
        if case["stage_bytes"]:
            add(["stage",case["id"]],"preparation","login","copy",NAME,"login",
                value=case["stage_bytes"],unit="bytes")
        trials.append(dict(id=case["id"],case=case["case"],profile=case["profile"],block=case["id"].split("/")[0],
            group="grouping-check" if case["case"]=="a-split" else "fixed-reference",workload=WORKFLOW,
            controller="fixed",interface="hermes-ensemble/v0.3",start="project-forcing",state="closed" if case["passed"] else "partial",
            science="pass" if (case["science"] or {}).get("passed") else "fail" if case["science"] else "unknown",
            coverage=measures,events=events))
    return dict(schema="ambit.portable-observations/v1",trials=trials)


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
    staged = [len(v) for name,v in members.items() if name.startswith("stage/") and name.endswith(".dly")]
    return dict(jobs=sorted(accepted),steps=sorted(steps),members=sorted(executed),opens=sorted(opens),stage=sum(staged))


def publish(root: Path, destination: Path) -> dict:
    result = replay(root)
    plan = read(root/"plan.json")
    raw_files = [root/"plan.json",root/"archive-preflight.json",root/"preview.json",
                 *root.glob("*-records.tar.gz"),*root.glob("*-ordinary.json"),*root.glob("*-execution.json"),
                 *root.glob("preflight-*.json"),*root.glob("observer-check-*.json"),*root.glob("observer-stop-*.json"),
                 *root.glob("final-state-*.json"),*root.glob("sealed-inputs/*")]
    raw_hashes = {str(p.relative_to(root)):pin(p) for p in raw_files}
    for path in raw_files:
        path.chmod(0o400)
    _, fs, _, _, _ = file_host(root,NODE,plan)
    spec = Path(__file__).resolve().parents[2]/"docs/ambit/ensemble_measurements_v1.json"
    with publication(destination) as target:
        def write(path,data):
            (target/path).write_bytes(encode(data))
        write("raw-inventory.json",dict(files=raw_hashes,reference_sha256=plan["reference_sha256"]))
        write("qualification.json",result)
        write("source-health.json",result["hosts"])
        write("members.json",{r["id"]:r["members"] for r in result["cases"]})
        write("observations.json",observations(result))
        source = "observations.json"
        selection = dict(schema="ambit.operation-selection/v1",
                       sources={source:pin(target/source)},
                       reader_sha256={name:pin(Path(__file__).with_name(name)) for name in
                                      ("ensemble_replay.py","ensemble_publication.py","ensemble_science.py")},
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
            agreement = (raw["jobs"]==counts["jobs"]["union"] and raw["steps"]==counts["steps"]["union"]
                         and raw["members"]==seen_members and raw["opens"]==seen_opens
                         and (counts["copied_bytes"]["total"] is None or raw["stage"]==counts["copied_bytes"]["total"]))
            checks[row["case"]] = dict(agreement=agreement,recount=raw,totals={k:v["total"] for k,v in counts.items()})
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
    args = parser.parse_args()
    verdict = publish(args.root,args.output)
    print(json.dumps(verdict))
    print(json.dumps(read(args.output/"summary.json")))
