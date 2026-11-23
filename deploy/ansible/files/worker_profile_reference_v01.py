"""Read the live Apptainer and network-policy configuration relevant to the study."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


IMAGE = Path('/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif')
APPTAINER = Path('/usr/bin/apptainer')


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def command(*args):
    program = shutil.which(args[0])
    if program is None:
        return dict(available=False)
    result = subprocess.run((program, *args[1:]), check=False, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
    return dict(available=True, rc=result.returncode, stdout=result.stdout.strip(), stderr=result.stderr.strip())


def selected_conf(path, names):
    if not path.is_file():
        return dict(path=str(path), present=False)
    lines = [line.strip() for line in path.read_text().splitlines() if not line.lstrip().startswith('#')
             and re.match(names, line.strip(), re.IGNORECASE)]
    return dict(path=str(path), present=True, sha256=digest(path), directives=lines)


def main():
    build = command(str(APPTAINER), 'buildcfg')
    confdirs = [Path('/etc/apptainer'), Path('/usr/local/etc/apptainer')]
    for row in build.get('stdout', '').splitlines():
        if row.startswith('APPTAINER_CONFDIR='):
            confdirs.insert(0, Path(row.split('=', 1)[1]))
    confdirs = list(dict.fromkeys(confdirs))
    names = r'(?:allow setuid|allow user ns|allow net .*?|mount .*?|bind path|user bind control|config (?:passwd|group|resolv_conf)|always use nv)\s*='
    cni = []
    for directory in (*[path / 'network' for path in confdirs], Path('/etc/cni/net.d')):
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            if path.suffix not in ('.conf', '.conflist', '.json') or not path.is_file():
                continue
            config = json.loads(path.read_text())
            cni.append(dict(path=str(path), sha256=digest(path), name=config.get('name'),
                            plugins=[entry.get('type') for entry in config.get('plugins', [config])]))

    nft = command('nft', '-j', 'list', 'ruleset')
    if nft.get('rc') == 0:
        ruleset = json.loads(nft.pop('stdout'))['nftables']
        nft['chains'] = [item['chain'] for item in ruleset if 'chain' in item]
        rules = [item['rule'] for item in ruleset if 'rule' in item]
        nft['rule_count'] = len(rules)
        nft['possible_worker_policy'] = [item for item in rules
            if re.search(r'cgroup|noaa|oisst|egress|proxy', json.dumps(item), re.IGNORECASE)]
    iptables = {}
    for tool in ('iptables-save', 'ip6tables-save'):
        result = command(tool)
        lines = result.pop('stdout', '').splitlines()
        result['base_policies'] = [row for row in lines if row.startswith((':INPUT ', ':FORWARD ', ':OUTPUT '))]
        result['possible_worker_policy'] = [row for row in lines
            if re.search(r'cgroup|noaa|oisst|cni|egress|proxy', row, re.IGNORECASE)]
        iptables[tool] = result
    print(json.dumps(dict(host=os.uname().nodename, kernel=os.uname().release,
        boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
        apptainer=dict(path=str(APPTAINER), sha256=digest(APPTAINER), version=command(str(APPTAINER), '--version'),
            build=build, site=[selected_conf(path / 'apptainer.conf', names) for path in confdirs]),
        image=dict(path=str(IMAGE), sha256=digest(IMAGE), bytes=IMAGE.stat().st_size),
        cni=cni, nft=nft, iptables=iptables, ufw=command('ufw', 'status', 'verbose'),
        named_network_namespaces=command('ip', 'netns', 'list'), bpf_cgroup=command('bpftool', 'cgroup', 'tree'),
        slurm_cgroup=selected_conf(Path('/etc/slurm/cgroup.conf'), r'(?:CgroupPlugin|ConstrainDevices|ConstrainCores)\s*='),
        slurm_host_scope=Path('/sys/fs/cgroup/system.slice/slurmstepd.scope').is_dir()), sort_keys=True))


if __name__ == '__main__':
    main()
