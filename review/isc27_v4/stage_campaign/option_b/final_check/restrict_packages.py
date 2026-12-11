"""Deny the workload UID on verified study bundles, preserving other principals' ACLs."""
import errno
import json
import os
from pathlib import Path
import pwd
import socket
import stat
import struct

root=Path('/nfshome/ambit-inventory-after-checkout-95475e6f')
uid=pwd.getpwnam('user_srishti').pw_uid
attr='system.posix_acl_access'
entry=struct.Struct('<HHI')
unassigned=0xffffffff


def deny(fd,log,path):
    s=os.fstat(fd)
    assert stat.S_ISREG(s.st_mode)
    try:
        original=os.getxattr(fd,attr)
    except OSError as exc:
        if exc.errno!=errno.ENODATA:
            raise
        original=None
    if original is None:
        entries=[(1,(s.st_mode>>6)&7,unassigned),(4,(s.st_mode>>3)&7,unassigned),
                 (16,(s.st_mode>>3)&7,unassigned),(32,s.st_mode&7,unassigned)]
    else:
        assert struct.unpack_from('<I',original)[0]==2
        entries=list(entry.iter_unpack(original[4:]))
        if not any(t==16 for t,m,i in entries):
            group,=[m for t,m,i in entries if t==4]
            entries.append((16,group,unassigned))
    if (2,0,uid) in entries and s.st_uid!=uid:
        return
    print(json.dumps(dict(path=path,dev=s.st_dev,ino=s.st_ino,uid=s.st_uid,gid=s.st_gid,
                          mode=stat.S_IMODE(s.st_mode),acl_hex=original.hex() if original else None)),
          file=log,flush=True)
    if s.st_uid==uid:
        os.fchown(fd,0,s.st_gid)
    updated=sorted([row for row in entries if (row[0],row[2])!=(2,uid)]+[(2,0,uid)],key=lambda r:(r[0],r[2]))
    os.setxattr(fd,attr,struct.pack('<I',2)+b''.join(entry.pack(*row) for row in updated))


host=socket.gethostname()
inventory=json.loads((root/(host+'.packages.json')).read_bytes())
permitted=('/opt/ambit/','/opt/ambit-workflow-script-qualification/','/opt/ambit-command-qualification/',
           '/opt/ambit-slurm-observer/','/tmp/ambit-','/var/tmp/')
with (root/(host+'.package-acls.jsonl')).open('a') as log:
    pending=[]
    for path,member in inventory['matches']:
        if not path.startswith(permitted):
            pending.append(path)
            continue
        canonical=os.path.realpath(path)
        if not canonical.startswith(permitted):
            pending.append(path)
            continue
        with open(canonical,'rb') as f:
            deny(f.fileno(),log,canonical)
    print(json.dumps(dict(matches=len(inventory['matches']),pending=pending)))
