"""Feed retained legacy layouts to the campaign question builder without importing scenario answers."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from review.isc27_v4.stage_campaign.scorer_v4.compare import projected, compare
from review_io import ACCT, collect as record_units
from s3c import bind_direct_call, sha, read, DATA, OUT
from src.ambit.isc_campaign_v4_normalize import link_submissions, make_units, parse_snapshot, read_operations
from review.isc27_v4.stage_campaign.scorer_v2.replay_scenarios import scope

LOGIN = "white-lion-login"
F2 = Path("review/isc27_v4/stage_f2")


def replay(case, root):
    name, family = case["case"], case["scenario"]
    slot = case.get("slot",name)
    review = DATA / (name+"-review.json")
    if slot.endswith("-disk"):
        retained = read(OUT.parents[1]/"stage_f21"/"validation"/f"{slot}.json")
        pins = {str(DATA/f"s1-{slot}-replay-{host}.tar.gz"):obj["archive"] for host,obj in retained["health"].items()}
        folder = DATA/"s1-ordinary"/slot/name
    else:
        assert sha(review) == case["review_sha256"]
        pins = read(review)["inputs_sha256"]
        folder, = [Path(p).parent/name for p in pins if p.endswith("/controller-result.json")]
    assert all(sha(Path(n)) == h for n,h in pins.items())
    manifest = {"files":{},"shared_filesystem_roots":["/nfshome"]}
    def stage(name, obj):
        path = root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(obj))
        manifest["files"][name] = {}
    workflow = {"S1":"noaa","S2":"gr4j","S2b":"gr4j","S3":"lammps","S4":"noaa"}[family]
    stage("fixture.json",{"workflow":workflow})
    def add_call(name, start, end, result):
        def boot(row):
            return next(row[k] for k in ("boot_ns","time_ns","boot_low","observed_boottime_ns") if k in row)
        calls[name]=dict(pid=start.get("pid"),host=start["host"],boot=start["boot_id"],dispatch_ns=boot(start),
                         returned_ns=end.get("boot_high",boot(end)),stdout=result["stdout"],
                         transcript={"file":str(folder/"result.json")})
    calls, snapshots, spans, roles = {}, {}, {}, []
    if family in ("S2","S2b"):
        for owner, k, role, recipe in (("A","staging","cache","cache"),("B","members_job","members","node-local")):
            r=case[k]
            add_call(owner,r["dispatch"],r["returned"],r)
            roles.append((role,r["job_id"],recipe,role+"-launch.json"))
    elif family=="S3":
        receipt=read(folder/"parent-submit.json")
        add_call("controller-submit",receipt["before"],receipt["after"],read(folder/"returned-tool-result.json"))
        spans["controller-submit"]=receipt
        for role, recipe in (("parent","seed"),("child","restart")):
            job=case[role]
            roles.append((role,job,recipe,None))
            script=(folder/(role+".sbatch")).read_text()
            line,=[l for l in script.splitlines() if "/usr/bin/apptainer exec " in l and "/lmp -in /inputs/" in l]
            stage(f"jobs/{job}/launch.json",{"binds":re.findall(r"--bind (\S+)",line)})
            path=folder/(role+"-scheduler.json")
            snapshots[job]=[(parse_snapshot(read(path)["stdout"]),{"file":str(path)})]
    else:
        if family=="S1":
            add_call("B",case["dispatch"],case["result_return"],case["submission"])
        else:
            for owner,r in zip(("A","B"),case["calls"]):
                add_call(owner,r["dispatch"],r["return"],r["tool_result"])
        roles.append(("",case["job_id"],"staged","launch.json"))
    jobs, ops, notices, native = [], [], [], defaultdict(list)
    for role, job, recipe, launch in roles:
        if launch:
            stage(f"jobs/{job}/launch.json",read(folder/launch))
        jobs.append(dict(job=job,recipe=recipe,science="pass",failed=False,hosts=[],evidence=[{"file":str(folder/"result.json")}]))
    hosts=[p.split("-replay-")[-1].removesuffix(".tar.gz") for p in pins if "-replay-" in p and p.endswith(".tar.gz")]
    def collect(host, job, suffix):
        archive=scope(pins,host,job,suffix)
        rows,proofs,ranks=read_operations(archive,calls,root,manifest)
        if host == LOGIN and family == "S4":
            for call in calls.values():
                call["executor_windows"] = [dict(host=host,boot=row["boot"],pid=row["pid"],
                    begin=row["at"],end=row["at"]) for row in rows if row["operation"]=="fork"
                    and row["creator_pid"]==call["pid"] and row["boot"]==call["boot"]
                    and call["dispatch_ns"] <= row["at"] <= call["returned_ns"]]
            rows,proofs,ranks=read_operations(archive,calls,root,manifest)
        # Reconstruct the historical application image from its independently retained launch argv.
        if job and family!="S3":
            launch=read(root/f"jobs/{job}/launch.json")
            args=launch["step"]
            command=args[args.index("/usr/bin/python3"):] if "/usr/bin/python3" in args else []
            images=defaultdict(list)
            for op in rows:
                if op["operation"]=="exec":
                    images[op["pid"]].append(op)
            for op in rows:
                if op["operation"]=="open" and op["rank"] is not None:
                    img=max((e for e in images[op["pid"]] if e["at"]<=op["at"]),key=lambda x:x["at"],default={})
                    if command and img.get("argv")==command:
                        op["application"]=True
        for op in rows:
            op["initial_step"]=bool(job and op["step"]=="0" and case["worker_admission"]["accepted"])
        notices.extend((host,r) for r in ranks)
        ops.extend(rows)
        for j,w in proofs:
            native[j].append((job,w))
    collect(LOGIN,None,"")
    for role,job,recipe,launch in roles:
        for host in sorted(set(hosts)-{LOGIN}):
            collect(host,job,"-"+role if role else "")
    links,creators={},{}
    for job in jobs:
        job.update(ACCT[job["job"]])
        job["failed"] = job["state"]!="COMPLETED" or (family in {"S2","S2b"} and
            job["job"]==case["members_job"]["job_id"] and not case["science"]["passed"])
        if job["failed"]:
            job["science"]="fail"
        job["stderr"]=f"jobs/{job['job']}.stderr"
        if family in {"S2","S2b"} and job["job"]==case["members_job"]["job_id"]:
            path=root/job["stderr"]
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes((folder/"members.stderr").read_bytes())
            manifest["files"][job["stderr"]]={}
    if family=="S3":
        bind_direct_call(ops,calls["controller-submit"],"controller-submit",spans["controller-submit"])
        links,_,_,creators=link_submissions(jobs,snapshots,native,ops,[])
    else:
        for _,job,_,_ in roles:
            owners=[k for k,c in calls.items() if c["stdout"].strip()==job]
            proofs=native[job]
            if len(proofs)==1 and len(owners)==1 and proofs[0][0] is None:
                ctx,ev,out=proofs[0][1]
                owner=owners[0]
                call=calls[owner]
                if (ctx.source_host==call["host"] and ctx.boot_id==call["boot"]
                        and call["dispatch_ns"]<=ev.boot_ns<=call["returned_ns"]):
                    links[job]=owners
                    obs,=[r for r in ops if r["operation"]=="exec" and r["job"] is None
                          and r["pid"]==ev.tgid and r["at"]==ev.boot_ns]
                    creators[job]=(None,obs)
    if family in ("S2","S2b"):
        for op in ops:
            if op["operation"]!="open" or not op["job"] or not op.get("object_id"):
                continue
            witness=case["node_truth"].get(op["host"],{})
            dev=witness.get("device",0)
            identity=[(dev>>8 & 0xfff)|(dev>>32 & ~0xfff),(dev&0xff)|(dev>>12 & ~0xff),witness.get("inode")]
            if op["object_id"][-3:]==identity and op["job"]==witness["job_id"]:
                op["regular"]=True
    for job in jobs:
        job["hosts"] = sorted(set(hosts)-{LOGIN})
    units=make_units(root,manifest,calls,jobs,ops,notices,links,creators)
    record_units(slot,units,jobs,ops)
    inventory = [dict(question=u["question"],unit=u["unit"],eligible=u["eligible"],
                      visible=sorted(u["views"])) for u in units if u["question"] not in {"Q1","Q2","Q3"}]
    return dict(case=name,other_units=inventory,projection=projected(case,units,ops,calls,folder),units=[u for u in units if u["question"] in {"Q1","Q2","Q3"}],links=links)


if __name__=="__main__":
    runs=[]
    assert sha(F2/"runs.json") == read(F2/"receipt.json")["outputs_sha256"]["runs.json"]
    reference_path = OUT.parent/"scorer_v3/scenarios-rescore.json.gz"
    assert sha(reference_path) == read(OUT.parent/"scorer_v3/receipt.json")["artifacts"][reference_path.name]
    for case in read(F2/"runs.json")["rows"]:
        with TemporaryDirectory() as tmp:
            runs.append(replay(case,Path(tmp)))
        print(case["case"],flush=True)
    (OUT/"campaign25.json.gz").write_bytes(gzip.compress(json.dumps(runs,sort_keys=True).encode(),mtime=0))
    reference=json.loads(gzip.decompress((OUT.parent/"scorer_v3/scenarios-rescore.json.gz").read_bytes()))["rows"]
    report=compare(runs,reference)
    (OUT/"comparison.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report["counts"],len(report["differences"]))
    for i in range(1,6):
        slot=f"s1-{i:02}-disk"
        path=DATA/"s1-ordinary"/slot/"controller-result.json"
        case,=read(path)["cases"]
        qualification=read(OUT.parents[1]/"stage_f21"/"validation"/f"{slot}.json")
        assert qualification["qualified_by_original_reader"]
        with TemporaryDirectory() as tmp:
            replay(dict(case,scenario="S1",slot=slot,worker_admission={"accepted":True}),Path(tmp))
