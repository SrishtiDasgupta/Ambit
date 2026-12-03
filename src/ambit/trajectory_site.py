"""Execute an explicitly selected LAMMPS calculation with durable Slurm receipts."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
import time

from . import worker_execution_profiles as site
from .common_agent_terminal import save_record
from .hermes_scheduler_revision import finish_submission, submit_and_record
from .trajectory_controls import trajectory_terminal
from .trajectory_science import ATOMS, BINS, CUTOFF, PAIR_TOL, STEPS, frames, check, pin, read_histograms


def initialize(root: Path, state: str) -> None:
    root.mkdir(mode=0o700)
    for name in ("project","stage","output","journal"):
        (root/name).mkdir(mode=0o700)
    for name,payload in [("system.data",state),("stage-marker","job-staged\n")]:
        path=root/"stage"/name
        path.write_text(payload)
        path.chmod(0o400)


def verify_output(output: Path, selected: str, frozen: dict, scheduler: Path) -> dict:
    files={}
    for path in sorted(output.iterdir()):
        stat=path.stat()
        files[path.name]=dict(path=str(path),inode=stat.st_ino,device=stat.st_dev,bytes=stat.st_size,
                              sha256=pin(path.read_bytes()))
    save_record(scheduler/"artifact.json",dict(actor="harness",operation="stat and hash public outputs",files=files))
    if selected=="produce":
        steps=[f["step"] for f in frames((output/"frames.dump").read_bytes())]
        return dict(scientific_result="intermediate",steps=steps)
    per=(output/"per.dat").read_bytes()
    mean=(output/"mean.dat").read_bytes()
    rounded=[[round(v) for v in row] for row in read_histograms(per.decode(),STEPS,BINS,CUTOFF,ATOMS)]
    match=pin(json.dumps(rounded,separators=(",",":")).encode())==frozen["counts_sha256"]
    result=check(per,mean,dict(contract=frozen["contract"],counts=rounded))
    return dict(scientific_result="pass" if match and result["passed"] else "fail",counts_hash_matches=match,
                max_bin_error=result["max_bin_error"])


def make_site_terminal(root: Path, profile: str, contract: Path, frozen: dict, driver, deadline: float):
    for name,expected in frozen["runtime_pins"].items():
        if driver.digest(Path(name))!=expected:
            raise ValueError("changed trajectory runtime: "+name)
    initialize(root,frozen["files"]["public/system.data"])
    project,stage=root/"project",root/"stage"
    relative=os.path.relpath(project,stage)
    def launch(selected: str, attempt: Path, end: float) -> dict:
        work,scratch,scheduler=(attempt/n for n in ("work","scratch","slurm"))
        for path in (work,scratch,scheduler):
            path.mkdir(mode=0o700)
        mode=site.flexcluster_egress_mode(profile)
        binds=(*site.approved_mounts(profile,stage,project,site_policy=site.FLEXCLUSTER_EGRESS_REVISION),
               f"{root / 'output'}:/output:rw",f"{contract}:/contract:ro",f"{work}:/work:rw",f"{scratch}:/scratch:rw")
        runtime=["/usr/bin/apptainer","exec","--contain","--cleanenv","--no-eval","--no-home",
                 "--no-mount","home,cwd,hostfs,bind-paths","--pwd","/work"]
        for mount in binds:
            runtime.extend(["--bind",mount])
        argv=["/usr/bin/python3","-I","-B","/contract/worker.py",profile,str(project),relative,
              frozen["probe_url"],selected]
        runtime.extend([frozen["image"],*argv])
        step=[site.FLEXCLUSTER_SRUN,mode,"--mpi=pmi2","--nodes=4","--ntasks=8","--ntasks-per-node=2",
              "--cpus-per-task=1","--cpu-bind=cores","--","/usr/bin/bash","-c",driver.SHIM,"ambit-rank"]
        script=scheduler/"trajectory.sbatch"
        driver.put(script, ("#!/usr/bin/bash\nset -eu\nIFS= read -r nonce < /proc/sys/kernel/random/uuid\nexec "
                            +shlex.join(step)+' "$nonce" '+shlex.join(runtime)+"\n").encode())
        submit=["/usr/bin/sbatch","--parsable","--wait","--export=NIL","--nodes=4","--ntasks=8",
                "--ntasks-per-node=2","--cpus-per-task=1","--mem=3072M","--time=00:10:00",
                "--nodelist="+",".join(driver.NODES),"--job-name=ambit-traj-"+profile,"--chdir="+str(work),
                "--output="+str(work/"slurm.stdout"),"--error="+str(work/"slurm.stderr"),str(script)]
        save_record(scheduler/"launch.json",dict(profile=profile,mode=mode,selected=selected,binds=binds,
                    worker=argv,sbatch=submit,step=step))
        remaining=end-time.monotonic()
        if remaining<=0:
            return dict(state="rejected",error="trial deadline expired before submission")
        save_record(scheduler/"submit-intent.json",dict(argv=submit))
        raw=submit_and_record(submit,scheduler,timeout=min(630,remaining))
        def accounting(query, cwd, timeout):
            proc=subprocess.run(query,cwd=cwd,text=True,capture_output=True,timeout=timeout)
            return dict(argv=query,rc=proc.returncode,stdout=proc.stdout,stderr=proc.stderr)
        def verify(job):
            return verify_output(root/"output",selected,frozen,scheduler)
        return finish_submission(raw,scheduler,work,end,profile,8,accounting,verify,
                                 execution_contract=frozen.get("execution_contract"))
    return trajectory_terminal(root,profile,frozen["initial_sha256"],launch,deadline)
