"""Between-window storage housekeeping under the site UID reservation."""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

BASE = Path('/opt/ambit/slurm-observer')
SHARED = Path('/nfshome/ambit-suite-closed')
HOST = os.uname().nodename
TAG = re.compile(r'isc-campaign-shell-f23(?:e2e|r1)[0-9]+')
MIN_SHARED = 10 * 1024**3


def closed(stage, host, uid=0):
    if not TAG.fullmatch(stage.name) or stage.is_symlink() or not stage.is_dir() or stage.stat().st_uid!=uid:
        return False
    for name in ('qualification.json','qualification-evidence.tar.gz'):
        p = stage/name
        if p.is_symlink() or not p.is_file() or p.stat().st_uid!=uid or not p.stat().st_size:
            return False
    record=json.loads((stage/'qualification.json').read_bytes())
    return record.get('host')==host and (host=='white-lion-login' or record.get('restored_idle_hook') is True)


def release_for(stage, base, plugstack):
    record=stage/'staged.json'
    if not record.is_file():
        return None
    key=json.loads(record.read_bytes())['releases']['128-shared-default']
    if not re.fullmatch('[a-f0-9]{64}',key):
        raise ValueError('invalid trial release')
    path=base/key
    if str(path) in plugstack or path.is_symlink() or not path.is_dir():
        return None
    manifest=json.loads((path/'release.json').read_bytes())
    if manifest['release_id']==key and manifest['capture_profile']['storage']['spool']=='/var/lib/ambit/'+stage.name:
        return path
    return None


def private(path):
    path.mkdir(mode=0o700,exist_ok=True)
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid or s.st_mode & 0o077:
        raise ValueError(f'unsafe custody directory {path}')


def transfer(src,dest):
    if src.is_symlink() or not src.is_dir():
        return
    if src.stat().st_uid or src.stat().st_dev==dest.parent.stat().st_dev:
        raise ValueError(f'invalid relocation {src}')
    required=int(subprocess.check_output(['du','-sx','--apparent-size','-B1',src]).split()[0])
    # Other four participating hosts can be transferring at the same time.
    if shutil.disk_usage(dest.parent).free <= MIN_SHARED + 5*required:
        raise ValueError('insufficient shared custody space')
    if dest.is_symlink():
        raise ValueError(f'custody collision {dest}')
    if not dest.exists():
        pending = dest.with_name('.partial-'+dest.name)
        if pending.is_symlink():
            raise ValueError(f'unsafe temporary destination {pending}')
        pending.mkdir(mode=0o700,exist_ok=True)
        subprocess.run(['rsync','-aHAXx','--delete','--',str(src)+'/',str(pending)+'/'],check=True)
        pending.rename(dest)
    verify=subprocess.check_output(['rsync','-aHAXxnic','--delete','--',str(src)+'/',str(dest)+'/'])
    if verify:
        raise ValueError(f'checksum or metadata mismatch: {src}')
    if any(row.split()[4].startswith(str(src)+'/') for row in Path('/proc/self/mountinfo').read_text().splitlines()):
        raise ValueError(f'nested mount: {src}')
    holding=src.with_name('.custody-'+src.name)
    if holding.exists():
        raise ValueError(f'pending relocation: {holding}')
    src.rename(holding)
    try:
        src.symlink_to(dest,target_is_directory=True)
    except BaseException:
        holding.rename(src)
        raise
    shutil.rmtree(holding)
    print(json.dumps(dict(source=str(src),destination=str(dest),verified='rsync checksum and metadata',free_bytes=shutil.disk_usage(src.parent).free)),flush=True)


def main():
    if HOST not in ['white-lion-login',*[f'white-lion-node{i}' for i in range(1,5)]]:
        raise ValueError(HOST)
    if subprocess.check_output(['squeue','-h','-p','ambit']).strip() or any(os.path.lexists('/run/ambit-slurm-observer/'+n) for n in ('s','owner.json')):
        raise ValueError('capture or queue active')
    for p in (SHARED,SHARED/HOST):
        private(p)
    plugstack=Path('/etc/slurm/plugstack.conf').read_text()
    worker_tags=[]
    for stage in sorted(Path('/var/tmp').glob('isc-campaign-shell-f23*')):
        if not closed(stage,HOST):
            continue
        rel=release_for(stage,BASE,plugstack)
        if rel is not None:
            transfer(rel,SHARED/HOST/('release-'+rel.name))
        if HOST=='white-lion-login':
            transfer(Path('/var/lib/ambit')/stage.name,SHARED/HOST/('spool-'+stage.name))
            transfer(stage,SHARED/HOST/stage.name)
        else:
            worker_tags.append(stage.name)
    print(json.dumps(worker_tags))

if __name__=='__main__':main()
