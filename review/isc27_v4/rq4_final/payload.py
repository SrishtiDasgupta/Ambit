"""Measured worker payload. All preparation precedes the monotonic timer."""
from cpu_record import counters, snapshot
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import tempfile

def main(workload):
    job = os.environ["SLURM_JOB_ID"]
    base = Path.cwd()
    work = base / job
    work.mkdir()
    os.chdir(work)
    if workload == "lammps":
        trajectory = (base / "ordinary.in").read_bytes()
        if hashlib.sha256(trajectory).hexdigest() != "7aae165cecce6431239b678db1f1b0d396c0dc13a4c5fffb02740e7392b0f96b":
            raise ValueError("ordinary science input mismatch")
        Path("trajectory.in").write_bytes(trajectory.replace(b"run 3000\n", b"run 1400\n"))
    target = base / "open-target"
    local = None
    if workload == "local_opens":
        local = tempfile.TemporaryDirectory(prefix="rq4-opens-", dir="/var/tmp")
        target = Path(local.name) / "open-target"
        target.write_bytes(b"RQ4")
    def opens(count):
        for _ in range(count):
            os.close(os.open(target, os.O_RDONLY))
    if workload in ("opens", "local_opens"):
        fstype = subprocess.check_output(["findmnt", "-no", "FSTYPE", "-T", target], text=True).strip()
        allowed = ("nfs", "nfs4") if workload == "opens" else ("ext4", "xfs", "btrfs")
        if fstype not in allowed:
            raise ValueError(f"{workload}: unexpected filesystem {fstype}")
        opens(1000)
    tag = "f23e2e" + base.name.split("-")[-2]
    before = snapshot(tag, job)
    started = time.monotonic_ns()
    if workload == "lammps":
        subprocess.run(["srun", "--mpi=pmi2", "-n8", "/opt/site/lammps/bin/lmp", "-in", "trajectory.in"], check=True)
    elif workload in ("opens", "local_opens"):
        opens(1_000_000)
    elif workload == "steps":
        for _ in range(200):
            subprocess.run(["srun", "-n1", "/bin/true"], check=True)
    else:
        raise ValueError(workload)
    elapsed = time.monotonic_ns() - started
    cpu = counters(before, snapshot(tag, job))
    if workload == "lammps":
        if not all(Path(f).stat().st_size for f in ("final.restart", "final.data")):
            raise ValueError("missing LAMMPS output")
    extra = {}
    if local is not None:
        extra = dict(target=str(target), fstype=fstype, device=target.stat().st_dev)
        local.cleanup()
    (base / "timing.json").write_text(json.dumps(dict(**extra, job=job, workload=workload, wall_ns=elapsed, cpu=cpu,
        host=os.uname().nodename, timed_opens=1_000_000 if workload in ("opens", "local_opens") else None)))

if __name__ == "__main__":
    main(sys.argv[1])
