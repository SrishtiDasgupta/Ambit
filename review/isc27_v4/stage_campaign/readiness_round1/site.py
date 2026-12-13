"""Verify site invariants before publishing a project to the workload UID."""
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def command(*args):
    return subprocess.check_output(args,text=True).strip()

def check(profile):
    host=socket.gethostname()
    files=dict(profile['common'])
    files.update(profile['login'] if host=='white-lion-login' else profile['worker'])
    for name,pin in files.items():
        p=Path(name)
        if p.stat().st_uid or p.stat().st_mode & 0o022 or digest(p)!=pin:
            raise ValueError(f'Site digest or ownership mismatch: {p}')
    if fixed := profile.get("fixed_observer"):
        import os
        info = Path(fixed["path"]).stat()
        if [os.major(info.st_dev), os.minor(info.st_dev), info.st_ino] != fixed["objects"][host]:
            raise ValueError("Fixed observer object differs on " + host)
    if host=='white-lion-login':
        scope = int(Path('/proc/sys/kernel/yama/ptrace_scope').read_text())
        if scope < profile['minimum_login_ptrace_scope']:
            raise ValueError(f'Login ptrace_scope below profile minimum: {scope}')
        cap=Path('/sys/fs/cgroup/user.slice/user-39200065.slice')
        for path,expected in profile['slice'].items():
            if (cap/path).read_text().strip()!=expected:
                raise ValueError(path)
        root=Path('/nfshome/ambit-operator-95475e6f')
        for path,expected in json.loads((root/'reader-freeze.json').read_bytes())['sources'].items():
            if digest(root/path)!=expected:
                raise ValueError(path)
        config = command('scontrol','show','config').splitlines()
        flags, = [line.partition('=')[2].strip() for line in config
                  if line.partition('=')[0].strip() == 'AccountingStoreFlags']
        if sorted(flags.lower().split(',')) != profile['accounting_store_flags']:
            raise ValueError(f'Slurm AccountingStoreFlags mismatch: {flags}')
        part=command('scontrol','show','partition','ambit','-o').split()
        if not set(profile['partition']).issubset(part) or command('squeue','-h','-p','ambit'):
            raise ValueError('Campaign placement or queue differs')
    return dict(host=host,verified=files)

if __name__=='__main__':
    print(json.dumps(check(json.loads(Path(sys.argv[1]).read_bytes())),sort_keys=True))
