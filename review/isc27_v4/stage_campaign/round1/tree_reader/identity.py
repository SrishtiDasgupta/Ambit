"""Measure posttrial identities on the worker that mounts each declared input."""
import hashlib
import json
import os
from pathlib import Path
import socket
import time

rows = []
for slot, name in [('h-v4-lammps-01','trajectory.in'),('h-v4-gr4j-01','current.dly')]:
    project = Path('/nfshome/ambit-projects')/slot/'project/inputs'/name
    archived = Path('/nfshome/ambit-readiness-closed-projects')/slot/'project/inputs'/name
    paths = [(project, project if project.exists() else archived)]
    if slot == 'h-v4-gr4j-01':
        local=Path('/var/lib/gr4j/forcing/current.dly')
        paths.append((local,local))
    for declared, path in paths:
        fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NOATIME)
        with os.fdopen(fd,'rb') as f:
            st = os.fstat(fd)
            mount_id = int(next(line.split()[1] for line in Path(f'/proc/self/fdinfo/{fd}').read_text().splitlines() if line.startswith('mnt_id:')))
            mount, = [l for l in Path('/proc/self/mountinfo').read_text().splitlines() if l.split()[0]==str(mount_id)]
            fst = mount.split(' - ')[1].split()[0]
            rows.append(dict(slot=slot,host=socket.gethostname().split('.')[0],boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                         path=str(declared), inspected_path=str(path), mount_id=mount_id,
                         mount_namespace=os.stat('/proc/self/ns/mnt').st_ino,filesystem=fst,device_major=os.major(st.st_dev),
                         device_minor=os.minor(st.st_dev),inode=st.st_ino,mtime_ns=st.st_mtime_ns,observed_ns=time.time_ns(),
                         sha256=hashlib.sha256(f.read()).hexdigest(), storage_class='shared' if fst in ('nfs','nfs4') else
                         'node-local' if declared==Path('/var/lib/gr4j/forcing/current.dly') and fst in ('ext4','xfs') else 'unknown'))
print(json.dumps(rows))
