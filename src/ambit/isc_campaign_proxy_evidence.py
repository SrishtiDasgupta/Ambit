"""Capture the operator-owned Squid configuration and trial-window log bytes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import time

CONFIG = Path('/etc/slurm/flexcluster-ambit-squid.conf')
ACCESS = Path('/var/log/flexcluster-ambit-proxy/access.log')
SERVICE = 'flexcluster-ambit-proxy.service'
ACCESS_ROW = re.compile(r'^([0-9]+\.[0-9]{3}) ([0-9]+) (\S+) (\S+)/(\d{3}) (\S+) (\S+) (\S+)$')


def access_rows(raw: bytes) -> dict:
    """Keep record references for the site's configured Squid log format."""
    parsed, unparsed = [], []
    for number, line in enumerate(raw.decode(errors='replace').splitlines(), 1):
        match = ACCESS_ROW.fullmatch(line)
        if match is None:
            unparsed.append(number)
            continue
        stamp, port, client, result, code, method, target, upstream = match.groups()
        parsed.append(dict(line=number, realtime=stamp, listener_port=int(port), client=client,
                           result=result, http_status=int(code), method=method, target=target, upstream=upstream))
    return dict(rows=parsed, unparsed_lines=unparsed, trailing_line_complete=not raw or raw.endswith(b'\n'))


def descriptor(path: Path) -> int:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError(f'{path} is not a regular file')
    return fd


def cursor(fd: int, offset: int) -> dict:
    info = os.fstat(fd)
    length = min(offset, 4096)
    tail = os.pread(fd, length, offset - length)
    if info.st_size < offset or len(tail) != length:
        raise ValueError('proxy log truncated while reading its cursor')
    return dict(device=info.st_dev, inode=info.st_ino, offset=offset,
                preceding_bytes_sha256=hashlib.sha256(tail).hexdigest())


def copy_window(fd: int, first: dict, output: Path) -> dict:
    start = first['offset']
    if cursor(fd, start) != first:
        raise ValueError('proxy log was rotated or truncated during the trial')
    end = os.fstat(fd).st_size
    source = os.fdopen(os.dup(fd), 'rb')
    with source, output.open('xb') as sink:
        source.seek(start)
        for offset in range(start, end, 1024 * 1024):
            width = min(end - offset, 1024 * 1024)
            data = source.read(width)
            if len(data) != width:
                raise ValueError('proxy log became shorter during export')
            sink.write(data)
    if cursor(fd, start) != first:
        raise ValueError('proxy log changed at the trial boundary during export')
    return dict(begin=start, end=end, size=end-start, sha256=digest_file(output))


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def observed_service(service_name=SERVICE) -> dict:
    proc = subprocess.run(['/usr/bin/systemctl', 'show', service_name, '--property=ActiveState,MainPID,ExecStart,ExecMainStartTimestampMonotonic'],
                          capture_output=True, timeout=10, text=True, check=False)
    settings = dict(line.split('=', 1) for line in proc.stdout.splitlines() if '=' in line)
    return dict(returncode=proc.returncode, settings=settings)


def export(root: Path, phase: str) -> dict:
    if os.geteuid() != 0:
        raise ValueError('proxy evidence requires the trusted operator')
    host = socket.gethostname()
    login = host.split('.')[0] == 'white-lion-login'
    config = Path('/etc/ambit-campaign-login-squid.conf') if login else CONFIG
    access = Path('/var/log/ambit-campaign-login-proxy/access.log') if login else ACCESS
    service_name = 'ambit-campaign-login-proxy.service' if login else SERVICE
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if phase == 'begin':
        root.mkdir(mode=0o700)
    row = dict(host=host, boot=boot, phase=phase, captured_realtime_ns=time.time_ns(),
               service=observed_service(service_name), issues=[])
    if not login:
        try:
            rules = subprocess.check_output(['/usr/sbin/nft','-s','list','table','inet','ambit_campaign_egress'],timeout=5)
            counted = subprocess.check_output(['/usr/sbin/nft','-a','list','table','inet','ambit_campaign_egress'],text=True,timeout=5)
            match, = re.findall(r'counter packets (\d+) bytes \d+ reject with icmpx (?:type )?admin-prohibited[^\n]*# handle (\d+)',counted)
            row['firewall'] = dict(policy=hashlib.sha256(rules).hexdigest(), packets=int(match[0]),handle=int(match[1]))
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            row['firewall'] = dict(error=str(error))
    try:
        with os.fdopen(descriptor(config), 'rb') as source:
            path = root / (phase + '-squid.conf')
            info = os.fstat(source.fileno())
            with path.open('xb') as sink:
                shutil.copyfileobj(source, sink)
        row['policy_sha256'] = digest_file(path)
        row['policy_inode'] = info.st_ino
        row['policy_mtime_ns'] = info.st_mtime_ns
        service = row['service']['settings']
        if service.get('ActiveState') != 'active' or str(config) not in service.get('ExecStart', ''):
            row['issues'].append('running service and configuration path could not be verified')
    except (OSError, ValueError) as error:
        row['issues'].append(str(error))
    try:
        with os.fdopen(descriptor(access), 'rb') as stream:
            fd = stream.fileno()
            row['log_cursor'] = cursor(fd, os.fstat(fd).st_size)
            if phase == 'end':
                first = json.loads((root / 'begin.json').read_bytes())
                if (first['host'], first['boot']) != (host, boot):
                    raise ValueError('proxy host or boot changed')
                row['access_log'] = copy_window(fd, first['log_cursor'], root / 'access.log')
                row['policy_stable'] = (not first['issues'] and not row['issues']
                    and all(first.get(key) == row.get(key) for key in
                            ('policy_sha256', 'policy_inode', 'policy_mtime_ns', 'service')))
    except (OSError, ValueError, KeyError) as error:
        row['issues'].append(str(error))
    with (root / (phase + '.json')).open('x') as out:
        json.dump(row, out, sort_keys=True, indent=2)
        out.write('\n')
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('phase', choices=('begin', 'end'))
    args = parser.parse_args()
    print(json.dumps(export(args.root, args.phase), sort_keys=True))


if __name__ == '__main__':
    main()
