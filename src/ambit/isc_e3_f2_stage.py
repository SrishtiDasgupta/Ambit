"""Verify or stage the frozen F2 worker artifacts and replay a fixed E1 witness."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys

BASE = Path('/opt/ambit/slurm-observer')
WORKERS = {f'white-lion-node{i}' for i in range(6, 10)}


def encoded(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(action: str, root: Path, witness: Path, expected: dict) -> dict:
    sys.path.insert(0, str(root / 'runtime.pyz'))
    from src.ambit.slurm_observer_release import ARTIFACTS, build_release, stage_release, verify_release
    from src.ambit.storage.json_trusted_successful_exec import (
        decode_successful_exec_with_stdout, encode_trusted_successful_exec_stream,
    )

    host = socket.gethostname()
    if (action == 'source' and host != 'white-lion-node5' or action == 'install' and host not in WORKERS
            or action not in {'source', 'install'} or set(expected) != set(ARTIFACTS)):
        raise ValueError('unexpected F2 deployment context')
    actual = {name: digest((root / name).read_bytes()) for name in ARTIFACTS}
    if actual != expected:
        raise ValueError('artifact hashes differ from the frozen F2 worker release')
    payload = witness.read_bytes()
    decoded = decode_successful_exec_with_stdout(payload)
    replay = encode_trusted_successful_exec_stream(decoded)
    if replay != payload:
        raise ValueError('retained E1 witness failed its exact round trip')
    dependencies = {}
    for name in (*[role for role in ARTIFACTS if role.endswith('_collector')], 'cgroup_probe', 'observer.so'):
        result = subprocess.run(['/usr/bin/ldd', str(root / name)], capture_output=True, text=True, check=True)
        dependencies[name] = sorted({line.strip().split()[0] for line in result.stdout.splitlines() if line.strip()})
        if 'not found' in result.stdout or any('libpython' in entry for entry in dependencies[name]):
            raise ValueError(f'{name} has a missing native dependency or links against Python')
    source = json.loads((root / 'release.json').read_bytes())
    profile = source['capture_profile']
    if source['artifacts'] != expected or profile['source_selection'] != 'benchmark-minus-transfer-v1':
        raise ValueError('source is not the measured F2 DEFAULT profile')
    if action == 'source':
        release = verify_release(root)
    else:
        storage = dict(profile['storage'], spool=f'/var/lib/ambit/ambit-e3-f2-{host}',
                       archive=f'/nfshome/ambit-e3-f2-{host}')
        options = dict(storage_policy=storage, filesystem_ring_capacity_bytes=profile['filesystem_ring_capacity_bytes'],
                       recording_policy=profile['recording_policy'], maximum_seconds=profile['maximum_seconds'],
                       unix_socket_path_context=profile.get('unix_socket_path_context', False),
                       source_selection=profile['source_selection'])
        destination = BASE / build_release(expected, **options)['release_id']
        release = verify_release(destination) if destination.exists() else stage_release(root, BASE, expected, **options)
    return dict(host=host, release_id=release['release_id'], artifact_hashes=release['artifacts'],
                verified=True, python=sys.version.split()[0], python_executable=sys.executable,
                e1_replay_sha256=digest(replay), e1_replay_records=len(decoded),
                release_recipe_probe_sha256=digest(encoded(build_release(expected))), native_dependencies=dependencies,
                source_manifest_sha256=digest((root / 'release.json').read_bytes()))


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), json.load(sys.stdin)), sort_keys=True))
