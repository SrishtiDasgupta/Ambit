"""LAMMPS science, rank placement evidence and matched CPU endpoints."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from cpu_record import counters, snapshot

def rank(root):
    cpus=sorted(os.sched_getaffinity(0))
    i=int(os.environ["SLURM_PROCID"])
    if cpus != [i]:
        raise RuntimeError(f"rank {i} has CPU mask {cpus}")
    (root/f"rank-{i}.json").write_text(json.dumps(cpus))
    os.execv("/opt/site/lammps/bin/lmp",["lmp","-in","trajectory.in"])

def run(variant, steps, mode):
    base=Path.cwd()
    job=os.environ["SLURM_JOB_ID"]
    root=base/job
    root.mkdir()
    os.chdir(root)
    ranks={"A":7,"B":4}[variant]
    grid={"A":b"7 1 1","B":b"2 2 1"}[variant]
    data=(base/"ordinary.in").read_bytes()
    if hashlib.sha256(data).hexdigest()!="7aae165cecce6431239b678db1f1b0d396c0dc13a4c5fffb02740e7392b0f96b":
        raise ValueError("input mismatch")
    Path("trajectory.in").write_bytes(data.replace(b"processors 4 2 1", b"processors "+grid).replace(b"run 3000\n",f"run {steps}\n".encode()))
    tag="f23e2e"+base.name.split("-")[-2]
    before=snapshot(tag,job)
    started=time.monotonic_ns()
    subprocess.run(["srun","--mpi=pmi2","-n",str(ranks),"--cpu-bind=map_cpu:"+",".join(map(str,range(ranks))),
                    "/usr/bin/python3",str(base/"variant.py"),"rank",str(root)],check=True)
    wall_ns=time.monotonic_ns()-started
    cpu=counters(before,snapshot(tag,job))
    rank_masks=[json.loads((root/f"rank-{i}.json").read_bytes()) for i in range(ranks)]
    if not all(Path(f).stat().st_size for f in ("final.data","final.restart")):
        raise ValueError("missing LAMMPS output")
    loop=re.search(r"^Loop time of ([\d.eE+-]+) on (\d+) procs for (\d+) steps with 500000 atoms$",Path("log.lammps").read_text(),re.M)
    if not loop or (int(loop[2]),int(loop[3]))!=(ranks,steps):
        raise ValueError("science shape mismatch")
    result=dict(workload="lammps",host=os.uname().nodename,job=job,variant=variant,steps=steps,rank_masks=rank_masks,
                loop_seconds=float(loop[1]),wall_ns=wall_ns,cpu=cpu)
    (base/"timing.json").write_text(json.dumps(result))

if __name__=="__main__":
    if sys.argv[1]=="rank":
        rank(Path(sys.argv[2]))
    else:
        run(sys.argv[1],int(sys.argv[2]),sys.argv[3])
