"""Independent launcher processes for controls. Slurm IDs come from live allocations."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

client = dict(os.environ, SLURM_CONF='/opt/ambit/launcher-receipt-q1/slurm.conf')
base = ['-p', 'ambit', '-N1', '-n1', '-t', '2']
def child(argv, *, env=client, new_session=False):
    return subprocess.Popen(argv, cwd='/tmp', env=env, start_new_session=new_session)
def wait(p):
    rc = p.wait(timeout=100)
    print(json.dumps(dict(pid=p.pid, argv=p.args, exit=rc)),flush=True)
    if rc:
        raise ValueError(f'launcher exit {rc}')

# Both direct launchers share a kernel session. Distinct nodes permit overlap.
launches = [child(['srun', *base, '-w', f'white-lion-node{n}', 'sleep', '3']) for n in (1,2)]
for p in launches:
    wait(p)
# Allocation leader reports its granted ID before the independent step client starts.
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)/'job'
    alloc = child(['salloc',*base,'-w','white-lion-node1','/bin/sh','-c',
                   'echo "$SLURM_JOB_ID" > "$1"; sleep 8','sh',str(path)],new_session=True)
    try:
        until=time.monotonic()+60
        while not path.exists() and alloc.poll() is None and time.monotonic()<until:
            time.sleep(.05)
        job=path.read_text().strip()
        assert job.isdecimal()
        wait(child(['srun','--jobid='+job,'-n1','sleep','2'],new_session=True))
    finally:
        wait(alloc)
# Alternate conditions, with reversed order in alternate pairs.
for launcher in ('srun','salloc'):
    for pair in range(3):
        for enabled in ((False,True) if pair%2==0 else (True,False)):
            before=time.monotonic_ns()
            p=child([launcher,*base,'-w','white-lion-node1','/bin/true'],env=client if enabled else os.environ)
            wait(p)
            print(json.dumps(dict(launcher=launcher,pair=pair,enabled=enabled,wall_ns=time.monotonic_ns()-before)),flush=True)
