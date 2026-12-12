"""Preserve disposable run trees by same-filesystem rename after successful export."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import subprocess
import sys
import tarfile

slot, pinned = sys.argv[1:]
if not re.fullmatch(r'isc-campaign-shell-f23e2e[0-9]+',slot) or not re.fullmatch(r'[0-9a-f]{64}',pinned):
    raise ValueError('Unsafe qualification identity or missing transport pin')
host=socket.gethostname()
if host not in {'white-lion-login',*(f'white-lion-node{i}' for i in range(1,5))}:
    raise ValueError(host)
uid=pwd.getpwnam('user_srishti').pw_uid
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for buf in iter(lambda:f.read(1024*1024),b''):
            h.update(buf)
    return h.hexdigest()
def private(p):
    if not p.exists():
        p.mkdir(mode=0o700)
    st=p.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid or st.st_mode & 0o077:
        raise PermissionError(p)
def inaccessible(path):
    # Test effective open/search, not just DAC bits.
    rc=subprocess.run(['runuser','-u','user_srishti','--','/usr/bin/python3','-I','-c',
        'import os,sys; print(os.getuid()); sys.exit(int(any(os.access(sys.argv[1],m) for m in (os.R_OK,os.W_OK,os.X_OK))))',
        str(path)],capture_output=True,check=False)
    if rc.stdout.strip()!=str(uid).encode() or rc.returncode!=0:
        raise PermissionError(str(path))
def move(src,parent,name):
    private(parent)
    dst=parent/name
    if src.is_symlink() or dst.is_symlink() or (src.exists()==dst.exists()):
        raise ValueError(f'Custody conflict {src} {dst}')
    if src.exists():
        if not src.is_dir() or src.stat().st_dev != parent.stat().st_dev:
            raise ValueError(f'Expected same-filesystem directory: {src}')
        src.rename(dst)
    inaccessible(src)
    inaccessible(dst)
    return dst
sealed=Path('/nfshome/ambit-round1-sealed')/slot
archive=sealed/(host+'-evidence.tar.gz')
if sha(archive)!=pinned: raise ValueError('Sealed transport differs from retrieved export')
raw=Path('/var/tmp')/slot
private_base=Path('/var/tmp/ambit-e2e-closed')
check=raw if raw.exists() else private_base/slot
if sha(check/'qualification-evidence.tar.gz')!=pinned: raise ValueError('Original transport mismatch')
quarantined=move(raw,private_base,slot)
if sha(quarantined/'qualification-evidence.tar.gz')!=pinned: raise ValueError('Quarantined transport differs')
inaccessible(quarantined/'controls.pyz')
inaccessible(quarantined/'qualification-evidence.tar.gz')
inaccessible(archive)
shared=Path('/nfshome/ambit-e2e-closed')/slot
home=Path('/nfshome/user_srishti')/slot
project=Path('/nfshome/ambit-projects')/slot
info=dict(host=host,uid=uid,raw=str(quarantined),sealed=str(archive),raw_and_sealed_sha256=pinned)
if host=='white-lion-login':
    private(shared.parent)
    private(shared)
    preserved=move(home,shared,'harness-home')
    move(project,shared,'public-fixture')
    stage=shared/'harness-staging.tar.gz'
    if not stage.exists():
        tmp=stage.with_suffix('.partial')
        with tarfile.open(tmp,'x:gz',dereference=False) as t:
            for f in sorted(preserved.iterdir()):
                if f.is_file() and not f.is_symlink() and f.suffix in {'.py','.sh','.sbatch'}:
                    t.add(f,arcname='harness-staging/'+f.name,recursive=False)
        tmp.chmod(0o400)
        tmp.rename(stage)
    if stage.stat().st_uid or stage.stat().st_mode & 0o077:
        raise PermissionError(stage)
    info.update(staging=str(stage),staging_sha256=sha(stage),
                scripts={p.name:sha(p) for p in preserved.iterdir() if p.is_file() and p.suffix in {'.py','.sh','.sbatch'}})
for p in (home, shared, project,shared/'harness-home/network.sh',shared/'harness-home/qualification-parent.sbatch',
          shared/'harness-staging.tar.gz'):
    inaccessible(p)
leftovers=[str(p) for base in (home.parent,raw.parent) for p in base.glob('isc-campaign-shell-f23e2e*')]
if leftovers:
    raise ValueError(f'Additional exposed qualification scratch: {leftovers}')
info['scratch_names_remaining']=leftovers
info['effective_access_denied']=True
print(json.dumps(info,sort_keys=True))
