"""Restrict verified historical study copies while preserving their contents."""
import hashlib
import json
import os
from pathlib import Path
import socket
import stat

root=Path('/nfshome/ambit-account-postarchive-20261211')
matches=json.loads((root/(socket.gethostname()+'.hash-current.json')).read_bytes())
historical=('/opt/ambit-workflow-script-qualification/', '/opt/ambit/workflow-pair/',
            '/nfshome/ambit-worker-profiles-20261121-001/', '/nfshome/ambit-worker-profiles-20261121-002/', '/var/tmp/')
for row in matches:
    path=row['path']
    if not path.startswith(historical):
        continue
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        meta=os.fstat(f.fileno())
        assert meta.st_uid==0 and stat.S_ISREG(meta.st_mode)
        assert hashlib.sha256(f.read()).hexdigest()==row['sha256']
        os.fchmod(f.fileno(),stat.S_IMODE(meta.st_mode) & 0o700)
    print(path)
