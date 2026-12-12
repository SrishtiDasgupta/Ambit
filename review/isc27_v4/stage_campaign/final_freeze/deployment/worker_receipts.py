"""Enroll the receipt callbacks in the worker's existing site client profile."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

mode, = sys.argv[1:]
if mode not in ('install', 'verify'):
    raise ValueError(mode)
site = Path('/opt/ambit/launcher-receipt-q1')
for name, digest in [('launcher_receipt.so','b8daab808e0e99d07943830de40354f1ff2ebe02bcf968c3df7a7b264112d5dc'),
                     ('cli_filter_ambit_receipt.so','20905596960211ad92e4a303a39f87234c6d91b1733b76870f0fee408a221bc4')]:
    p=site/name
    if p.is_symlink() or p.stat().st_uid or p.stat().st_mode & 0o022 or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
        raise ValueError(name)
updates=[]
for name, pin, suffix in [
        ('flexcluster-ambit.plugstack.conf','172974f3b0cce5b73583e1fd44c76b0d03f4563637b763121ecaba5b56e5deec',
         b'\noptional /opt/ambit/launcher-receipt-q1/launcher_receipt.so\n'),
        ('flexcluster-ambit-slurm.conf','5372d6abb3f105b4cb7fdee031c622df92357fc6cc911fab269e4f8c4eea4dee',
         b'\nPluginDir=/opt/ambit/launcher-receipt-q1:/usr/lib/x86_64-linux-gnu/slurm\nCliFilterPlugins=cli_filter/ambit_receipt\n')]:
    p=Path('/etc/slurm')/name
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid or st.st_gid or stat.S_IMODE(st.st_mode)!=0o644:
        raise PermissionError(p)
    raw=p.read_bytes()
    base=raw.removesuffix(suffix)
    if hashlib.sha256(base).hexdigest()!=pin:
        raise ValueError('Worker site profile changed: '+name)
    if mode=='verify' and raw!=base+suffix:
        raise ValueError('Missing worker receipt enrollment: '+name)
    updates.append((p,raw,base,base+suffix))
backup = Path('/var/lib/ambit-final-freeze/worker-client-backup')
for p,raw,base,new in updates:
    if mode=='install':
        backup.mkdir(mode=0o700,exist_ok=True)
        dst=backup/p.name
        if not dst.exists():
            with dst.open('xb') as f:
                f.write(base)
        if dst.read_bytes()!=base:
            raise ValueError('Unexpected saved site profile')
        if raw!=new:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                f.write(new)
                f.flush()
                os.fchmod(f.fileno(),0o644)
                os.fsync(f.fileno())
            os.replace(f.name,p)
    print(json.dumps(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),changed=raw!=new)))
