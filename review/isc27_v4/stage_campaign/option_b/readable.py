"""List statically enumerable readable paths in the current workload mount namespace.

Run as root, redirect stdout to operator storage. Check each enumerated path as
the workload UID, including children of searchable but non-listable directories.
Never read file contents or open a device, pipe or socket.
"""
import json
import os
from pathlib import Path
import pwd
import socket
import stat
import sys


def main() -> None:
    user = pwd.getpwnam('user_srishti')
    if os.getuid() != 0:
        raise PermissionError('Namespace inventory requires root enumeration')
    rd, wr = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(wr)
        os.initgroups(user.pw_name, user.pw_gid)
        os.setgid(user.pw_gid)
        os.setuid(user.pw_uid)
        with os.fdopen(rd) as names:
            for line in names:
                path = json.loads(line)
                if os.access(path, os.R_OK):
                    try:
                        info = os.stat(path)
                    except OSError as err:
                        print(json.dumps(dict(path=path, error=err.errno)))
                        continue
                    print(json.dumps(dict(path=path, mode=oct(info.st_mode), uid=info.st_uid,
                                          device=info.st_dev, inode=info.st_ino,
                                          writable=os.access(path, os.W_OK))))
        sys.stdout.flush()
        os._exit(0)
    os.close(rd)
    errors = []
    def error(err):
        errors.append((err.filename,err.errno))
    with os.fdopen(wr,'w') as stream:
        for directory, dirs, files in os.walk('/', followlinks=False, onerror=error):
            for name in [*dirs,*files]:
                print(json.dumps(os.path.join(directory,name)),file=stream)
    _,status = os.waitpid(pid,0)
    print(json.dumps(dict(host=socket.gethostname(), namespace=os.readlink('/proc/self/ns/mnt'),
                          enumeration_errors=errors, worker_status=status)),file=sys.stderr)
    if status or any(not p.startswith(('/proc/', '/sys/')) for p,_ in errors):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
