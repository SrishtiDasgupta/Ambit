"""Preserve redundant native build inputs from closed scenario staging on shared storage."""
import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--all-closed-scenarios',action='store_true')
options=parser.parse_args()
base=Path('/var/tmp')
store=Path('/nfshome/ambit-final-closed-native-inputs')
store.mkdir(mode=0o700,exist_ok=True)
assert store.lstat().st_uid==0 and stat.S_ISDIR(store.lstat().st_mode) and not store.stat().st_mode & 0o077
assert store.stat().st_dev!=base.stat().st_dev and shutil.disk_usage(store).free>15*1024**3
assert not subprocess.check_output(['squeue','-h','-p','ambit']).strip() and not Path('/run/ambit-slurm-observer/owner.json').exists()
floor=(2*1024+(512 if options.all_closed_scenarios else 256))*1024**2
pattern='scope-ambit-worker-profiles-isc-*' if options.all_closed_scenarios else 'scope-ambit-worker-profiles-isc-s3*'
for project in sorted(base.glob(pattern)):
    if shutil.disk_usage(base).free >= floor:
        break
    src=project/'incoming'
    if (project.is_symlink() or project.stat().st_uid or src.is_symlink() or not src.is_dir()
            or src.stat().st_uid or not (project/'review.json').is_file() or not (project/'replay.tar.gz').is_file()):
        continue
    target=store/project.name
    if target.exists():
        raise FileExistsError(target)
    subprocess.run(['cp','-a','--',str(src),str(target)],check=True)
    if subprocess.check_output(['rsync','-aHAXnic','--delete','--',str(src)+'/',str(target)+'/']):
        raise RuntimeError(f'Copy verification failed: {src}')
    local=src.with_name('incoming.verified-copy')
    if local.exists():
        raise FileExistsError(local)
    src.rename(local)
    try:
        src.symlink_to(target,target_is_directory=True)
    except BaseException:
        local.rename(src)
        raise
    shutil.rmtree(local)
    print(json.dumps(dict(preserved=str(src),target=str(target),free=shutil.disk_usage(base).free)),flush=True)
print(json.dumps(dict(available_bytes=shutil.disk_usage(base).free,target_bytes=floor)))
if not options.all_closed_scenarios:
    assert shutil.disk_usage(base).free>=floor
