"""Export seeded heat and verify the detached analysis against the independent recount."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .attributed_operations import export, publication
from .hermes_science_replay import _ordinary
from .seeded_heat_replay import pin, read, recount


def ordinary_observations(members: dict[str,bytes]) -> tuple[list[str],int]:
    """Count independently acknowledged allocations and verified explicitly copied file lengths."""
    jobs=[]
    copied=0
    for name,payload in members.items():
        if name.endswith("/slurm/accepted.json"):
            job=json.loads(payload)["job_id"]
            acct=json.loads(members[name.removesuffix("accepted.json")+"accounting.json"])
            if acct["rc"] or job not in [line.split("|")[0] for line in acct["stdout"].splitlines()] or job in jobs:
                raise ValueError("accepted job identity or independent accounting disagrees")
            jobs.append(job)
        if name.endswith("/transfer-intent.json") and json.loads(payload)["argv"][0]=="/bin/cp":
            prefix=name.removesuffix("transfer-intent.json")
            result=json.loads(members[prefix+"transfer-exit.json"])
            published=members.get(prefix+"staged-object.json")
            if result["rc"] and published is None:
                continue
            if result["rc"] or published is None:
                raise ValueError("copy exit and published object disagree")
            data=members["stage/seed.petsc"]
            obj=json.loads(published)
            if obj["sha256"]!=sha256(data).hexdigest() or obj["bytes"]!=len(data):
                raise ValueError("published copy differs from archived bytes")
            copied+=len(data)
    if ("stage/seed.petsc" in members)!=bool(copied):
        raise ValueError("archived stage inconsistent with explicit copy history")
    return sorted(jobs),copied


def publish(root: Path, dest: Path) -> dict:
    repo=Path(__file__).resolve().parents[2]
    plan=read(root/"plan.json")
    replay=recount(root)
    def save(path, value):
        path.write_text(json.dumps(value,sort_keys=True,indent=2)+"\n")
    with publication(dest) as output:
        save(output/"qualification.json",replay)
        ranks=output/"ranks"
        ranks.mkdir()
        for case in replay["cases"]:
            save(ranks/(case["case"]+".json"),dict(assignment=case["assignment"],job=case["job"],
                    coverage=case["rank_coverage"],ranks=case["ranks"]))
        save(output/"source-health.json",replay["hosts"])
        group=dict(adapter="seeded-heat/v1",group="fixed-control",plan=root.name+"/plan.json",
                   replay="qualification.json",ordinary={},hosts={})
        for r in replay["cases"]:
            if "ordinary" in r["source_sha256"]:
                group["ordinary"][r["case"]]=root.name+"/"+r["case"]+"-records.tar.gz"
        for h in plan["hosts"]:
            group["hosts"][h]=root.name+"/sealed-inputs/"+h+".json"
        # A temporary export root keeps all selected paths relative without altering sealed inputs.
        with TemporaryDirectory() as td:
            base=Path(td)
            for name in [group["plan"],*group["ordinary"].values(),*group["hosts"].values()]:
                target=base/name
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(root.parent/name,target)
            # Use the final root-relative replay path in the persisted selection.
            group["replay"]=dest.resolve().relative_to(root.parent.resolve()).as_posix()+"/qualification.json"
            relative=base/group["replay"]
            relative.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(output/"qualification.json",relative)
            sources=[group["plan"],group["replay"],*group["ordinary"].values(),*group["hosts"].values()]
            code=("attributed_seeded_heat.py","attributed_heat.py","attributed_operations.py","attributed_analysis.py",
                  "seeded_heat_replay.py","cavity_qualification_replay.py","hermes_science_replay.py","worker_profile_replay.py")
            selection=dict(schema="ambit.operation-selection/v1",groups=[group],sources={n:pin(base/n) for n in sources},
                           reader_sha256={n:pin(Path(__file__).with_name(n)) for n in code})
            save(output/"selection.json",selection)
            spec=repo/"docs/ambit/attributed_measurements_v1.json"
            export(output/"selection.json",base,output/"table","full",spec)
        with TemporaryDirectory() as td:
            detached=Path(td)
            pkg=detached/"src/ambit"
            pkg.mkdir(parents=True)
            for name in ("attributed_operations.py","attributed_analysis.py"):
                shutil.copyfile(Path(__file__).with_name(name),pkg/name)
            shutil.copytree(output/"table",detached/"table")
            shutil.copyfile(spec,detached/"spec.json")
            # Isolated import path and denial of the evidence tree during detached analysis.
            launch="""import os,pathlib,runpy,sys
root=pathlib.Path(sys.argv[1])
def check(event,args):
    if event in ('open','os.listdir','os.scandir') and isinstance(args[0],(str,bytes)):
        if pathlib.Path(os.fsdecode(args[0])).resolve().is_relative_to(root):
            raise PermissionError('sealed sources withheld')
sys.addaudithook(check)
sys.path.insert(0,os.getcwd())
sys.argv=['operations','analyze','--bundle','table','--spec','spec.json','--output','analysis']
runpy.run_module('src.ambit.attributed_operations',run_name='__main__')"""
            subprocess.run([sys.executable,"-I","-B","-c",launch,str(root.parent.resolve())],cwd=detached,check=True)
            shutil.copytree(detached/"analysis",output/"analysis")
        analyzed=read(output/"analysis/analysis.json")["trials"]
        checks={}
        for r in replay["cases"]:
            m=analyzed[r["assignment"]]
            totals={k:m[k]["total"] for k in ("jobs","logical_copy_bytes","seed_opens")}
            ordinary_jobs,ordinary_bytes=[],0
            if r["source_sha256"].get("ordinary"):
                _,members=_ordinary(root,r["case"],allow_incomplete=True)
                ordinary_jobs,ordinary_bytes=ordinary_observations(members)
            expected=dict(jobs=len(ordinary_jobs) if r["cost"].get("unresolved_submissions")==0 else None,
                          logical_copy_bytes=ordinary_bytes if r["login_complete"] else None,
                          seed_opens=r["whole_seed_opens"])
            raw=sum(a["result"]>=0 for rank in r["ranks"] if not rank.get("unresolved") for a in rank["seed_attempts"])
            agreement=(totals==expected and ordinary_jobs==sorted(r["accepted_jobs"]) and m["seed_opens"]["subtotal"]==raw and
                sorted(m["seed_opens"]["coverage"]["covered"])==sorted(f"{r['job']}/{n}" for n in r["rank_coverage"]["covered"]))
            checks[r["case"]]=dict(agreement=agreement,detached=totals,independent=expected,
                                   accepted_accounted_jobs=ordinary_jobs,observed_successful_opens=raw)
        outcome=dict(schema="ambit.seeded-heat-admission/v1",run=root.name,
                     qualified=replay["passed"] and all(v["agreement"] for v in checks.values()),checks=checks,
                     qualification_sha256=pin(output/"qualification.json"),manifest_sha256=pin(output/"table/manifest.json"),
                     analysis_sha256=pin(output/"analysis/analysis.json"))
        save(output/"admission.json",outcome)
    return outcome


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(publish(args.run,args.output)))
