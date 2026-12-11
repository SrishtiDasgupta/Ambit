"""Restrict positively identified historical files. Preserve prior mode and ownership."""
from pathlib import Path
import json
import os
import socket
import stat

root=Path('/nfshome/ambit-inventory-after-checkout-95475e6f')
host=socket.gethostname()
matches=json.loads((root/(host+'.summary.json')).read_bytes())['matches']
approved=('/opt/ambit-workflow-script-qualification/', '/opt/ambit/workflow-pair/',
          '/var/lib/ambit-controller-qualification-work/', '/var/tmp/isc-', '/var/tmp/ambit-',
          '/tmp/ambit-', '/tmp/isc-', '/nfshome/ambit-campaign-site-probe.')
pending=[]
with (root/(host+'.changes.jsonl')).open('a') as log:
    for name,identity in matches:
        p=Path(name)
        if not name.startswith(approved) or '.so' in p.suffixes or p.suffix=='.sif':
            pending.append(name)
            continue
        if not p.exists():
            continue
        if p.is_symlink() or p.resolve()!=p:
            pending.append(name)
            continue
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            s=os.fstat(fd)
            if not stat.S_ISREG(s.st_mode):
                pending.append(name)
                continue
            if (s.st_uid,s.st_gid)==(0,0) and s.st_mode & 0o077==0:
                continue
            print(json.dumps(dict(path=name,uid=s.st_uid,gid=s.st_gid,mode=stat.S_IMODE(s.st_mode),
                                  dev=s.st_dev,ino=s.st_ino)),file=log,flush=True)
            os.fchown(fd,0,0)
            os.fchmod(fd,stat.S_IMODE(s.st_mode)&0o700)
        finally:
            os.close(fd)
print(json.dumps(dict(host=host,examined=len(matches),outside_reviewed_locations=pending)))
