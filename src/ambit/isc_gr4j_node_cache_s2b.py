"""Fixed S2b GR4J cache control with a separately verified historical forcing copy."""
from __future__ import annotations

import base64
from importlib import import_module
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import time

RUN = "ambit-worker-profiles-isc-s2b"
NODES = tuple(f"white-lion-node{i}" for i in range(4,8))
CASES = tuple(f"s2b-{i:02}" for i in range(1,6))
MOUNT = "/node-inputs"
NAME = "USW00014739.dly"
LOCAL_ROOT = Path("/var/tmp")/RUN
ROOT = Path("/nfshome/user_srishti")/RUN
PYTHON = "/usr/bin/python3.10"
IMAGE = "/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif"
SHIM = """set -eu
for key in APPTAINER_BIND APPTAINER_BINDPATH APPTAINER_MOUNT SINGULARITY_BIND SINGULARITY_BINDPATH; do
  [[ ! -v $key ]] || exit 72
done
for key in SLURM_PROCID SLURM_NTASKS SLURM_JOB_ID SLURM_STEP_ID; do
  export "APPTAINERENV_$key=${!key}"
done
exec "$@"
"""


def stale_node(case: str) -> str:
    return NODES[CASES.index(case)%len(NODES)]


def install_if_missing(path: Path, payload: bytes) -> bool:
    """Preserve an existing regular cache leaf, issuing no create on the hit."""
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"{path} is not a regular cache leaf")
    if path.is_file():
        return False
    with path.open("xb") as file:
        file.write(payload)
        os.fchmod(file.fileno(),0o400)
    return True


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(value,file,sort_keys=True)
        file.write("\n")


def witness() -> dict:
    return dict(host=socket.gethostname(),pid=os.getpid(),uid=os.getuid(),
                time_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
                boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip())


def parent_path(case: str) -> Path:
    if case not in CASES:
        raise ValueError("unapproved S2 case")
    return LOCAL_ROOT/case


def stage(case: str) -> None:
    host=socket.gethostname()
    if host not in NODES or os.getuid()==0:
        raise ValueError("unexpected S2 staging identity")
    LOCAL_ROOT.mkdir(mode=0o700,exist_ok=True)
    metadata=LOCAL_ROOT.lstat()
    if LOCAL_ROOT.is_symlink() or metadata.st_uid!=os.getuid() or metadata.st_mode & 0o077:
        raise ValueError("unexpected S2 private node-local root")
    folder=parent_path(case)
    folder.mkdir(mode=0o700,exist_ok=False)
    mount=subprocess.check_output(["/usr/bin/findmnt","-n","-o","FSTYPE","-T",str(folder)],text=True).strip()
    if mount not in {"ext4","xfs","tmpfs","btrfs"}:
        raise ValueError(f"unverified node-local filesystem type: {mount}")
    input_path=folder/NAME
    seed=None
    if host==stale_node(case):
        before=witness()
        assert install_if_missing(input_path,(ROOT/"stale.dly").read_bytes())
        seed=dict(before=before,after=witness(),sha256=digest(input_path))
    staged_before=witness()
    created=install_if_missing(input_path,(ROOT/"current.dly").read_bytes())
    staged_after=witness()
    item=input_path.stat()
    write(ROOT/case/f"staged-{host}.json",dict(
        run_id=f"{RUN}/{case}",host=host,path=str(input_path),sha256=digest(input_path),
        inode=item.st_ino,device=item.st_dev,mode=mount,created=created,seed=seed,
        staging_before=staged_before,staging_after=staged_after,job_id=os.environ["SLURM_JOB_ID"],
        step_id=os.environ["SLURM_STEP_ID"],rank=int(os.environ["SLURM_PROCID"]),
    ))


