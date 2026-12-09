"""Read-only platform and collector inventory before E3 qualification."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import urllib.request

HOSTS = ('white-lion-login', *(f'white-lion-node{i}' for i in range(1, 10)))
ROOT = Path('/opt/ambit/slurm-observer')
UNITS = ('apt-daily.timer', 'apt-daily-upgrade.timer', 'unattended-upgrades.service',
         'apt-daily.service', 'apt-daily-upgrade.service')


def command(*args: str) -> dict:
    out = subprocess.run(args, text=True, capture_output=True, timeout=30)
    return dict(rc=out.returncode, stdout=out.stdout, stderr=out.stderr)


def digest(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def storage(path: str) -> dict:
    if not Path(path).is_dir():
        return dict(path=path, exists=False)
    state = os.statvfs(path)
    return dict(path=path, exists=True, free_bytes=state.f_bavail * state.f_frsize)


def bundles(host: str, pins: dict) -> dict:
    pinned = pins['native_artifacts_by_canary_host'].get(host, pins['native_artifacts_by_canary_host']['white-lion-node1'])
    inspected = []
    for directory in sorted(ROOT.iterdir()) if ROOT.is_dir() else ():
        manifest = directory / 'release.json'
        if not manifest.is_file():
            continue
        data = json.loads(manifest.read_bytes())
        declared = data.get('artifacts') or {}
        if declared != pinned:
            continue
        actual = {name: digest(directory / name) if (directory / name).is_file() else None for name in pinned}
        inspected.append(dict(path=str(directory), hashes=actual, matches=actual == pinned,
                              source_selection=(data.get('capture_profile') or {}).get('source_selection')))
    return dict(expected=pinned, active_stack=command('/bin/cat', '/etc/slurm/plugstack.conf'), candidates=inspected)


def collect(pins: dict) -> dict:
    host = socket.gethostname()
    if host not in HOSTS or os.geteuid() != 0:
        raise ValueError('unexpected E3 platform inventory identity')
    kernel = os.uname().release
    bpftool = shutil.which('bpftool') or next((str(path) for path in (
        Path('/usr/lib/linux-tools') / kernel / 'bpftool',
        Path('/usr/lib') / ('linux-tools-' + kernel.removesuffix('-generic')) / 'bpftool',
    ) if path.is_file()), None)
    bpf = {kind: command(bpftool, '-j', kind, 'show') for kind in ('prog', 'map', 'link')} if bpftool else {}
    with urllib.request.urlopen('http://169.254.169.254/openstack/latest/meta_data.json', timeout=5) as response:
        instance = json.load(response)['uuid']
    slurm = Path('/etc/slurm/slurm.conf')
    return dict(host=host, kernel=kernel, boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                btf_sha256=digest(Path('/sys/kernel/btf/vmlinux')), vcpus=len(os.sched_getaffinity(0)), server_id=instance,
                slurm_conf_sha256=digest(slurm), prolog_flags=[line.strip() for line in slurm.read_text().splitlines()
                    if line.lstrip().startswith('PrologFlags')],
                packages=command('/usr/bin/dpkg-query', '-W', '-f=${db:Status-Abbrev}\t${binary:Package}\t${Version}\n'),
                updates={unit: command('/usr/bin/systemctl', 'show', '-p', 'ActiveState', '-p', 'UnitFileState', unit)
                         for unit in UNITS},
                storage=[storage(path) for path in ('/var/lib/ambit', '/var/tmp', '/nfshome')],
                processes=command('/bin/ps', '-eo', 'pid,ppid,uid,comm'), bpf=bpf,
                releases=bundles(host, pins), jobs=command('/usr/bin/squeue', '--noheader', '-o', '%i %j %T %N')
                if host == 'white-lion-login' else None)


if __name__ == '__main__':
    print(json.dumps(collect(json.load(sys.stdin)), sort_keys=True))
