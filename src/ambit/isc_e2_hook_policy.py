"""Check the released archive proxy in one container per E2 compute guest."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HOSTS = [f'white-lion-node{i}' for i in range(1, 6)]
PACKAGE = Path('/nfshome/user_srishti/ambit-stage-e2-c03')
IMAGE = '/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif'
WITNESS = """
import json, os, socket, sys
sys.path.insert(0, '/contract')
import profile
from profile_probe import proxy_check
cell, job, url = sys.argv[1:]
mode = os.environ['FLEXCLUSTER_AMBIT_EGRESS_MODE']
proxy = os.environ['HTTPS_PROXY']
revision = os.environ['FLEXCLUSTER_AMBIT_EGRESS_REVISION']
if (mode, revision, proxy) != (profile.flexcluster_egress_mode(cell), profile.FLEXCLUSTER_EGRESS_REVISION,
                               profile.FLEXCLUSTER_EGRESS_PROXY):
    raise ValueError('worker access configuration differs')
print(json.dumps(dict(host=socket.gethostname(), job=job, mode=mode, revision=revision, proxy=proxy,
                      response=proxy_check(proxy, cell=='A', url))))
"""


def verify(rows: list[dict], cell: str, job: str) -> None:
    if len(rows)!=len(HOSTS) or {r['host'] for r in rows}!=set(HOSTS):
        raise ValueError('missing or duplicate compute guest')
    key,status,mode = ('https_status',200,'noaa-allow') if cell=='A' else ('proxy_connect_status',403,'noaa-deny')
    if any(r['job']!=job or r['mode']!=mode or r['response'].get(key)!=status for r in rows):
        raise ValueError('unexpected worker archive policy outcome')


def main(manifest_pin: str) -> dict:
    job=os.environ['SLURM_JOB_ID']
    if os.geteuid()==0 or not job.isdecimal():
        raise ValueError('the control requires an unprivileged Slurm allocation')
    manifest=(PACKAGE/'members.sha256').read_bytes()
    if hashlib.sha256(manifest).hexdigest()!=manifest_pin:
        raise ValueError('unexpected workload manifest')
    for name,pin in json.loads(manifest).items():
        if name.startswith('lammps/contract/') or name=='spec.json':
            if hashlib.sha256((PACKAGE/name).read_bytes()).hexdigest()!=pin:
                raise ValueError('changed qualification member '+name)
    url=json.loads((PACKAGE/'spec.json').read_bytes())['lammps']['probe_url']
    report=dict(job=job,steps={},url=url)
    for cell,mode in [('B','noaa-deny'),('A','noaa-allow')]:
        args=['/usr/local/bin/flexcluster-ambit-srun',mode,'--nodes=5','--ntasks=5','--ntasks-per-node=1',
              '--cpus-per-task=1','--mpi=none','--cpu-bind=cores','--','/usr/bin/apptainer','exec','--contain',
              '--cleanenv','--no-eval','--no-home','--no-mount','home,cwd,hostfs,bind-paths','--pwd','/tmp',
              '--bind',str(PACKAGE/'lammps/contract')+':/contract:ro',IMAGE,
              '/usr/bin/python3','-I','-B','-c',WITNESS,cell,job,url]
        step=subprocess.run(args,text=True,capture_output=True,timeout=140)
        rows=[json.loads(line) for line in step.stdout.splitlines() if line.startswith('{')]
        report['steps'][cell]=dict(mode=mode,rc=step.returncode,workers=rows,stderr=step.stderr[-4096:])
        if step.returncode:
            report['error']='worker step failed'
            break
        try:
            verify(rows,cell,job)
        except ValueError as exc:
            report['error']=str(exc)
            break
    return report


if __name__=='__main__':
    print(json.dumps(main(sys.argv[1]),sort_keys=True))
