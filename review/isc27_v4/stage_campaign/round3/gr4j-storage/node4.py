"""Preserve closed node4 qualification directories on the shared operator filesystem."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess

assert os.uname().nodename == 'white-lion-node4'
source = Path('/var/tmp')
archive = Path('/nfshome/ambit-closed-node4-staging-20261212')
archive.mkdir(mode=0o700, exist_ok=True)
info = archive.lstat()
assert stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077
assert archive.stat().st_dev != source.stat().st_dev
assert not subprocess.check_output(['squeue','-h','-p','ambit']).strip()
assert not Path('/run/ambit-slurm-observer/owner.json').exists()
assert shutil.disk_usage(archive).free > 15*1024**3
before = shutil.disk_usage(source).free
moved = []
for p in sorted(source.iterdir()):
    if not p.name.startswith(('isc-campaign-shell-',)):
        continue
    if p.is_symlink() or not p.is_dir() or p.stat().st_uid or not (p/'qualification.json').is_file():
        continue
    result=json.loads((p/'qualification.json').read_bytes())
    if result.get('host') != 'white-lion-node4' or result.get('restored_idle_hook') is not True: continue
    target = archive/p.name
    if target.exists(): raise FileExistsError(target)
    # Copy before touching the only local copy. Verify content, metadata and link topology.
    subprocess.run(['cp','-a','--',str(p),str(target)],check=True)
    differences=subprocess.check_output(['rsync','-aHAXnic','--delete','--',str(p)+'/',str(target)+'/'])
    if differences: raise RuntimeError(f'Archive verification failed for {p}: {differences!r}')
    tomb = p.with_name('.archived-'+p.name)
    if tomb.exists(): raise FileExistsError(tomb)
    p.rename(tomb)
    try: p.symlink_to(target, target_is_directory=True)
    except BaseException:
        tomb.rename(p)
        raise
    shutil.rmtree(tomb)
    moved.append(p.name)
    print(json.dumps(dict(relocated=p.name,available=shutil.disk_usage(source).free)),flush=True)
    if shutil.disk_usage(source).free >= 3*1024**3: break
print(json.dumps(dict(before=before,after=shutil.disk_usage(source).free,archive=str(archive),count=len(moved))))
