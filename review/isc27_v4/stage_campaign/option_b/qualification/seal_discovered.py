"""Restrict verified historical trial exports in /var/tmp while preserving contents."""
import json
import os
from pathlib import Path
import socket
import stat

r=Path('/nfshome/ambit-account-postarchive-20261211') / (socket.gethostname()+'.review.json')
data=json.loads(r.read_bytes())
archive=Path('/var/tmp/ambit-historical-private-20261211')
archive.mkdir(mode=0o700,exist_ok=True)
s=archive.lstat()
assert stat.S_ISDIR(s.st_mode) and s.st_uid==0 and s.st_mode & 0o077==0
for name,item in data['locations'].items():
    p=Path(name)
    if p.parent!=Path('/var/tmp') or not p.name.startswith(('isc-','ambit-worker-profiles-','arm-b208-','pilot-')):
        continue
    if not Path(item['example']).is_relative_to(p) or not p.is_dir() or p.is_symlink(): continue
    if p.stat().st_uid==0:
        p.chmod(0o700)
    else:
        dest=archive/p.name
        if dest.exists() or dest.is_symlink(): raise FileExistsError(dest)
        p.rename(dest)
    print(p)
