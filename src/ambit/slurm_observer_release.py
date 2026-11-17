"""Stage a pinned observer bundle without activating hooks or starting capture.

The release identity includes Python bytes, every native producer pair and fixed
operating bounds. Build provenance alone is not an artifact identity. A manifest
is written last; an interrupted directory is never an admitted release.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from .slurm_observer_capture import PROFILE, _ROLES, _file, decode_capture_profile
from .slurm_observer_deployment import optional_stack
from .slurm_observer_service import _canonical, _directory


ARTIFACTS = (*_ROLES, 'observer.so', 'runtime.pyz')
_BASE = Path('/opt/ambit/slurm-observer')
_BOUNDS = dict(maximum_seconds=7200, maximum_output_bytes=268435456,
               readiness_timeout_seconds=30, stop_timeout_seconds=30)
_SCHEMA = 'ambit.slurm-observer-release/v0.1'


def _mode(role: str) -> int:
    return 0o444 if role.endswith('_bpf') or role == 'observer.so' else 0o555


def build_release(pins: dict[str, str]) -> dict:
    """Produce the closed installation recipe; it contains no workflow selectors."""
    if (not isinstance(pins, dict) or set(pins) != set(ARTIFACTS)
            or any(not isinstance(pin, str) or re.fullmatch('[0-9a-f]{64}', pin) is None
                   for pin in pins.values())):
        raise ValueError('observer release requires every exact artifact role and pin')
    recipe = dict(schema_version=_SCHEMA, artifacts=dict(pins), bounds=_BOUNDS,
                  cluster_name='white-lion', capture_cgroup='/sys/fs/cgroup', dns_server_port=53)
    release_id = hashlib.sha256(_canonical(recipe)).hexdigest()
    root = _BASE / release_id
    profile = dict(schema_version=PROFILE, **_BOUNDS, cluster_name='white-lion',
                   capture_cgroup='/sys/fs/cgroup', dns_server_port=53)
    for role in _ROLES:
        profile[role] = str(root / role)
        profile[role + '_sha256'] = pins[role]
    decode_capture_profile(_canonical(profile))
    return dict(schema_version=_SCHEMA, release_id=release_id, artifacts=dict(pins),
                capture_profile=profile, plugstack=optional_stack(root / 'observer.so').decode(),
                activation='disabled', scientific_measurement=False)


def _files(release: dict) -> dict[str, bytes]:
    return {'capture-profile.json': _canonical(release['capture_profile']),
            'plugstack.conf.candidate': release['plugstack'].encode(),
            'release.json': _canonical(release)}


def stage_release(incoming: Path, parent: Path, pins: dict[str, str], *,
                  trusted_uid: int = 0) -> dict:
    """Copy protected verified incoming files to a fresh directory, manifest last.

    No service, Slurm, workload or live configuration handle is accepted. Errors
    leave any partial destination in place for inspection, never reuse it.
    """
    release = build_release(pins)
    payloads = {}
    for role in ARTIFACTS:
        payload = _file(incoming / role, trusted_uid, read=True)
        if hashlib.sha256(payload).hexdigest() != pins[role]:
            raise ValueError('incoming observer artifact pin disagrees: ' + role)
        payloads[role] = payload
    descriptor = _directory(parent, trusted_uid)
    child = -1
    try:
        os.mkdir(release['release_id'], 0o755, dir_fd=descriptor)
        child = os.open(release['release_id'], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=descriptor)
        for name, payload in {**payloads, **_files(release)}.items():
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=child)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(payload)
                stream.flush()
                os.fchmod(stream.fileno(), _mode(name) if name in ARTIFACTS else 0o444)
                os.fsync(stream.fileno())
        os.fsync(child)
        os.fsync(descriptor)
    finally:
        if child >= 0:
            os.close(child)
        os.close(descriptor)
    return verify_release(parent / release['release_id'], trusted_uid=trusted_uid)


def verify_release(root: Path, *, trusted_uid: int = 0) -> dict:
    """Recompute the recipe and compare each actual byte, without changing files."""
    manifest = _file(root / 'release.json', trusted_uid, maximum=65536, read=True)
    value = json.loads(manifest)
    release = build_release(value['artifacts'])
    if manifest != _canonical(release) or root.name != release['release_id']:
        raise ValueError('observer release identity disagrees')
    files = _files(release)
    descriptor = _directory(root, trusted_uid)
    try:
        if set(os.listdir(descriptor)) != set(ARTIFACTS) | set(files):
            raise ValueError('observer release file inventory disagrees')
        for name in (*ARTIFACTS, *files):
            info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            expected_mode = _mode(name) if name in ARTIFACTS else 0o444
            if stat.S_IMODE(info.st_mode) != expected_mode:
                raise ValueError('observer release file mode disagrees')
            payload = _file(root / name, trusted_uid, read=True)
            if ((name in files and payload != files[name]) or
                    (name in ARTIFACTS and hashlib.sha256(payload).hexdigest() != release['artifacts'][name])):
                raise ValueError('observer release file bytes disagree: ' + name)
    finally:
        os.close(descriptor)
    return release


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-slurm-observer-release')
    parser.add_argument('--incoming', required=True, type=Path)
    parser.add_argument('--pins', required=True, type=Path)
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        parser.error('root administrator required')
    pins = json.loads(_file(args.pins, 0, maximum=65536, read=True))
    result = stage_release(args.incoming, _BASE, pins)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
