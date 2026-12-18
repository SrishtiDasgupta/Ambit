"""Preserve ACL-bearing closed runtimes on shared storage without applying ACLs there."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile

TAR_METADATA = ['--acls', '--xattrs', '--xattrs-include=*', '--numeric-owner']


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as data:
        for chunk in iter(lambda: data.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def write_archive(src: Path, path: Path) -> str:
    h = hashlib.sha256()
    with path.open('wb') as out, subprocess.Popen(
            ['tar', *TAR_METADATA, '--one-file-system', '-cf', '-', '-C', src, '.'],
            stdout=subprocess.PIPE) as proc:
        for chunk in iter(lambda: proc.stdout.read(1 << 20), b''):
            h.update(chunk)
            out.write(chunk)
        if proc.wait():
            raise ValueError(f'Cannot archive {src}')
        out.flush()
        os.fsync(out.fileno())
    return h.hexdigest()


def verify_restore(src: Path, path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix='.restore-', dir=src.parent) as restored:
        subprocess.run(['tar', *TAR_METADATA, '--same-owner','--same-permissions',
                        '-xf',path,'-C',restored],check=True)
        differences = subprocess.check_output(['rsync','-aHAXxnic','--delete','--',
                                               str(src)+'/',restored+'/'])
        if differences:
            raise ValueError(f'Restored files or ACLs differ at {src}: {differences!r}')


def archive_runtime(src: Path, custody: Path) -> None:
    final = custody/('release-'+src.name+'.tar')
    fd, pending_name = tempfile.mkstemp(prefix='.runtime-', dir=custody)
    os.close(fd)
    pending = Path(pending_name)
    try:
        if os.path.lexists(final):
            info = final.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode & 0o077:
                raise ValueError(f'Unsafe previous archive {final}')
            pin = digest(final)
            verify_restore(src, final)
        else:
            pin = write_archive(src,pending)
            if digest(pending)!=pin:
                raise ValueError(f'Archive checksum mismatch: {pending}')
            verify_restore(src,pending)
            os.link(pending, final)
        dirfd = os.open(custody, os.O_DIRECTORY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    finally:
        pending.unlink()
    # Only inactive, trial-specific releases reach this point. Sealed evidence and
    # spools continue through their existing directory-preserving transfer.
    retired = src.with_name('.custody-'+src.name)
    if os.path.lexists(retired):
        raise ValueError(f'Unfinished relocation {retired}')
    src.rename(retired)
    shutil.rmtree(retired)
    print(json.dumps(dict(source=str(src),destination=str(final),sha256=pin,
                          verified='local restore; rsync content, owners, modes, hardlinks, ACLs and xattrs',
                          free_bytes=shutil.disk_usage(src.parent).free)))


def rotate() -> None:
    import storage_rotation as base
    directory_transfer = base.transfer

    def transfer(src, dest):
        if src.parent != base.BASE:
            return directory_transfer(src,dest)
        base.private(dest.parent)
        if src.is_symlink() or src.stat().st_uid or src.stat().st_dev==dest.parent.stat().st_dev:
            raise ValueError(f'Unsafe release source {src}')
        if any(line.split()[4].startswith(str(src)+'/') for line in Path('/proc/self/mountinfo').read_text().splitlines()):
            raise ValueError(f'Nested mount in {src}')
        size=int(subprocess.check_output(['du','-sx','--apparent-size','-B1',src]).split()[0])
        if shutil.disk_usage(dest.parent).free <= base.MIN_SHARED+5*(size+1048576):
            raise ValueError('Insufficient shared custody space')
        archive_runtime(src,dest.parent)

    base.transfer=transfer
    base.main()


if __name__=='__main__':
    rotate()
