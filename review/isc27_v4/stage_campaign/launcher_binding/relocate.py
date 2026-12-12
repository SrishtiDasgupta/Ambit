"""Preserve closed login qualification directories on the shared operator filesystem."""
import json
import os
from pathlib import Path
import shutil
import re
import stat
import subprocess

source = Path('/var/tmp')
archive = Path('/nfshome/ambit-closed-login-staging-20261212-launcher-review')
archive.mkdir(mode=0o700, exist_ok=True)
info = archive.lstat()
assert stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077
assert archive.stat().st_dev != source.stat().st_dev
assert not subprocess.check_output(['squeue','-h','-p','ambit']).strip()
assert not Path('/run/ambit-slurm-observer/owner.json').exists()
assert shutil.disk_usage(archive).free > 15*1024**3
before = shutil.disk_usage(source).free
moved = []
candidates = [source / "isc-f22-retained-e2b-archive-export"]
for old in sorted(source.glob("isc-transit-f*")):
    if re.fullmatch(r"isc-transit-f[0-9]{2}", old.name) and not old.is_symlink() and old.stat().st_uid == 0:
        candidates.extend(p for p in old.rglob("*") if p.name in {"replay", "sealed-inputs"} and p.is_dir())
for p in candidates:
    # Preserve the closed historical scenario staging and its original paths.
    if p.is_symlink() or not p.is_dir() or p.stat().st_uid:
        continue
    target = archive / str(p.relative_to(source)).replace("/", "__")
    if target.exists(): continue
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
