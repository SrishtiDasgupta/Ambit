"""Copy pinned passive replay and SPANK files into a private transport archive."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tarfile


def replay_directory(replay: str, suffix: str) -> str:
    if suffix not in ('', '-r2'):
        raise ValueError('unknown archive replay suffix')
    return replay + suffix


def bundle(label: str, host: str, runtime: Path, runtime_pin: str,
           replay_pin: str, notice_pin: str, *, workflow: str = 'noaa', replay_suffix: str = '') -> dict:
    if os.uname().nodename != host or hashlib.sha256(runtime.read_bytes()).hexdigest() != runtime_pin:
        raise ValueError('archive host or runtime pin disagrees')
    sys.path.insert(0, str(runtime))
    from src.ambit.observer_capture_replay import _manifest_members
    from src.ambit.observer_reconstructed_audit import _VerifiedPayloads
    from src.ambit.observer_storage_io import open_regular

    if workflow == 'worker-profiles':
        if not re.fullmatch(r'worker-profiles-[a-z0-9-]{1,20}', label):
            raise ValueError('invalid worker profile evidence label')
        name = label
    elif workflow == 'noaa':
        name = f'oisst-{label}'
    else:
        raise ValueError('unsupported fixed qualification export')
    session = f'obs-live-{name}'
    replay = f'obs-replay-{name}'
    parent = Path('/var/lib/ambit/observer-sessions')
    destination = Path('/var/lib/ambit/qualification-evidence') / f'{workflow}-export-{label}'
    sources = ((replay, replay_directory(replay, replay_suffix), replay_pin),
               (f'{session}/notices', f'{session}/notices', notice_pin))
    os.mkdir(destination, 0o700)
    path = destination / f'{host}.tar.gz'
    with path.open('xb') as output, tarfile.open(fileobj=output, mode='w:gz', compresslevel=3) as archive:
        for prefix, directory, pin in sources:
            root = parent / directory
            pins = _manifest_members(root, pin, 0)
            payloads = _VerifiedPayloads(root, pins, 0)
            for name in ('SHA256SUMS', *sorted(pins)):
                if name != 'SHA256SUMS':
                    payloads._read(name, materialize=False)
                fd = open_regular(root / name, 0)
                with os.fdopen(fd, 'rb') as stream:
                    info = tarfile.TarInfo(f'{prefix}/{name}')
                    info.mode = 0o400
                    info.size = os.fstat(stream.fileno()).st_size
                    archive.addfile(info, stream)
            if _manifest_members(root, pin, 0) != pins:
                raise ValueError('sealed source changed during export')
    path.chmod(0o400)
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return dict(host=host, path=str(path), bytes=path.stat().st_size, sha256=digest.hexdigest(),
                replay_manifest_sha256=replay_pin, notices_manifest_sha256=notice_pin)


if __name__ == '__main__':
    label, host, runtime, runtime_pin, replay_pin, notice_pin, *workflow = sys.argv[1:]
    print(json.dumps(bundle(label, host, Path(runtime), runtime_pin, replay_pin, notice_pin,
                            workflow=workflow[0] if workflow else 'noaa',
                            replay_suffix=workflow[1] if len(workflow) > 1 else ''), sort_keys=True))