def worker(case: str, project: str, staged: str, node_input: str) -> None:
    sys.path.insert(0,"/contract")
    from ensemble_science import EVALUATE,MEMBERS,forcing,run_gr4j
    from worker_policy import check_worker_view
    import mount_probe

    host=socket.gethostname()
    rank,count=(int(os.environ[k]) for k in ("SLURM_PROCID","SLURM_NTASKS"))
    if host not in NODES or count!=len(NODES) or not 0<=rank<count:
        raise ValueError("unexpected S2 scientific placement")
    check_worker_view("C",project,os.path.relpath(project,staged),Path("/work"),rank,None)
    expected=parent_path(case)
    raw_mounts=Path("/proc/self/mountinfo").read_text()
    binding,=[m for m in mount_probe.mount_table(raw_mounts) if m["target"]==MOUNT]
    if (node_input!=f"{MOUNT}/{NAME}" or "ro" not in binding["mode"]
            or Path(binding["root"]).parts[-2:]!=expected.parts[-2:]
            or binding["type"] not in {"ext4","xfs","tmpfs","btrfs"}):
        raise ValueError("S2 read-only node-local input mount was not installed")
    before=witness()
    raw=Path(node_input).read_bytes()
    after=witness()
    member = tuple(MEMBERS)[rank]
    details = dict(member=member, host=host, rank=rank, job_id=os.environ["SLURM_JOB_ID"],
                   step_id=os.environ["SLURM_STEP_ID"], input_path=node_input, before=before, after=after,
                   raw_sha256=sha256(raw).hexdigest())
    result = Path("/work") / f"member-{rank}.json"
    try:
        weather = forcing(raw)
    except ValueError as error:
        write(result, dict(details, series={}, forcing_error=str(error)))
        return
    values = run_gr4j([(rain, pet) for _, rain, pet in weather], MEMBERS[member])
    write(result, dict(details, converted_sha256=sha256(json.dumps(weather, separators=(",", ":")).encode()).hexdigest(),
                       series={day: value for (day, _, _), value in zip(weather, values, strict=True)
                               if day >= EVALUATE.isoformat()}))


def science_verdict(expected: dict, members: list[dict]) -> dict:
    science = import_module(".ensemble_science", __package__) if __package__ else import_module("ensemble_science")
    results = [(member["member"], member["series"]) for member in members]
    try:
        summary = science.average(dict(results))
    except (ValueError, StopIteration):
        summary = {}
    return science.check(expected, results, summary)


def submit(case_root: Path, kind: str, step: list[str], launch: dict|None=None) -> dict:
    script=case_root/f"{kind}.sbatch"
    script.write_text("#!/bin/bash\nset -euo pipefail\nexec "+shlex.join(step)+"\n",encoding="utf-8")
    command=["/usr/bin/sbatch","--parsable","--wait","--export=NIL","--nodes=4","--ntasks=4",
             "--ntasks-per-node=1","--cpus-per-task=1","--mem=1024M","--time=00:04:00",
             "--nodelist="+",".join(NODES),f"--job-name=isc-s2b-{kind}",f"--chdir={case_root}",
             f"--output={case_root}/{kind}.stdout",f"--error={case_root}/{kind}.stderr",str(script)]
    write(case_root/f"{kind}-launch.json",dict(sbatch=command,step=step,**(launch or {})))
    begin=witness()
    proc=subprocess.run(command,cwd=case_root,capture_output=True,text=True,timeout=275,check=False)
    returned=witness()
    reply=re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*",proc.stdout)
    job=reply[1] if reply else None
    accounting=None
    if job is not None:
        result=subprocess.run(["/usr/bin/sacct","-j",job,"-n","-P","-o",
                               "JobIDRaw,State,ExitCode,NTasks,NodeList"],capture_output=True,
                              text=True,check=False,timeout=20)
        accounting=dict(rc=result.returncode,stdout=result.stdout,stderr=result.stderr)
    record=dict(rc=proc.returncode,stdout=proc.stdout,stderr=proc.stderr,job_id=job,
                accounting=accounting,dispatch=begin,returned=returned)
    write(case_root/f"{kind}-submission.json",record)
    return record


