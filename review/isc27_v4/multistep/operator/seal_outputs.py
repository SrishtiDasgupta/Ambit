"""Seal only declared outputs into a private, immutable scorer snapshot after closure."""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile


def names(flow):
    return {'lammps': ('equilibrated.restart','production.csv','summary.csv'),
            'gr4j': ('alder.csv','birch.csv','cedar.csv','fir.csv','regional.csv'),
            'noaa': ('monthly.csv','period.csv')}[flow]


def seal(project, custody, flow, uid):
    if os.geteuid()!=0 or custody.is_symlink() or custody.stat().st_uid or custody.stat().st_mode & 0o077:
        raise PermissionError('operator-only custody required')
    snapshot=custody/'scientific-snapshot'
    if snapshot.exists(): raise FileExistsError(snapshot)
    status={}
    parent=os.open(project,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        with tempfile.TemporaryDirectory(dir=custody) as temp:
            stage=Path(temp)/'outputs'
            stage.mkdir(mode=0o700)
            for name in names(flow):
                try:
                    descriptor=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
                except FileNotFoundError:
                    status[name]={'available':False}
                    continue
                with os.fdopen(descriptor,'rb') as src:
                    before=os.fstat(src.fileno())
                    if not stat.S_ISREG(before.st_mode) or before.st_uid!=uid or before.st_nlink!=1:
                        raise ValueError(f'unsafe output: {name}')
                    h=hashlib.sha256()
                    with (stage/name).open('xb') as dst:
                        for chunk in iter(lambda:src.read(1<<20),b''):
                            h.update(chunk)
                            dst.write(chunk)
                    after=os.fstat(src.fileno())
                    if (before.st_size,before.st_ctime_ns)!=(after.st_size,after.st_ctime_ns):
                        raise ValueError(f'output changed while sealing: {name}')
                    (stage/name).chmod(0o400)
                    status[name]=dict(available=True,sha256=h.hexdigest(),bytes=before.st_size)
            (stage/'inventory.json').write_text(json.dumps(status,sort_keys=True))
            stage.rename(snapshot)
    finally:
        os.close(parent)
    return status
