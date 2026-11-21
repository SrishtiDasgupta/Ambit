"""Reproduce the transfer capture failure using only private loopback sockets."""
import errno
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys


FIXTURE = """
import errno, json, os, socket, sys
with open(sys.argv[1] + '/cgroup.procs', 'w') as group:
    group.write(str(os.getpid()))
first, second = socket.socketpair()
fd = first.fileno()
old_cookie = int.from_bytes(first.getsockopt(socket.SOL_SOCKET, 57, 8), sys.byteorder)
first.close()
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as udp:
    assert udp.fileno() == fd
    udp.setblocking(False)
    udp.bind(('127.0.0.1', 0))
    cookie = int.from_bytes(udp.getsockopt(socket.SOL_SOCKET, 57, 8), sys.byteorder)
    assert cookie != old_cookie
    try:
        udp.recvfrom(1)
    except BlockingIOError as error:
        assert error.errno == errno.EAGAIN
    else:
        raise ValueError('expected a nonblocking receive with no data')
    print(json.dumps(dict(pid=os.getpid(), fd=fd, previous_cookie=old_cookie,
                          udp_cookie=cookie, errno=errno.EAGAIN)))
second.close()
"""


def run_case(root, deployment, profile):
    from src.ambit.filesystem_channel_runtime_linux import (
        FilesystemChannelLinuxSystem, FilesystemChannelLinuxSystemConfiguration,
    )
    from src.ambit.network_socket_operation_v03 import NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03
    from src.ambit.network_socket_record_decoder import decode_network_socket_record
    from src.ambit.slurm_observer_capture import collector_commands

    root.mkdir(mode=0o700)
    source = root / 'network-transfer'
    source.mkdir(mode=0o700)
    cgroup = Path('/sys/fs/cgroup') / f'ambit-{deployment}-{root.name}'
    cgroup.mkdir()
    try:
        system = FilesystemChannelLinuxSystem(FilesystemChannelLinuxSystemConfiguration(
            Path(profile['cgroup_probe'])))
        identity = system.platform_identity()
        binding = dict(session_id=deployment, source_host=os.uname().nodename,
                       boot_id=identity.boot_id, producer_instance_id='private-control',
                       target_cgroup_id=system.cgroup_id(cgroup))
        ready, ready_writer = os.pipe()
        child = None
        with (source / 'collector.stderr').open('xb') as errors:
            try:
                argv = collector_commands({**profile, 'capture_cgroup': str(cgroup)},
                                          binding, root, ready_writer)['network-transfer']
                child = subprocess.Popen(argv, pass_fds=(ready_writer,),
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors)
            finally:
                os.close(ready_writer)
            try:
                if not select.select([ready], [], [], 15)[0] or os.read(ready, 1) != b'1':
                    raise ValueError('transfer collector failed before readiness')
                workload = subprocess.run(['/usr/bin/python3.10', '-I', '-S', '-c', FIXTURE, str(cgroup)],
                    check=True, capture_output=True, timeout=15)
                witness = json.loads(workload.stdout)
                try:
                    child.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    child.send_signal(signal.SIGTERM)
                code = child.wait(timeout=10)
            finally:
                os.close(ready)
                if child is not None and child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)
        width = NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03
        raw = (source / 'events.raw').read_bytes()
        if len(raw) % width:
            raise ValueError('transfer control contains a partial record')
        records = [decode_network_socket_record(raw[i:i + width]) for i in range(0, len(raw), width)]
        target = [dict(operation=record.operation.value, errno=record.result_errno,
                    cookie=record.socket_cookie, bytes=record.bytes_transferred,
                    remote_present=record.remote_endpoint is not None)
                  for record in records if record.tgid == witness['pid']
                  and record.socket_cookie == witness['udp_cookie']]
        terminal = json.loads((source / 'terminal.json').read_bytes())
        stderr = (source / 'collector.stderr').read_text()
        return dict(witness=witness, target_records=target, terminal=terminal, returncode=code,
                    rejected_summary=[line for line in stderr.splitlines() if 'rejected record abi=' in line],
                    raw_sha256=hashlib.sha256(raw).hexdigest())
    finally:
        cgroup.rmdir()


if __name__ == '__main__':
    deployment, candidate_id, candidate_pin, old_id, old_pin = sys.argv[1:]
    releases = Path('/opt/ambit/slurm-observer')
    runtime = releases / candidate_id / 'runtime.pyz'
    if (os.uname().nodename != 'white-lion-login' or os.geteuid() != 0
            or hashlib.sha256(runtime.read_bytes()).hexdigest() != candidate_pin):
        raise ValueError('socket diagnostic host or retained runtime disagrees')
    sys.path.insert(0, str(runtime))
    from src.ambit.slurm_observer_release import verify_release

    profiles = {}
    for name, release, pin in (('before', old_id, old_pin), ('after', candidate_id, candidate_pin)):
        value = verify_release(releases / release)
        if value['artifacts']['runtime.pyz'] != pin:
            raise ValueError('privileged fixture release pin changed')
        profiles[name] = value['capture_profile']
    root = Path('/var/lib/ambit/qualification-evidence') / deployment
    root.mkdir(mode=0o700)
    results = {name: run_case(root / name, deployment, profile) for name, profile in profiles.items()}
    before, after = results['before'], results['after']
    def expected(operation, result, witness):
        return dict(operation=operation, errno=result, cookie=witness['udp_cookie'],
                    bytes=None, remote_present=False)

    before_bind = expected('bind', 0, before['witness'])
    after_bind = expected('bind', 0, after['witness'])
    after_receive = expected('receive', errno.EAGAIN, after['witness'])
    verified = (before['terminal']['abi_records_rejected'] == 1 and before['returncode'] != 0
        and len(before['rejected_summary']) == 1 and 'operation=6 transport=17 result_errno=11' in before['rejected_summary'][0]
        and 'remote={family=1,kind=4,port=0,length=0}' in before['rejected_summary'][0]
        and before['target_records'] == [before_bind] and after['returncode'] == 0
        and after['terminal']['disposition'] == 'clean'
        and after['target_records'] == [after_bind, after_receive])
    print(json.dumps(dict(verification=verified, cases=results, jobs_submitted=0), sort_keys=True))
