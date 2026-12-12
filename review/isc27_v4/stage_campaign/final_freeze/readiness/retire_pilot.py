"""Preserve the last public pilot project with a single same-filesystem rename."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess

slot = 'h-v4-lammps-04'
public = Path('/nfshome/ambit-projects')
archive = Path('/nfshome/ambit-readiness-closed-projects')
old, new = public / slot, archive / slot
if subprocess.check_output(['squeue', '-h', '-u', 'user_srishti']).strip():
    raise RuntimeError('Workload jobs active')
for parent in (public, archive):
    parent.mkdir(exist_ok=True, mode=0o700)
    st = parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid or (parent == archive and st.st_mode & 0o077):
        raise PermissionError(parent)

def snapshot(root):
    entries = []
    for path in [root, *sorted(root.rglob('*'))]:
        st = path.lstat()
        if stat.S_ISREG(st.st_mode):
            h = hashlib.sha256()
            with path.open('rb') as f:
                for block in iter(lambda: f.read(1048576), b''):
                    h.update(block)
            content = h.hexdigest()
        elif stat.S_ISLNK(st.st_mode):
            content = os.readlink(path)
        elif stat.S_ISDIR(st.st_mode):
            content = ''
        else:
            raise ValueError(f'Unexpected file type at {path}')
        entries.append([str(path.relative_to(root)), st.st_dev, st.st_ino, st.st_mode,
                        st.st_uid, st.st_gid, st.st_mtime_ns, content])
    return dict(count=len(entries), digest=hashlib.sha256(json.dumps(entries).encode()).hexdigest())

if not old.exists() or new.exists() or old.is_symlink() or old.stat().st_dev != archive.stat().st_dev:
    raise RuntimeError('Pilot archive state differs from expected')
before = snapshot(old)
old.rename(new)
after = snapshot(new)
assert before == after and not old.exists()
user_access = subprocess.run(['/usr/sbin/runuser', '-u', 'user_srishti', '--', 'test', '-r', str(new/'project/README.md')]).returncode
assert user_access == 1
print(json.dumps(dict(old=str(old), archived=str(new), before=before, after=after, workload_read_allowed=False)))
