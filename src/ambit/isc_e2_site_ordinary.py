"""Export only the scientific operands and witnesses belonging to one E2 job."""
import hashlib
import json
import os
import subprocess
from pathlib import Path
import re
import sys


def load(p):
    return json.loads(p.read_bytes())


def backing(mount: dict, path: str):
    """Server and exported path of a file under an NFS bind."""
    if mount.get('type') not in ('nfs','nfs4'):
        return None
    server,separator,tree=mount['source'].partition(':/')
    if not separator or not server:
        return None
    relative=Path(path).relative_to(mount['target'])
    return [server,str(Path('/'+tree)/Path(mount['root']).relative_to('/')/relative)]


def extract(case: Path) -> dict:
    data=load(case/'ordinary.json')
    route=data['route']
    work=case/('route/work' if route=='noaa' else 'work')
    prepared=case/'preparation.json'
    result=dict(ordinary=data,preparation=load(prepared) if prepared.exists() else None,ranks=[])
    if data['job'] is None:
        return result
    mounts=json.loads(subprocess.check_output(['/usr/bin/findmnt','-J','-T',str(case),'-o','TARGET,SOURCE,FSTYPE,FSROOT']))
    item,=mounts['filesystems']
    login_mount={'source':item['source'],'target':item['target'],'type':item['fstype'],'root':item['fsroot']}
    live=case/'live-job.json'
    result['live_scheduler']=load(live) if live.is_file() else None
    for rank in range(data['ranks']):
        view=work/f'view-{rank}.json'
        begin=work/f'science-begin-{rank}.json'
        result_path=work/f'science-{rank}.json'
        if not view.exists() or not begin.exists():
            result['ranks'].append(dict(rank=rank,reason='missing admitted worker view or start'))
            continue
        v,b=load(view),load(begin)
        worker=load(result_path) if result_path.exists() else {}
        witness=b.get('process',b.get('process_begin'))
        operand={'lammps':'/job-inputs/system.data','gr4j':'/shared-project/USW00014739.dly'}.get(route,worker.get('path'))
        if not operand:
            result['ranks'].append(dict(rank=rank,reason='worker did not declare operand'))
            continue
        folder,name=operand.strip('/').split('/')
        if folder not in ('shared-project','job-inputs') or not re.fullmatch(r'[A-Za-z0-9._-]+',name):
            raise ValueError('unexpected worker operand')
        subject=(case/'route' if route=='noaa' else case)/('view/job-inputs' if folder=='job-inputs' else 'project')/name
        st=subject.stat()
        mount=v['shared'] if folder=='shared-project' else v['staged']
        source=backing(login_mount,str(subject))
        worker_source=backing(mount,operand)
        duration=(worker['body_end_ns']-worker['body_start_ns'] if 'body_end_ns' in worker else None)
        result['ranks'].append(dict(rank=rank,host=v['host'],mount_ns=v['mount_namespace_inode'],network_ns=v['netns_inode'],
                begin=witness,end=worker.get('process_end'),operand=operand,subject=str(subject),
                subject_sha256=hashlib.sha256(subject.read_bytes()).hexdigest(),inode=st.st_ino,
                view_sha256=hashlib.sha256(view.read_bytes()).hexdigest(),
                output_sha256=hashlib.sha256(result_path.read_bytes()).hexdigest() if result_path.exists() else None,
                mount=mount,login_device=[os.major(st.st_dev),os.minor(st.st_dev)],
                matched_export=bool(source and worker_source==source),login_backing=source,worker_backing=worker_source,
                body_ns=duration,proxy=v.get('proxy'),probe=v.get('probe')))
        if 'scientific_rank' in worker:
            result['ranks'][-1].update(scientific_rank=worker['scientific_rank'], cpus=worker['cpus'])
    return result


if __name__=='__main__':
    print(json.dumps(extract(Path(sys.argv[1])),sort_keys=True))
