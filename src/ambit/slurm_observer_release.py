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

from .observed_cgroup_scope import decode_scope, notice_job_filter, scope_path
from .slurm_observer_capture import (PROFILE, CONTINUOUS_PROFILE, _ROLES, _file, capture_channels,
                                     decode_capture_profile, filesystem_ring_capacity)
from .slurm_observer_deployment import optional_stack
from .slurm_observer_service import _canonical, _directory


ARTIFACTS = (*_ROLES, 'observer.so', 'runtime.pyz')
_BASE = Path('/opt/ambit/slurm-observer')
_BOUNDS = dict(maximum_seconds=7200, maximum_output_bytes=268435456,
               readiness_timeout_seconds=30, stop_timeout_seconds=30)
_SCHEMA = 'ambit.slurm-observer-release/v0.1'
_CONTINUOUS_SCHEMA = 'ambit.slurm-observer-release/v0.2'


def _mode(role: str) -> int:
    return 0o444 if role.endswith('_bpf') or role == 'observer.so' else 0o555


def build_release(pins: dict[str, str], *, storage_policy: dict | None = None,
                  filesystem_ring_capacity_bytes: int | None = None,
                  recording_policy: dict | None = None, maximum_seconds: int = 7200,
                  unix_socket_path_context: bool = False, filesystem_capture_cgroup: str | None = None,
                  source_selection: str | None = None, observed_cgroup: dict | None = None,
                  nfs_handle_mount: str | None = None) -> dict:
    """Produce the closed installation recipe; it contains no workflow selectors."""
    if (not isinstance(pins, dict) or set(pins) != set(ARTIFACTS)
            or any(not isinstance(pin, str) or re.fullmatch('[0-9a-f]{64}', pin) is None
                   for pin in pins.values())):
        raise ValueError('observer release requires every exact artifact role and pin')
    bounds = dict(_BOUNDS)
    if type(maximum_seconds) is not int or not 1 <= maximum_seconds <= 86400:
        raise ValueError('observer recording duration is invalid')
    bounds['maximum_seconds'] = maximum_seconds
    schema = _SCHEMA
    if type(unix_socket_path_context) is not bool or (unix_socket_path_context and storage_policy is None):
        raise ValueError('Unix socket path context requires continuous storage')
    if recording_policy is not None:
        if storage_policy is None:
            raise ValueError('recording policy requires continuous storage')
        from .observer_capture_storage import decode_recording_policy
        recording_policy = decode_recording_policy(recording_policy)
    if filesystem_ring_capacity_bytes is not None:
        if storage_policy is None:
            raise ValueError('filesystem ring selection requires continuous storage')
        filesystem_ring_capacity(dict(schema_version=CONTINUOUS_PROFILE,
            filesystem_ring_capacity_bytes=filesystem_ring_capacity_bytes))
    if storage_policy is not None:
        from .observer_capture_storage import decode_storage_policy
        storage_policy = decode_storage_policy(storage_policy)
        bounds.pop('maximum_output_bytes')
        schema = _CONTINUOUS_SCHEMA
    recipe = dict(schema_version=schema, artifacts=dict(pins), bounds=bounds,
                  cluster_name='white-lion', capture_cgroup='/sys/fs/cgroup', dns_server_port=53)
    if nfs_handle_mount is not None:
        if storage_policy is None:
            raise ValueError('NFS handle capture requires continuous storage')
        recipe['nfs-open-handles-v1'] = nfs_handle_mount
    if storage_policy is not None:
        recipe['storage'] = storage_policy
    if filesystem_ring_capacity_bytes is not None:
        recipe['filesystem_ring_capacity_bytes'] = filesystem_ring_capacity_bytes
    if recording_policy is not None:
        recipe['recording_policy'] = recording_policy
    if unix_socket_path_context:
        recipe['unix_socket_path_context'] = True
    if filesystem_capture_cgroup is not None:
        if storage_policy is None:
            raise ValueError('filesystem capture cgroup requires continuous storage')
        recipe['filesystem_capture_cgroup'] = filesystem_capture_cgroup
    if source_selection is not None:
        if storage_policy is None:
            raise ValueError('observer source selection requires continuous storage')
        capture_channels(dict(schema_version=CONTINUOUS_PROFILE, source_selection=source_selection))
        recipe['source_selection'] = source_selection
    if observed_cgroup is not None:
        if storage_policy is None or filesystem_capture_cgroup is not None:
            raise ValueError('observed cgroup applies to every continuous source')
        observed_cgroup = decode_scope(observed_cgroup)
        recipe.update(observed_cgroup=observed_cgroup, capture_cgroup=scope_path(observed_cgroup))
    release_id = hashlib.sha256(_canonical(recipe)).hexdigest()
    root = _BASE / release_id
    profile = dict(schema_version=CONTINUOUS_PROFILE if storage_policy is not None else PROFILE,
                   **bounds, cluster_name='white-lion',
                   capture_cgroup='/sys/fs/cgroup', dns_server_port=53)
    if nfs_handle_mount is not None:
        profile['nfs-open-handles-v1'] = nfs_handle_mount
    if storage_policy is not None:
        profile['storage'] = storage_policy
    if filesystem_ring_capacity_bytes is not None:
        profile['filesystem_ring_capacity_bytes'] = filesystem_ring_capacity_bytes
    if recording_policy is not None:
        profile['recording_policy'] = recording_policy
    if unix_socket_path_context:
        profile['unix_socket_path_context'] = True
    if filesystem_capture_cgroup is not None:
        profile['filesystem_capture_cgroup'] = filesystem_capture_cgroup
    if source_selection is not None:
        profile['source_selection'] = source_selection
    if observed_cgroup is not None:
        profile.update(observed_cgroup=observed_cgroup,capture_cgroup=recipe['capture_cgroup'])
    for role in _ROLES:
        profile[role] = str(root / role)
        profile[role + '_sha256'] = pins[role]
    decode_capture_profile(_canonical(profile))
    return dict(schema_version=schema, release_id=release_id, artifacts=dict(pins),
                capture_profile=profile, plugstack=optional_stack(
                    root / 'observer.so', observed_job_id=notice_job_filter(observed_cgroup)).decode(),
                activation='disabled', scientific_measurement=False)


