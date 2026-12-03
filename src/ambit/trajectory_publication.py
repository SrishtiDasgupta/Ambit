"""Publish and independently recount the closed trajectory controls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .attributed_operations import publication
from .attributed_trajectory import export
from .hermes_science_replay import _ordinary
from .seeded_heat_replay import closed_host, pin, read
from .trajectory_replay import recount
from .worker_profile_replay import HOSTS


def independent(root: Path, cases: list) -> dict:
    """Read job, step and file membership directly from ordinary and raw native streams."""
    result={}
    for r in cases:
        jobs=[]
        steps=[]
        unknown_accounting=[]
        frame_bytes=None
        if (root/(r["case"]+"-records.tar.gz")).exists():
            _,members=_ordinary(root,r["case"],allow_incomplete=True)
            for name,data in members.items():
                if not name.endswith("/slurm/accepted.json"):
                    continue
                job=json.loads(data)["job_id"]
                if job in jobs:
                    raise ValueError("duplicate accepted job")
                jobs.append(job)
                acct=json.loads(members.get(name.replace("accepted.json","accounting.json"),b"{}"))
                if acct.get("rc") != 0:
                    unknown_accounting.append(job)
                    continue
                for line in acct["stdout"].splitlines():
                    fields=line.split("|")
                    if fields[0].startswith(job+".") and fields[0].partition(".")[2].isdecimal():
                        steps.append(fields[0])
            if "ordinary-summary.json" in members:
                frame_bytes=len(members.get("output/frames.dump",b""))
        result[r["case"]]=dict(jobs=sorted(jobs),steps=sorted(steps),bytes=frame_bytes,opens=[],
                               unknown_accounting=sorted(unknown_accounting))
    plan=read(root/"plan.json")
    for h in HOSTS[1:]:
        _,stream,_,_,_=closed_host(root,h,plan)
        # Start from named filesystem events across the host and then identify their scientific phase.
        for n,op in stream:
            if (op.result<0 or not op.object_enriched or
                b"/output/frames.dump" not in {op.input_path,op.resolved_path}):
                continue
            for r in cases:
                for j in r["jobs"]:
                    for v in j["ranks"]:
                        interval=v.get("scientific_interval")
                        if (interval and (v["host"],v["pid"],v["cgroup_id"])==(h,op.tgid,op.cgroup_id) and
                            interval[0]<=op.entry_boot_ns<=op.exit_boot_ns<=interval[1] and
                            j["files"].get("frames.dump",{}).get("inode")==op.inode):
                            result[r["case"]]["opens"].append([h,n,j["job"],v["rank"],"write" if op.flags&3 else "read"])
    return result


def publish(root: Path, dest: Path, *, live: bool = False) -> dict:
    replay=recount(root,live=live)
    independent_counts=independent(root,replay["cases"])
    spec=Path(__file__).resolve().parents[2]/"docs/ambit/trajectory_measurements_v1.json"
    def save(path,data):
        path.write_text(json.dumps(data,indent=2,sort_keys=True)+"\n")
    with publication(dest) as output:
        save(output/"qualification.json",replay)
        save(output/"source-health.json",replay["hosts"])
        ranks=output/"ranks"
        ranks.mkdir()
        for r in replay["cases"]:
            save(ranks/(r["case"]+".json"),dict(assignment=r["assignment"],jobs=r["jobs"]))
        export(root,output,replay,spec,(dest/"qualification.json").resolve().relative_to(root.parent.resolve()).as_posix(),
               live=live)
        with TemporaryDirectory() as td:
            detached=Path(td)
            pkg=detached/"src/ambit"
            pkg.mkdir(parents=True)
            for n in ("attributed_operations.py","attributed_analysis.py"):
                shutil.copyfile(Path(__file__).with_name(n),pkg/n)
            shutil.copytree(output/"table",detached/"table")
            shutil.copyfile(spec,detached/"spec.json")
            launch="""import os,pathlib,runpy,sys
root=pathlib.Path(sys.argv[1])
def withheld(event,args):
    if event in ('open','os.listdir','os.scandir') and isinstance(args[0],(str,bytes)):
        if pathlib.Path(os.fsdecode(args[0])).resolve().is_relative_to(root):
            raise PermissionError('sealed sources withheld during detached analysis')
sys.addaudithook(withheld)
sys.path.insert(0,os.getcwd())
sys.argv=['operations','analyze','--bundle','table','--spec','spec.json','--output','analysis']
runpy.run_module('src.ambit.attributed_operations',run_name='__main__')"""
            subprocess.run([sys.executable,"-I","-B","-c",launch,str(root.parent.resolve())],cwd=detached,check=True)
            shutil.copytree(detached/"analysis",output/"analysis")
        values=read(output/"analysis/analysis.json")["trials"]
        ops={r["id"]:r for r in map(json.loads,(output/"table/operations.jsonl").read_text().splitlines())}
        checks={}
        for r in replay["cases"]:
            name=r["case"]
            m=values[r["assignment"]]
            raw=independent_counts[name]
            counted=[ops[k] for k in m["trajectory_opens"]["row_ids"]]
            addresses=sorted([o["process"]["host"],o["target"]["record"],o["job"],o["rank"],o["mode"]] for o in counted)
            pairs = {"jobs": (m["jobs"]["union"], raw["jobs"]),
                     "steps": (m["steps"]["union"], raw["steps"]),
                     "trajectory_opens": (addresses, sorted(raw["opens"]))}
            if r["workspace_complete"]:
                pairs["frame_bytes"] = (m["frame_bytes"]["total"], raw["bytes"])
            disagreements = {key: dict(exported=left, independent=right)
                             for key, (left, right) in pairs.items() if left != right}
            if "trajectory_opens" in disagreements:
                disagreements["trajectory_attempts"] = disagreements["trajectory_opens"]
            checks[name]=dict(agreement=not disagreements,disagreements=disagreements,
                              independent=raw,detached={k:v["total"] for k,v in m.items()},
                              observed_subtotals={k:v["subtotal"] for k,v in m.items()})
        outcome=dict(schema="ambit.trajectory-admission/v1",qualified=replay["passed"] and all(c["agreement"] for c in checks.values()),
                     workflow=replay["workflow"],plan_sha256=replay["plan_sha256"],checks=checks,
                     qualification_sha256=pin(output/"qualification.json"),table_sha256=pin(output/"table/manifest.json"),
                     analysis_sha256=pin(output/"analysis/analysis.json"))
        save(output/"admission.json",outcome)
    return outcome


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    print(json.dumps(publish(args.run,args.output,live=args.live)))
