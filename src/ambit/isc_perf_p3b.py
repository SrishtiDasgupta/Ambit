"""Resized-pool operating points and verifiable P3b platform receipts."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import zipfile


FOLLOWUP_FAMILIES = ('connect', 'exec', 'open')


def archive_bandwidth(segments: list[dict], elapsed_ns: int) -> dict:
    """Filesystem payload bytes per wall second of publication, including readback."""
    if elapsed_ns <= 0 or any(s['end_ns'] < s['begin_ns'] or s['bytes'] < 0 for s in segments):
        raise ValueError('invalid archive publication interval')
    total = sum(s['bytes'] for s in segments)
    active = 0
    last = 0
    for s in sorted(segments, key=lambda s: s['begin_ns']):
        active += max(0, s['end_ns'] - max(last, s['begin_ns']))
        last = max(last, s['end_ns'])
    return dict(bytes=total, publication_ns=active, end_to_end_ns=elapsed_ns, segments=segments,
                active_publication_bytes_per_second=total*1e9/active if active else None,
                end_to_end_bytes_per_second=total*1e9/elapsed_ns)


def abba(*, include_outside: bool = False) -> list[str]:
    arms = []
    orders = (('default','full'), ('full','default'), ('default','full'))
    if include_outside:
        orders = (('default', 'full', 'default-outside'), ('full', 'default-outside', 'default'),
                  ('default-outside', 'default', 'full'))
    for order in orders:
        for mode in order:
            arms.extend(('off', mode, mode, 'off'))
    return arms


def steal(before: list[int], after: list[int]) -> dict:
    if min(len(before), len(after)) < 8:
        raise ValueError('incomplete /proc/stat samples')
    ticks = [b-a for a,b in zip(before[:8],after[:8])]
    if min(ticks) < 0 or sum(ticks) == 0:
        raise ValueError('invalid /proc/stat deltas')
    percent = 100*ticks[7]/sum(ticks)
    return dict(before=before, after=after, percent=percent, above_five_percent=percent > 5)


def platform_record(guest: dict, cloud: dict) -> dict:
    flavor = cloud['flavor']
    if (cloud['id'] != guest['metadata']['uuid'] or cloud['name'] != guest['host']
            or not re.fullmatch('[a-f0-9]{56}', cloud['hostId'])
            or flavor['vcpus'] != guest['vcpus'] or not flavor['id']):
        raise ValueError('Nova identity or CPU count disagrees with guest')
    return dict(host=guest['host'], server_id=cloud['id'], hostId=cloud['hostId'], flavor=flavor['id'],
                vcpus=guest['vcpus'], cpu_model=guest['cpu_model'], kernel=guest['kernel'])


def operating_point(count: int, mib: int, placement: str, mode: str) -> dict:
    if count not in (8,16) or mib not in (64,128) or placement not in ('shared','reserved') or mode not in ('default','full'):
        raise ValueError('unknown P3b setting')
    return dict(filesystem_ring_capacity_bytes=mib << 20,
                source_selection=None if mode=='full' else 'benchmark-minus-transfer-v1',
                recording_policy=dict(schema_version='ambit.observer-recording-policy/v0.1',
                    cpu_affinity=list(range(count)) if placement=='shared' else [count-1],
                    filesystem_output_mode='native-async-v0.1',filesystem_prefetch_bytes=0))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root: Path, build: Path) -> None:
    receipt = json.loads(Path('review/isc27_v4/stage_p/p3_delivery/receipt.json').read_bytes())
    def pinned(path):
        if not any(isinstance(v,dict) and v.get(str(path)) == digest(path) for v in receipt.values()):
            raise ValueError(f'{path} differs from P3 receipt')
    original = Path('temp/isc-p3-runtime-final.pyz')
    pinned(original)
    runtime = root/'runtime.pyz'
    changes = {f'src/ambit/{module}.py' for module in
               ('filesystem_channel_runtime','observer_capture_storage','slurm_observer_capture')}
    with zipfile.ZipFile(original) as base, zipfile.ZipFile(runtime,'x') as out:
        if not changes <= set(base.namelist()):
            raise ValueError('runtime lacks required modules')
        for record in base.infolist():
            out.writestr(record, Path(record.filename).read_bytes() if record.filename in changes else base.read(record))
    checks = dict(row.split()[::-1] for row in (build/'SHA256SUMS').read_text().splitlines())
    if checks['filesystem_async'] != digest(build/'filesystem_async'):
        raise ValueError('native build mismatch')
    for guest_file in sorted(root.glob('preflight/white-lion-*.nova.json')):
        host = guest_file.name.split('.')[0]
        platform = platform_record(json.loads((root/'preflight'/f'{host}.json').read_bytes()),json.loads(guest_file.read_bytes()))
        old = Path('temp') / (f'obs-stage-isc-p3-r3-full-{host}.json' if host.endswith('login') else f'isc-p3-fleet/{host}.json')
        pinned(old)
        baseline = json.loads(old.read_bytes())
        if 'releases' in baseline:
            baseline = baseline['releases']['full']
        package = dict(platform=platform,base=baseline,runtime=digest(runtime),writer=checks['filesystem_async'])
        (root/f'{host}.json').write_text(json.dumps(package,sort_keys=True))


def install(work: Path, recipe: dict, *, accepted_shared: bool = False) -> dict:
    platform, base = recipe['platform'],recipe['base']
    if (platform['host'] != os.uname().nodename or platform['kernel'] != os.uname().release
            or sorted(os.sched_getaffinity(0)) != list(range(platform['vcpus']))):
        raise ValueError('platform changed since inventory')
    if digest(work/'runtime.pyz') != recipe['runtime'] or digest(work/'filesystem_collector') != recipe['writer']:
        raise ValueError('staging inputs disagree with package')
    sys.path.insert(0,str(work/'runtime.pyz'))
    from src.ambit.slurm_observer_release import ARTIFACTS, _BASE, _file, build_release, stage_release, verify_release
    prior = _BASE/base['release_id']
    if verify_release(prior) != base:
        raise ValueError('installed P3 differs from reviewed release')
    for name in set(ARTIFACTS)-{'runtime.pyz','filesystem_collector'}:
        with (work/name).open('xb') as f:
            f.write(_file(prior/name,0,read=True))
        (work/name).chmod(0o444)
    pins = dict(base['artifacts'],filesystem_collector=recipe['writer'], **{'runtime.pyz':recipe['runtime']})
    original = base['capture_profile']
    settings = dict(storage_policy=original['storage'], maximum_seconds=original['maximum_seconds'],
                    filesystem_capture_cgroup=original['filesystem_capture_cgroup'],
                    unix_socket_path_context=original.get('unix_socket_path_context',False))
    releases = {}
    for ring in ((128,) if accepted_shared else (64,128)):
        for placement in (('shared',) if accepted_shared else ('shared','reserved')):
            for mode in ('default','full'):
                options = dict(settings, **operating_point(platform['vcpus'],ring,placement,mode))
                want = build_release(pins,**options)
                if accepted_shared:
                    accepted = recipe['accepted']
                    prior_profile = verify_release(_BASE/accepted['releases'][f'{ring}-{placement}-{mode}'])
                    if (build_release(accepted['artifacts'],**options) != prior_profile or
                            dict(accepted['artifacts'],filesystem_collector=recipe['writer']) != pins or
                            accepted['platform']!=platform):
                        raise ValueError('candidate differs from the accepted release beyond the writer')
                path = _BASE/want['release_id']
                actual = verify_release(path) if path.exists() else stage_release(work,_BASE,pins,**options)
                if actual != want:
                    raise ValueError('staging verification failed')
                releases[f'{ring}-{placement}-{mode}'] = want['release_id']
    return dict(platform=platform, artifacts=pins, releases=releases, predecessor=base['release_id'])


if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        print(json.dumps(install(Path(sys.argv[2]),json.loads(Path(sys.argv[3]).read_bytes()),
                                 accepted_shared=sys.argv[1]=='install-e')))


ISOLATED_CHANNELS = ("process", "success", "filesystem", "network-connect", "network-dns")
ISOLATION_FAMILIES = ("pipe", "local", "tcp", "open", "exec")


def isolation_blocks() -> list[tuple[str, tuple[str, ...]]]:
    """Rotate the five one-channel comparisons through four complete rounds."""
    return [(channel, ("off", channel, channel, "off"))
            for offset in range(4)
            for channel in ISOLATED_CHANNELS[offset:] + ISOLATED_CHANNELS[:offset]]
