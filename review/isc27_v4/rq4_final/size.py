"""Excluded capacity and runtime calibration. Timing starts inside the allocation."""
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

root=Path.cwd()
report={}
def timed(name,run):
    cpu=lambda:sum(resource.getrusage(scope).ru_utime+resource.getrusage(scope).ru_stime
                   for scope in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN))
    before=cpu()
    start=time.monotonic_ns()
    run()
    report[name]=dict(wall_seconds=(time.monotonic_ns()-start)/1e9,driver_cpu_seconds=cpu()-before)
    Path('sizing.json').write_text(json.dumps(report,indent=2))
template=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(template).hexdigest()=='7aae165cecce6431239b678db1f1b0d396c0dc13a4c5fffb02740e7392b0f96b'
assert template.count(b'run 3000\n')==1
Path('trajectory.in').write_bytes(template.replace(b'run 3000\n',b'run 300\n'))
timed('lammps_300',lambda:subprocess.run(['srun','--mpi=pmi2','-n8','/opt/site/lammps/bin/lmp','-in','trajectory.in'],check=True))
assert Path('final.restart').stat().st_size>0 and Path('final.data').stat().st_size>0
target=root/'open-target'
target.write_bytes(b'RQ4')
assert subprocess.check_output(['findmnt','-n','-o','FSTYPE','-T',target],text=True).strip() in ('nfs','nfs4')
def opens(n):
    for _ in range(n):
        os.close(os.open(target,os.O_RDONLY))
opens(1000)
timed('opens_100000',lambda:opens(100000))
def steps():
    for _ in range(20):
        subprocess.run(['srun','-n1','/bin/true'],check=True)
timed('steps_20',steps)