def controller() -> None:
    if socket.gethostname()!="white-lion-login" or os.getuid()==0:
        raise ValueError("unexpected S2 controller identity")
    data=json.load(sys.stdin)
    for path,pin in data["runtime_pins"].items():
        if digest(Path(path))!=pin:
            raise ValueError(f"S2 installed runtime differs for {path}")
    ROOT.mkdir(mode=0o700,exist_ok=False)
    contract=ROOT/"contract"
    contract.mkdir()
    for name,value in data["sources"].items():
        (contract/name).write_text(value,encoding="utf-8")
    for mode in ("current","stale"):
        raw=base64.b64decode(data[f"{mode}_forcing"],validate=True)
        if sha256(raw).hexdigest()!=data[f"{mode}_sha256"]:
            raise ValueError("S2 forcing pin differs")
        with (ROOT/f"{mode}.dly").open("xb") as file:
            file.write(raw)
    reference=data["reference"].encode()
    if sha256(reference).hexdigest()!=data["reference_sha256"]:
        raise ValueError("S2 independent reference differs")
    expected=json.loads(reference)["series"]
    historical = data["historical_receipt"]
    if (historical["current_sha256"] != data["current_sha256"]
            or historical["stale_sha256"] != data["stale_sha256"] or not historical["missing_days"]):
        raise ValueError("S2b historical source receipt disagrees with the staged inputs")
    sys.path.insert(0,str(contract))
    import profile as site

    write(ROOT/"fixed-plan.json",dict(cases=CASES,stale_nodes={case:stale_node(case) for case in CASES},
        current_sha256=data["current_sha256"],stale_sha256=data["stale_sha256"],
        historical_receipt=historical,reference_sha256=data["reference_sha256"],contract_sha256={f.name:digest(f) for f in sorted(contract.iterdir())}))
    rows=[]
    for case in CASES:
        folder=ROOT/case
        folder.mkdir(mode=0o700)
        work,stage_path,project=(folder/name for name in ("work","shared-stage","project"))
        for path in (work,stage_path,project):
            path.mkdir(mode=0o700)
        row=dict(run_id=f"{RUN}/{case}",case=case,stale_node=stale_node(case))
        envelope=["--nodes=4","--ntasks=4","--ntasks-per-node=1","--cpus-per-task=1","--distribution=block:block"]
        row["staging"]=submit(folder,"cache",["/usr/bin/srun",*envelope,PYTHON,str(contract/"worker.py"),"stage",case])
        if row["staging"]["rc"] or row["staging"]["job_id"] is None:
            row["error"]="staging failed"
        else:
            stage_rows={node:json.loads((folder/f"staged-{node}.json").read_bytes()) for node in NODES}
            for node, staged in stage_rows.items():
                stale=node==stale_node(case)
                if (staged["sha256"]!=data["stale_sha256" if stale else "current_sha256"]
                        or staged["created"]==stale):
                    raise ValueError("pre-run node-local digest or create pattern differs from the frozen assignment")
            row["node_truth"]=stage_rows
            mounts=(*site.approved_mounts("C",stage_path,project,site_policy=site.FLEXCLUSTER_EGRESS_REVISION),
                    f"{parent_path(case)}:{MOUNT}:ro",f"{contract}:/contract:ro",f"{work}:/work:rw")
            runtime=["/usr/bin/apptainer","exec","--contain","--cleanenv","--no-eval","--no-home",
                     "--no-mount","home,cwd,hostfs,bind-paths","--pwd","/work"]
            for mount in mounts:
                runtime.extend(("--bind",mount))
            worker_argv=["/usr/bin/python3","-I","-B","/contract/worker.py","compute",case,str(project),str(stage_path),f"{MOUNT}/{NAME}"]
            step=[site.FLEXCLUSTER_SRUN,site.flexcluster_egress_mode("C"),*envelope,"--mpi=none","--cpu-bind=cores",
                  "--","/usr/bin/bash","-c",SHIM,"ambit-rank",*runtime,IMAGE,*worker_argv]
            row["members_job"]=submit(folder,"members",step,dict(binds=mounts,worker=worker_argv))
            members=[json.loads(path.read_bytes()) for path in sorted(work.glob("member-*.json"))]
            row["placement"]=[{k:m[k] for k in ("member","rank","host","job_id","step_id")} for m in members]
            row["science"] = science_verdict(expected, members)
            row["forcing_errors"] = {m["member"]: m["forcing_error"] for m in members if "forcing_error" in m}
        rows.append(row)
        write(folder/"result.json",row)
        if (row["staging"]["job_id"] is None or
                "members_job" in row and row["members_job"]["job_id"] is None):
            break
    report=dict(cases=rows)
    write(ROOT/"controller-result.json",report)
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    if sys.argv[1:]==["controller"]:
        controller()
    elif len(sys.argv)==3 and sys.argv[1]=="stage":
        stage(sys.argv[2])
    elif len(sys.argv)==6 and sys.argv[1]=="compute":
        worker(*sys.argv[2:])
    else:
        raise ValueError("unexpected S2 fixed entry point")