def _files(release: dict) -> dict[str, bytes]:
    return {'capture-profile.json': _canonical(release['capture_profile']),
            'plugstack.conf.candidate': release['plugstack'].encode(),
            'release.json': _canonical(release)}


def stage_release(incoming: Path, parent: Path, pins: dict[str, str], *,
                  trusted_uid: int = 0, storage_policy: dict | None = None,
                  filesystem_ring_capacity_bytes: int | None = None,
                  recording_policy: dict | None = None, maximum_seconds: int = 7200,
                  unix_socket_path_context: bool = False, filesystem_capture_cgroup: str | None = None,
                  source_selection: str | None = None, observed_cgroup: dict | None = None,
                  nfs_handle_mount: str | None = None) -> dict:
    """Copy protected verified incoming files to a fresh directory, manifest last.

    No service, Slurm, workload or live configuration handle is accepted. Errors
    leave any partial destination in place for inspection, never reuse it.
    """
    release = build_release(pins, storage_policy=storage_policy,
        filesystem_ring_capacity_bytes=filesystem_ring_capacity_bytes, recording_policy=recording_policy,
        maximum_seconds=maximum_seconds, unix_socket_path_context=unix_socket_path_context,
        filesystem_capture_cgroup=filesystem_capture_cgroup, source_selection=source_selection,
        observed_cgroup=observed_cgroup, nfs_handle_mount=nfs_handle_mount)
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
    if value.get('schema_version') not in (_SCHEMA, _CONTINUOUS_SCHEMA):
        raise ValueError('unsupported observer release identity schema')
    policy = None
    if value['schema_version'] == _CONTINUOUS_SCHEMA:
        policy = value.get('capture_profile', {}).get('storage')
        if not isinstance(policy, dict):
            raise ValueError('continuous release identity requires storage policy')
    release = build_release(value['artifacts'], storage_policy=policy,
        filesystem_ring_capacity_bytes=value.get('capture_profile', {}).get('filesystem_ring_capacity_bytes'),
        recording_policy=value.get('capture_profile', {}).get('recording_policy'),
        unix_socket_path_context=value.get('capture_profile', {}).get('unix_socket_path_context', False),
        filesystem_capture_cgroup=value.get('capture_profile', {}).get('filesystem_capture_cgroup'),
        source_selection=value.get('capture_profile', {}).get('source_selection'),
        maximum_seconds=value.get('capture_profile', {}).get('maximum_seconds', 7200),
        observed_cgroup=value.get('capture_profile', {}).get('observed_cgroup'),
        nfs_handle_mount=value.get('capture_profile', {}).get('nfs-open-handles-v1'))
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
    parser.add_argument('--storage-policy', type=Path)
    parser.add_argument('--storage-policy-sha256')
    parser.add_argument('--filesystem-ring-capacity-bytes', type=int)
    parser.add_argument('--recording-policy', type=Path)
    parser.add_argument('--recording-policy-sha256')
    parser.add_argument('--maximum-seconds', type=int, default=7200)
    parser.add_argument('--unix-socket-path-context', action='store_true')
    parser.add_argument('--nfs-handle-mount')
    parser.add_argument('--filesystem-capture-cgroup')
    parser.add_argument('--source-selection')
    parser.add_argument('--observed-cgroup', type=Path)
    parser.add_argument('--observed-cgroup-sha256')
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        parser.error('root administrator required')
    if bool(args.storage_policy) != bool(args.storage_policy_sha256):
        parser.error('storage policy requires its exact byte pin')
    if bool(args.recording_policy) != bool(args.recording_policy_sha256):
        parser.error('recording policy requires its exact byte pin')
    if args.recording_policy is not None and args.storage_policy is None:
        parser.error('recording policy requires continuous storage')
    if args.filesystem_ring_capacity_bytes is not None and args.storage_policy is None:
        parser.error('filesystem ring selection requires continuous storage')
    pins = json.loads(_file(args.pins, 0, maximum=65536, read=True))
    storage_policy = None
    if args.storage_policy is not None:
        raw = _file(args.storage_policy, 0, maximum=65536, read=True)
        if hashlib.sha256(raw).hexdigest() != args.storage_policy_sha256:
            raise ValueError('storage policy pin disagrees')
        storage_policy = json.loads(raw)
        if not isinstance(storage_policy, dict):
            raise ValueError('storage policy object required')
    recording_policy = None
    if args.recording_policy is not None:
        raw = _file(args.recording_policy, 0, maximum=65536, read=True)
        if hashlib.sha256(raw).hexdigest() != args.recording_policy_sha256:
            raise ValueError('recording policy pin disagrees')
        recording_policy = json.loads(raw)
    if bool(args.observed_cgroup)!=bool(args.observed_cgroup_sha256):
        parser.error('observed cgroup requires its exact byte pin')
    observed_cgroup = None
    if args.observed_cgroup is not None:
        raw = _file(args.observed_cgroup, 0, maximum=65536, read=True)
        if hashlib.sha256(raw).hexdigest()!=args.observed_cgroup_sha256:
            raise ValueError('observed cgroup binding pin differs')
        observed_cgroup = decode_scope(json.loads(raw))
    result = stage_release(args.incoming, _BASE, pins, storage_policy=storage_policy,
        filesystem_ring_capacity_bytes=args.filesystem_ring_capacity_bytes, recording_policy=recording_policy,
        maximum_seconds=args.maximum_seconds, unix_socket_path_context=args.unix_socket_path_context,
        filesystem_capture_cgroup=args.filesystem_capture_cgroup, source_selection=args.source_selection,
        observed_cgroup=observed_cgroup, nfs_handle_mount=args.nfs_handle_mount)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
