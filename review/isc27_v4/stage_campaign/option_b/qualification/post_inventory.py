"""Enumerate as root, check file access using the real workload UID (Linux)."""
import json
import os
import pwd
from pathlib import Path
import socket
import stat
import sys

def main():
    user = pwd.getpwnam('user_srishti')
    os.initgroups(user.pw_name, user.pw_gid)
    os.setresgid(user.pw_gid, 0, 0)
    os.setresuid(user.pw_uid, 0, 0)
    assert os.getuid() == user.pw_uid and os.geteuid() == 0
    assert not os.access('/etc/shadow', os.R_OK)
    errors = []
    count = 0
    skipped = 0
    def error(err):
        if not (err.filename.startswith(('/proc/', '/sys/')) and err.errno in (2,3,13)):
            errors.append((err.filename,err.errno))
    mounts = []
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        fields = line.split()
        if fields[4] == '/cvmfs' or fields[4].startswith('/cvmfs/'):
            mounts.append(line)
    assert any(line.split()[4] == '/cvmfs' and ' - autofs ' in line for line in mounts)
    volatile_errors = []
    def walk():
        pending = ['/']
        while pending:
            directory = pending.pop()
            if directory == '/cvmfs':
                continue
            os.seteuid(user.pw_uid if directory == '/shared' or directory.startswith('/shared/') else 0)
            try:
                try:
                    names = os.listdir(directory)
                except PermissionError:
                    os.seteuid(user.pw_uid)
                    try:
                        names = os.listdir(directory)
                    finally:
                        os.seteuid(0)
            except OSError as err:
                if directory.startswith('/proc/') and err.errno == 22:
                    volatile_errors.append([directory, err.errno])
                else:
                    error(err)
                continue
            dirs, files = [], []
            for name in names:
                path = os.path.join(directory, name)
                (dirs if os.path.isdir(path) and not os.path.islink(path) else files).append(name)
            yield directory, dirs, files
            pending.extend(os.path.join(directory, d) for d in dirs)
    for directory, dirs, files in walk():
        if directory == '/cvmfs':
            dirs.clear()
            continue
        for name in dirs + files:
            path = os.path.join(directory,name)
            if os.access(path, os.R_OK):
                try:
                    info = os.stat(path)
                except PermissionError:
                    os.seteuid(user.pw_uid)
                    try:
                        info = os.stat(path)
                    finally:
                        os.seteuid(0)
                except OSError as err:
                    error(err)
                    continue
                print(json.dumps([path, info.st_uid, info.st_mode, info.st_dev, info.st_ino,
                                  os.access(path,os.W_OK)], separators=(',',':')))
                count += 1
        searchable = [d for d in dirs if os.access(os.path.join(directory,d),os.X_OK)]
        skipped += len(dirs)-len(searchable)
        dirs[:] = searchable
    os.seteuid(0)
    print(json.dumps(dict(host=socket.gethostname(),uid=os.getuid(),groups=os.getgroups(),
                          external_catalog_mounts=mounts,namespace=os.readlink('/proc/self/ns/mnt'),rows=count,
                          unsearchable_directories=skipped,volatile_proc_errors=volatile_errors,errors=errors)), file=sys.stderr)
    return bool(errors)

if __name__ == '__main__':
    sys.exit(main())
