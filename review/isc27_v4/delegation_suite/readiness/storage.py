"""Allocated blocks of identified trial copies on this host's local filesystem."""
import json
import os
from pathlib import Path
import shutil
import subprocess

root=Path('/var/tmp')
total,used,free=shutil.disk_usage(root)
def usage(p):
    return int(subprocess.check_output(['du','-sx','-B1','--',str(p)]).split()[0])
trials={p.name:usage(p) for p in root.glob('isc-campaign-shell-*') if p.is_dir() and not p.is_symlink()}
spool=Path('/var/lib/ambit')
spools={p.name:usage(p) for p in spool.glob('isc-campaign-shell-*') if p.is_dir() and not p.is_symlink()}
prior={p.name:usage(p.resolve(strict=True)) for p in root.glob('isc-campaign-shell-*') if p.is_symlink() and p.is_dir() and p.resolve().is_relative_to('/nfshome')}
footprints={tag:trials.get(tag,prior.get(tag,0))+spools.get(tag,0) for tag in trials.keys()|spools.keys()|prior.keys()}
categories={'closed_or_live_trial_staging':sum(trials.values())}
for name,p in [('observer',Path('/var/lib/ambit')),('journal',Path('/var/log')),('opt',Path('/opt'))]:
    if p.is_dir() and p.stat().st_dev==root.stat().st_dev: categories[name]=usage(p)
categories['remaining_used_blocks']=used-sum(categories.values())
print(json.dumps(dict(host=os.uname().nodename,capacity=total,used=used,free=free,categories=categories,
                      retained_trial_bytes=trials,archived_staging_bytes=prior,spool_trial_bytes=spools,trial_footprints=footprints,largest_retained_trial_bytes=max(footprints.values(),default=0))))
