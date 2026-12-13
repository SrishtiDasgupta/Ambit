"""Preserve stopped trial directories in operator custody before reclaiming local blocks."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

HOST=os.uname().nodename
STORE=Path('/nfshome/ambit-worker-custody')
ROOTS={'staging':Path('/var/tmp'),'spool':Path('/var/lib/ambit')}

def secure(path):
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid or s.st_mode & 0o077:
        raise ValueError(f'Untrusted custody directory {path}')

def hashfile(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
    return h.hexdigest()

def tar(path):
    return ['tar','--sort=name','--acls','--xattrs','--selinux','--numeric-owner','--one-file-system',
            '--format=pax','--pax-option=delete=atime,delete=ctime','-cf','-','-C',str(path),'.']

def hashsource(path):
    with subprocess.Popen(tar(path),stdout=subprocess.PIPE) as proc:
        h=hashlib.sha256()
        for chunk in iter(lambda:proc.stdout.read(1048576),b''): h.update(chunk)
        if proc.wait(): raise ValueError(path)
    return h.hexdigest()

def log(event,**values):
    with (STORE/HOST/'transfer.jsonl').open('a') as f:
        f.write(json.dumps(dict(time_ns=time.time_ns(),event=event,**values))+'\n')
        f.flush();os.fsync(f.fileno())

def run(action, tags):
    if not re.fullmatch('white-lion-node[1-4]',HOST): raise ValueError(HOST)
    if subprocess.check_output(['squeue','-h','-p','ambit']).strip() or Path('/run/ambit-slurm-observer/owner.json').exists():
        raise ValueError('Observer or queue active')
    for d in [STORE,STORE/HOST]:
        d.mkdir(mode=0o700,exist_ok=True);secure(d)
    selected=[]
    for tag in tags:
        if not re.fullmatch('isc-campaign-shell-f23[a-z0-9]+',tag): raise ValueError(tag)
        stage=ROOTS['staging']/tag
        # The trusted local close record is required before preparing a transfer.
        if action=='prepare':
            if stage.is_symlink() or not stage.is_dir(): continue
            receipt=stage/'qualification.json'
            if not receipt.is_file() or receipt.is_symlink() or receipt.stat().st_uid: continue
            data=json.loads(receipt.read_bytes())
            if data.get('host')!=HOST or data.get('restored_idle_hook') is not True: continue
        for kind,root in ROOTS.items():
            src=root/tag
            dest=STORE/HOST/(tag+'-'+kind+'.tar')
            token=dest.with_suffix('.login-sha256')
            if not src.is_dir() or src.is_symlink(): continue
            if src.stat().st_uid or src.stat().st_dev==STORE.stat().st_dev: raise ValueError(src)
            if any(stat.S_ISSOCK(p.lstat().st_mode) for p in src.rglob('*')): raise ValueError(f'Live socket under {src}')
            if action=='prepare':
                if not dest.exists():
                    import tempfile
                    fd,name=tempfile.mkstemp(dir=dest.parent,prefix='.incomplete-')
                    try:
                        with os.fdopen(fd,'wb') as out:
                            subprocess.run(tar(src),stdout=out,check=True)
                            out.flush();os.fsync(out.fileno())
                        os.link(name,dest)
                    finally: Path(name).unlink()
                digest=hashsource(src)
                if hashfile(dest)!=digest: raise ValueError(f'Copy mismatch: {src}')
                selected.append(dict(path=str(dest),sha256=digest))
                log('copied',tag=tag,kind=kind,sha256=digest)
            else:
                if not token.exists(): continue
                digest=token.read_text().strip()
                if not re.fullmatch('[0-9a-f]{64}',digest) or hashfile(dest)!=digest or hashsource(src)!=digest: raise ValueError(src)
                # Refuse local nested mounts before recursive removal.
                if any(line.split()[4].startswith(str(src)+'/') for line in Path('/proc/self/mountinfo').read_text().splitlines()): raise ValueError(src)
                reclaimed=int(subprocess.check_output(['du','-sx','-B1',str(src)]).split()[0])
                log('verified-before-removal',tag=tag,kind=kind,sha256=digest,local_bytes=reclaimed)
                shutil.rmtree(src)
                log('removed',tag=tag,kind=kind,sha256=digest,local_bytes=reclaimed)
                selected.append(dict(tag=tag,kind=kind,bytes=reclaimed))
    print(json.dumps(selected))

if __name__=='__main__': run(sys.argv[1],sys.argv[2:])
