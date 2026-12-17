"""Sequential worker pairs. Each arm blocks on completion; packages publish on closure."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
LOCK = HERE.parent / 'final_lammps/exclusivity/locked.sh'
def run(*args, **kwargs):
    subprocess.run(args,cwd=REPO,check=True,**kwargs)

def publish(folder, message):
    run('git','add','-f','--',folder)
    run('git','commit','--only','-m',message,'--',folder)
    run('git','push','private','HEAD:isc27-v4-scenarios')

def worker_pairs(workloads=None):
    run('shasum','-a','256','-c',HERE/'design.sha256')
    run('shasum','-a','256','-c',HERE/'worker-runner.sha256')
    plan=json.loads((HERE/'assignment.json').read_bytes())
    for workload, orders in (workloads if workloads is not None else {k: plan['pairs'][k] for k in ('lammps','opens','steps')}).items():
        for index,order in enumerate(orders,1):
            package=HERE/'results'/workload/f'pair-{index:02}'
            if package.exists():
                for mode in order:
                    path = package / (mode + '.json')
                    published = subprocess.check_output(
                        ['git', 'show', 'refs/remotes/private/isc27-v4-scenarios:' + str(path.relative_to(REPO))],
                        cwd=REPO)
                    if path.read_bytes() != published:
                        raise ValueError(f'completed pair differs from published evidence: {path}')
                continue
            package.mkdir(parents=True,exist_ok=False)
            try:
                for mode in order:
                    stamp=str(time.time_ns())
                    tag='f23e2e'+stamp
                    label='suite-rq4-'+stamp+'-g'
                    output=REPO/'temp'/('rq4-final-'+stamp)
                    output.mkdir()
                    pointer=dict(tag=tag,label=label,directory=str(output.relative_to(REPO)))
                    (package/(mode+'-source.json')).write_text(json.dumps(pointer,indent=2))
                    with (output/'lock.log').open('x') as log:
                        run('bash',LOCK,label,'bash',HERE/'worker-arm.sh',label,tag,workload,mode,output,stdout=log,stderr=subprocess.STDOUT)
                    row=json.loads((output/'sample.json').read_bytes())
                    if mode=='on':
                        raw=REPO/'temp'/('isc-campaign-shell-'+tag)
                        gates=json.loads((output/'gates.json').read_bytes())['samples']
                        if len(gates)!=1 or gates[0]['job']!=row['job'] or gates[0]['gap']:
                            raise ValueError('worker capture gate incomplete')
                        row['gate']=gates[0]
                        summary=json.loads((raw/'white-lion-node1-qualification.json').read_bytes())
                        terminal=summary['observed'][row['job']]['terminal']
                        row['terminal']=terminal
                        if not (terminal['capture_lifecycle_complete'] and terminal['cgroup_retired_before_close'] and terminal['storage']['archive_publication_complete_for_closed_streams']):
                            raise ValueError('incomplete archive closure')
                        row['exports']={}
                        for archive in raw.glob('*-evidence.tar.gz'):
                            with archive.open('rb') as f:
                                digest=hashlib.file_digest(f,'sha256').hexdigest()
                            row['exports'][archive.name]=dict(bytes=archive.stat().st_size,sha256=digest)
                    (package/(mode+'.json')).write_text(json.dumps(row,indent=2))
            except Exception as error:
                (package/'stop.txt').write_text(str(error)+'\n')
                publish(package,'Record RQ4 stopped worker pair '+workload+' '+str(index))
                raise
            publish(package,'Publish RQ4 worker pair '+workload+' '+str(index))

if __name__=='__main__':
    worker_pairs()
