"""Operator-only Slurm calibration. Exclusive paths and a durable submission identity."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from types import SimpleNamespace


def main():
    data=sys.stdin.buffer.read()
    p=json.loads(data)
    label=p["id"]
    if (not re.fullmatch("ambit-traj-reference-[0-9]{3}",label) or os.geteuid()==0 or
        os.uname().nodename!="white-lion-login" or p["schema"]!="ambit.trajectory-reference-input/v1"):
        raise ValueError("invalid calibration context")
    os.umask(0o077)
    root=Path("/nfshome/user_srishti")/label
    root.mkdir(mode=0o700)
    code={"__name__":"verified_mpi_driver"}
    exec(compile(p["driver"],"driver","exec"),code)
    driver=SimpleNamespace(**code)
    for name,expected in p["runtime_pins"].items():
        if driver.digest(Path(name))!=expected:
            raise ValueError("calibration runtime changed")
    work=root/"work"
    work.mkdir()
    (work/"reference.in").write_text(p["files"]["reference.in"])
    image=p["image"]
    exe=p["executable"]
    inside=subprocess.check_output(["/usr/bin/apptainer","exec","--contain","--cleanenv","--no-home",image,
                                    "/usr/bin/sha256sum",exe],cwd="/tmp",text=True).split()[0]
    runtime=["/usr/bin/apptainer","exec","--contain","--cleanenv","--no-eval","--no-home","--no-mount",
             "home,cwd,hostfs,bind-paths","--pwd","/work","--bind",str(work)+":/work:rw",image,exe,
             "-in","/work/reference.in","-log","/work/lammps.log"]
    step=["/usr/local/bin/flexcluster-ambit-srun","noaa-allow","--mpi=pmi2","--nodes=4","--ntasks=8",
          "--ntasks-per-node=2","--cpus-per-task=1","--cpu-bind=cores","--","/usr/bin/bash","-c",driver.SHIM,"ambit-rank"]
    batch=root/"reference.sbatch"
    batch.write_text("#!/usr/bin/bash\nset -eu\nIFS= read -r nonce < /proc/sys/kernel/random/uuid\nexec "+
                     shlex.join(step)+' "$nonce" '+shlex.join(runtime)+"\n")
    argv=["/usr/bin/sbatch","--parsable","--wait","--export=NIL","--nodes=4","--ntasks=8","--ntasks-per-node=2",
          "--cpus-per-task=1","--mem=3072M","--time=00:10:00","--nodelist="+",".join(driver.NODES),
          "--job-name="+label,"--chdir="+str(work),"--output="+str(work/"stdout"),"--error="+str(work/"stderr"),str(batch)]
    (root/"intent.json").write_text(json.dumps(argv))
    with subprocess.Popen(argv,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as proc:
        first=proc.stdout.readline().strip()
        if re.fullmatch("[1-9][0-9]*(;[^ ]+)?",first):
            (root/"accepted.json").write_text(json.dumps(dict(job=first.split(";")[0])))
        rest,diagnostic=proc.communicate(timeout=660)
    outputs={f.name:driver.digest(f) for f in work.iterdir() if f.is_file()}
    receipt=dict(id=label,job=first.split(";")[0],rc=proc.returncode,stderr=diagnostic,stdout=rest,outputs=outputs,
                 input_sha256=sys.argv[1],application_sha256=inside,argv=argv)
    (root/"setup-receipt.json").write_text(json.dumps(receipt))
    print(json.dumps(receipt))


if __name__=="__main__":
    main()
