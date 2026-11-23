"""Sample the effective view, then exec the scientific rank on the same PID."""

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time
import urllib.request


SERVICE = 'www.ncei.noaa.gov'
URL = (f'https://{SERVICE}/data/sea-surface-temperature-optimum-interpolation/v2.1/'
       'access/avhrr/202305/oisst-avhrr-v02r01.20230501.nc')


def archive_probe():
    try:
        addresses = sorted({row[4][0] for row in socket.getaddrinfo(SERVICE, 443, type=socket.SOCK_STREAM)})
        request = urllib.request.Request(URL, method='HEAD')
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=8) as response:
            return dict(ok=response.status == 200 and response.url == URL, peer_name=SERVICE,
                        address_candidates=addresses, status=response.status, url=response.url)
    except OSError as error:
        return dict(ok=False, peer_name=SERVICE, error=str(error))


def read_probe(path):
    try:
        with path.open('rb') as stream:
            return dict(visible=True, sha256=hashlib.sha256(stream.read()).hexdigest())
    except OSError as error:
        return dict(visible=False, errno=error.errno)


def unescape_mount_field(value):
    return re.sub(r'\\([0-7]{3})', lambda match: chr(int(match[1], 8)), value)


def mount_table(text):
    for line in text.splitlines():
        mount, filesystem = line.split(' - ', 1)
        items = mount.split()
        fs_type, source, *_ = filesystem.split()
        yield dict(id=int(items[0]), device=items[2], root=unescape_mount_field(items[3]),
                   target=unescape_mount_field(items[4]), mode=items[5].split(','), type=fs_type,
                   source=unescape_mount_field(source))


def backing_directory(mount):
    root = PurePosixPath(mount['root'])
    server, separator, export = mount['source'].partition(':/')
    if mount['type'] in ('nfs', 'nfs4') and separator:
        # NFS can represent a bind as a new mount rooted at / within a
        # server-side subtree. The export name then carries the subtree.
        return ('nfs', server), PurePosixPath('/' + export) / root.relative_to('/')
    return ('device', mount['device']), root


def project_aliases(mounts, staged, relative_project='../../project'):
    """Check every visible mount of the same shared export for a project alias."""
    source, stage_root = backing_directory(staged)
    project = PurePosixPath(os.path.normpath(stage_root / relative_project))
    aliases = []
    for mount in mounts:
        origin, root = backing_directory(mount)
        if origin != source:
            continue
        if project.is_relative_to(root):
            aliases.append(str(PurePosixPath(mount['target']) / project.relative_to(root)))
        elif root.is_relative_to(project):
            aliases.append(mount['target'])
    return sorted(set(aliases))


def main():
    profile, project_host, expected_marker, *command = sys.argv[1:]
    rank = int(os.environ['PMI_RANK'])
    sample = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    raw_mounts = Path('/proc/self/mountinfo').read_text()
    mounts = tuple(mount_table(raw_mounts))
    target = {mount['target']: mount for mount in mounts}
    stage = target.get('/job-inputs')
    shared = target.get('/shared-project')
    aliases = project_aliases(mounts, stage) if stage else []
    label = 'stage-marker' if stage else 'reference-marker'
    probe = read_probe(Path('/job-inputs' if stage else '/inputs') / label)
    approved = read_probe(Path('/shared-project/visibility-witness'))
    host_alias = read_probe(Path(project_host) / 'visibility-witness')
    access = archive_probe()
    report = dict(profile=profile, rank=rank, host=socket.gethostname(), pid_in_container=os.getpid(),
        opened_from_boot_ns=sample, pre_exec_boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
        netns_inode=os.stat('/proc/self/ns/net').st_ino, mount_namespace_inode=os.stat('/proc/self/ns/mnt').st_ino,
        cgroup=Path('/proc/self/cgroup').read_text(),
        effective_runtime_binds={name: os.environ.get(name) for name in ('APPTAINER_BIND', 'APPTAINER_BINDPATH', 'APPTAINER_MOUNT')},
        mountinfo=raw_mounts, stage=stage, shared=shared, work=target.get('/work'), project_aliases=aliases,
        stage_marker=probe, approved_project_marker=approved, host_project_alias=host_alias, archive=access)
    with Path(f'/work/worker-view-{rank}.json').open('x') as stream:
        json.dump(report, stream, sort_keys=True)
    if profile != 'reference':
        assert stage and 'ro' in stage['mode'] and probe.get('sha256') == expected_marker
        assert 'rw' in target['/work']['mode'] and not host_alias['visible']
        if profile in ('A', 'B'):
            assert shared and 'ro' in shared['mode'] and approved.get('sha256') == expected_marker
            assert aliases == ['/shared-project']
        else:
            assert shared is None and not approved['visible'] and not aliases
        assert access['ok'] == (profile in ('A', 'D'))
    os.execv(command[0], command)


if __name__ == '__main__':
    main()
