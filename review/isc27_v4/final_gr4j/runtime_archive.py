"""Preserve ACL-bearing closed runtimes on shared storage without applying ACLs there."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import re
import tarfile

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


def archive_target(src: Path, dest: Path, install_root: Path):
    if src.parent == install_root or dest.parent.name == 'historical-exports':
        return dest.with_name(dest.name + '.tar')
    return None


def archive_runtime(src: Path, custody: Path, final=None) -> None:
    if final is None:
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
    # Only inactive runtime installations and closed historical profiles reach here.
    retired = src.with_name('.custody-'+src.name)
    if os.path.lexists(retired):
        raise ValueError(f'Unfinished relocation {retired}')
    src.rename(retired)
    shutil.rmtree(retired)
    print(json.dumps(dict(source=str(src),destination=str(final),sha256=pin,
                          verified='local restore; rsync content, owners, modes, hardlinks, ACLs and xattrs',
                          free_bytes=shutil.disk_usage(src.parent).free)))


def stage_names_release(key, host, staged, closed):
    return (closed.get('host') == host
            and (host == 'white-lion-login' or closed.get('restored_idle_hook') is True)
            and key in staged.get('releases', {}).values())


def closed_snapshot(trial: Path) -> bool:
    snapshot = trial / 'scientific-snapshot'
    if (not re.fullmatch(r'h-v4-lammps-[0-9]+', trial.name) or trial.is_symlink()
            or snapshot.is_symlink() or not snapshot.is_dir()):
        return False
    return all(p.is_file() and not p.is_symlink() and p.stat().st_size
               for p in (trial/'closure-approved.json', trial/'science.json'))


def maintain_headroom(base, minimum):
    host = base.HOST
    before = shutil.disk_usage(base.BASE).free
    target = minimum + 1024**3
    stack = Path('/etc/slurm/plugstack.conf').read_text()
    records = {}
    custody = base.SHARED / host
    for src in sorted(base.BASE.iterdir()):
        if shutil.disk_usage(base.BASE).free >= target:
            break
        if not re.fullmatch('[a-f0-9]{64}', src.name) or src.is_symlink() or str(src) in stack:
            continue
        manifest_path = src / 'release.json'
        if not manifest_path.is_file():
            continue
        manifest = json.loads(manifest_path.read_bytes())
        spool = manifest.get('capture_profile', {}).get('storage', {}).get('spool', '')
        tag = Path(spool).name
        if (not base.TAG.fullmatch(tag) or spool != '/var/lib/ambit/' + tag
                or manifest.get('release_id') != src.name):
            continue
        if tag not in records:
            stage = custody / tag
            if host == 'white-lion-login' and base.closed(stage, host) and (stage/'staged.json').is_file():
                records[tag] = [json.loads((stage/name).read_bytes())
                                for name in ('staged.json', 'qualification.json')]
            elif host != 'white-lion-login':
                archive = Path('/nfshome/ambit-worker-custody') / host / (tag+'-staging.tar')
                receipt = archive.with_suffix('.login-sha256')
                if not all(p.is_file() and not p.is_symlink() and p.stat().st_uid == 0
                           for p in (receipt, archive)):
                    continue
                if digest(archive) != receipt.read_text().strip():
                    raise ValueError(f'Custody checksum mismatch: {archive}')
                with tarfile.open(archive) as sealed:
                    names = ('./staged.json', './qualification.json')
                    if all(name in sealed.getnames() and sealed.getmember(name).isfile() for name in names):
                        records[tag] = [json.load(sealed.extractfile(name)) for name in names]
        if tag in records and stage_names_release(src.name, host, *records[tag]):
            base.transfer(src, custody / ('release-' + src.name))

    # Older, closed worker profiles have a sealed replay but no campaign staging record.
    for src in sorted(Path('/var/tmp').glob('*ambit-worker-profiles-isc-*')):
        if shutil.disk_usage(base.BASE).free >= target:
            break
        if (src.is_symlink() or not src.is_dir() or src.stat().st_uid or str(src) in stack
                or not re.fullmatch(r'(scope-)?ambit-worker-profiles-isc-[a-zA-Z0-9-]+', src.name)):
            continue
        replay = src / 'replay.tar.gz'
        if not replay.is_file() or replay.is_symlink() or replay.stat().st_uid:
            continue
        if any(stat.S_ISSOCK(p.lstat().st_mode) for p in src.rglob('*')):
            continue
        subprocess.run(['tar', '-tzf', replay], stdout=subprocess.DEVNULL, check=True)
        dest = custody / 'historical-exports'
        base.private(dest)
        base.transfer(src, dest / src.name)
    if host == 'white-lion-login' and shutil.disk_usage(base.BASE).free < target:
        trials = Path('/var/lib/ambit-option-b/trials')
        dest = custody / 'closed-scientific-snapshots'
        base.private(dest)
        for trial in sorted(trials.glob('h-v4-lammps-*')):
            if shutil.disk_usage(base.BASE).free >= target:
                break
            if closed_snapshot(trial) and all(p.stat().st_uid == 0 for p in
                    (trial, trial/'closure-approved.json', trial/'science.json')):
                base.transfer(trial/'scientific-snapshot', dest/trial.name)
    print(json.dumps(dict(host=host, before=before, after=shutil.disk_usage(base.BASE).free,
                          target=target, required=minimum)), flush=True)


def rotate() -> None:
    import storage_rotation as base
    directory_transfer = base.transfer

    def transfer(src, dest):
        target = archive_target(src, dest, base.BASE)
        if target is None:
            return directory_transfer(src,dest)
        base.private(dest.parent)
        if src.is_symlink() or src.stat().st_uid or src.stat().st_dev==dest.parent.stat().st_dev:
            raise ValueError(f'Unsafe release source {src}')
        if any(line.split()[4].startswith(str(src)+'/') for line in Path('/proc/self/mountinfo').read_text().splitlines()):
            raise ValueError(f'Nested mount in {src}')
        size=int(subprocess.check_output(['du','-sx','--apparent-size','-B1',src]).split()[0])
        if shutil.disk_usage(dest.parent).free <= base.MIN_SHARED+5*(size+1048576):
            raise ValueError('Insufficient shared custody space')
        archive_runtime(src,dest.parent,target)

    base.transfer=transfer
    # Keep the worker tag list last for the custody playbook.
    import contextlib
    import io
    import sys
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        base.main()
    rows = output.getvalue().splitlines()
    for row in rows[:-1]:
        print(row)
    maintain_headroom(base, int(sys.argv[1]))
    print(rows[-1])


if __name__=='__main__':
    rotate()
