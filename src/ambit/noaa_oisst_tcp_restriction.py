"""Run the fixed NOAA staged worker with kernel-enforced IP stream restrictions."""

from __future__ import annotations

import argparse
import ctypes
import errno
import ipaddress
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys


_POLICY = 'ambit.noaa-worker-no-ip-stream/v1'
_ALLOW_POLICY = 'ambit.noaa-worker-tcp-allowed/v1'
_IP_FAMILIES = (socket.AF_INET, socket.AF_INET6)
_SOCKET_TYPE_MASK = 0xF
_SCMP_ACT_ALLOW = 0x7FFF0000
_SCMP_ACT_ERRNO = 0x00050000
_SCMP_CMP_EQ = 4
_SCMP_CMP_MASKED_EQ = 7
_DENIALS = {name: errno.EPERM for name in ('ipv4_stream', 'ipv6_stream', 'noaa_https')}


class _ArgumentComparison(ctypes.Structure):
    _fields_ = [('arg', ctypes.c_uint), ('op', ctypes.c_int),
                ('datum_a', ctypes.c_uint64), ('datum_b', ctypes.c_uint64)]


def _status() -> dict[str, int]:
    fields = {'Seccomp', 'Seccomp_filters', 'NoNewPrivs'}
    status = {}
    for line in Path('/proc/self/status').read_text().splitlines():
        name, _, value = line.partition(':')
        if name in fields:
            status[name] = int(value)
    if status.keys() != fields:
        raise RuntimeError('kernel process status lacks seccomp proof')
    return status


def _inherited_ip_stream_sockets() -> int:
    result = 0
    for path in Path('/proc/self/fd').iterdir():
        try:
            target = os.readlink(path)
        except FileNotFoundError:
            continue
        if target.startswith('socket:['):
            with socket.socket(fileno=os.dup(int(path.name))) as inherited:
                if inherited.family in _IP_FAMILIES and inherited.type & _SOCKET_TYPE_MASK == socket.SOCK_STREAM:
                    result += 1
    return result


def _load_filter() -> None:
    library = ctypes.CDLL('libseccomp.so.2')
    library.seccomp_init.argtypes = [ctypes.c_uint32]
    library.seccomp_init.restype = ctypes.c_void_p
    library.seccomp_release.argtypes = [ctypes.c_void_p]
    library.seccomp_release.restype = None
    library.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    library.seccomp_syscall_resolve_name.restype = ctypes.c_int
    library.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                               ctypes.c_uint, ctypes.POINTER(_ArgumentComparison)]
    library.seccomp_rule_add_array.restype = ctypes.c_int
    library.seccomp_load.argtypes = [ctypes.c_void_p]
    library.seccomp_load.restype = ctypes.c_int

    syscall = library.seccomp_syscall_resolve_name(b'socket')
    if syscall < 0:
        raise RuntimeError('libseccomp cannot resolve the native socket syscall')
    context = library.seccomp_init(_SCMP_ACT_ALLOW)
    if not context:
        raise RuntimeError('could not initialize the seccomp filter')
    try:
        for family in _IP_FAMILIES:
            checks = (_ArgumentComparison * 2)(
                _ArgumentComparison(0, _SCMP_CMP_EQ, family, 0),
                _ArgumentComparison(1, _SCMP_CMP_MASKED_EQ, _SOCKET_TYPE_MASK, socket.SOCK_STREAM),
            )
            rc = library.seccomp_rule_add_array(context, _SCMP_ACT_ERRNO | errno.EPERM, syscall, len(checks), checks)
            if rc != 0:
                raise OSError(-rc, 'could not add the IP stream socket rule')
        rc = library.seccomp_load(context)
        if rc != 0:
            raise OSError(-rc, 'could not install the worker seccomp filter')
    finally:
        library.seccomp_release(context)


def verify_in_worker(probe_ipv4: str) -> dict:
    """Install the filter in this worker and verify the actual kernel outcome."""
    address = str(ipaddress.IPv4Address(probe_ipv4))
    if sys.platform != 'linux' or len(list(Path('/proc/self/task').iterdir())) != 1:
        raise RuntimeError('the restriction requires a single-threaded Linux worker at startup')
    inherited = _inherited_ip_stream_sockets()
    if inherited:
        raise RuntimeError('worker inherited an IP stream socket')
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM):
        pass
    before = _status()
    _load_filter()
    after = _status()
    if after['Seccomp'] != 2 or after['NoNewPrivs'] != 1 or after['Seccomp_filters'] != before['Seccomp_filters'] + 1:
        raise RuntimeError('kernel status did not confirm an added seccomp filter')
    denials = {}
    for name, family in zip(('ipv4_stream', 'ipv6_stream'), _IP_FAMILIES):
        try:
            with socket.socket(family, socket.SOCK_STREAM):
                raise RuntimeError(f'{name} opened after restriction')
        except OSError as error:
            denials[name] = error.errno
    try:
        with socket.create_connection((address, 443), timeout=2):
            raise RuntimeError('the archived NOAA address was reachable after restriction')
    except OSError as error:
        denials['noaa_https'] = error.errno
    if denials != _DENIALS:
        raise RuntimeError(f'worker denial controls returned unexpected results: {denials}')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM):
        pass
    return {'policy': _POLICY, 'before': before, 'after': after,
            'inherited_ip_stream_sockets': inherited, 'probe_ipv4': address,
            'denials': denials, 'local_unix_stream_available': True}


def validate_allowed_tcp(policy: dict, probe_ipv4: str) -> None:
    if (policy['policy'] != _ALLOW_POLICY or policy['before'] != policy['after']
            or policy['inherited_ip_stream_sockets'] != 0 or policy['probe_ipv4'] != probe_ipv4
            or policy['local_unix_stream_available'] is not True
            or policy['tcp_checks'] != dict.fromkeys(_DENIALS, 0)):
        raise ValueError('allowed-worker TCP checks did not pass')


def check_allowed_tcp(probe_ipv4: str) -> dict:
    address = str(ipaddress.IPv4Address(probe_ipv4))
    before = _status()
    inherited = _inherited_ip_stream_sockets()
    checks = {}
    for name, family in zip(('ipv4_stream', 'ipv6_stream'), _IP_FAMILIES):
        try:
            with socket.socket(family, socket.SOCK_STREAM):
                checks[name] = 0
        except OSError as error:
            checks[name] = error.errno
    try:
        with socket.create_connection((address, 443), timeout=3):
            checks['noaa_https'] = 0
    except OSError as error:
        checks['noaa_https'] = error.errno
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM):
        pass
    return dict(policy=_ALLOW_POLICY, before=before, after=_status(), inherited_ip_stream_sockets=inherited,
                probe_ipv4=address, tcp_checks=checks, local_unix_stream_available=True)


def validate_worker_policy(policy: dict, worker: dict, probe_ipv4: str, profile: str = 'deny') -> None:
    for name in ('rank', 'job_id', 'step_id'):
        if policy[name] != worker[name]:
            raise ValueError('policy receipt does not identify the scientific worker')
    for name in ('host', 'boot_id', 'pid', 'start_ticks'):
        if policy['worker'][name] != worker['process_begin'][name]:
            raise ValueError('kernel restriction and scientific worker identities differ')
    if policy['worker']['observed_boottime_ns'] >= worker['process_begin']['observed_boottime_ns']:
        raise ValueError('kernel policy proof must precede the scientific worker')
    if profile == 'allow':
        validate_allowed_tcp(policy, probe_ipv4)
        return
    if profile != 'deny' or policy.get('policy', _POLICY) != _POLICY:
        raise ValueError('unexpected worker policy')
    before, after = policy['before'], policy['after']
    if (after['Seccomp'] != 2 or after['NoNewPrivs'] != 1
            or after['Seccomp_filters'] != before['Seccomp_filters'] + 1
            or policy['inherited_ip_stream_sockets'] != 0):
        raise ValueError('worker kernel policy was not proved')
    if (policy['denials'] != _DENIALS or policy['probe_ipv4'] != probe_ipv4
            or policy['local_unix_stream_available'] is not True):
        raise ValueError('worker denial controls did not pass')


def run_worker(retained: Path, output: Path, probe_ipv4: str) -> None:
    policy = verify_in_worker(probe_ipv4)
    workload = runpy.run_path(str(retained / 'workflow.py'))
    witness = workload['process_witness']()
    if not witness:
        raise RuntimeError('cannot bind filter to this Linux worker')
    rank, ranks = int(os.environ['SLURM_PROCID']), int(os.environ['SLURM_NTASKS'])
    policy.update(worker=witness, rank=rank, job_id=os.environ['SLURM_JOB_ID'], step_id=os.environ['SLURM_STEP_ID'])
    workload['write_json'](output / f'policy-{rank}.json', policy)
    workload['worker'](retained / 'frozen/manifest.json', output, 'staged', rank, ranks, staged=retained / 'inputs')


def launch_worker(retained: Path, output: Path, probe_ipv4: str) -> int:
    """Keep Slurm's inherited descriptors in the rank launcher."""
    return _run_child(['worker', str(retained), str(output), probe_ipv4])


def _run_child(arguments: list[str]) -> int:
    child = subprocess.run(
        [sys.executable, '-I', str(Path(__file__).resolve()), *arguments],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True,
    )
    if child.stdout:
        sys.stdout.buffer.write(child.stdout)
    if child.stderr:
        sys.stderr.buffer.write(child.stderr)
    return child.returncode if child.returncode >= 0 else 128 - child.returncode


def study_worker(action: str, retained: Path, output: Path, probe_ipv4: str, profile: str, route: str) -> int:
    workload = runpy.run_path(str(output.parents[2] / 'workflow.py'))
    env = os.environ
    rank, ranks = int(env['SLURM_PROCID']), int(env['SLURM_NTASKS'])
    identity = dict(rank=rank, job_id=env['SLURM_JOB_ID'], step_id=env['SLURM_STEP_ID'])
    witness = workload['process_witness']
    write = workload['write_json']
    if action == 'profile-launch':
        write(output / f'launch-{rank}.json', {**identity, 'launcher': witness(), 'profile': profile, 'route': route})
        return _run_child(['profile-worker', str(retained), str(output), probe_ipv4, '--profile', profile, '--route', route])
    started = witness()
    try:
        proof = check_allowed_tcp(probe_ipv4) if profile == 'allow' else verify_in_worker(probe_ipv4)
    except (OSError, RuntimeError, ValueError) as error:
        write(output / f'policy-{rank}.json', {**identity, 'profile': profile, 'route': route,
            'process_begin': started, 'worker': witness(), 'launcher_pid': os.getppid(), 'failure': str(error)})
        raise
    proof.update(identity, profile=profile, route=route, process_begin=started, worker=witness(), launcher_pid=os.getppid())
    write(output / f'policy-{rank}.json', proof)
    if profile == 'allow':
        validate_allowed_tcp(proof, probe_ipv4)
    staged = output.parents[1] / 'cache' if route == 'staged' else None
    workload['worker'](retained / 'frozen/manifest.json', output, route, rank, ranks, staged=staged, measure_inputs=True)
    return 0


def validate_run(retained: Path, output: Path, probe_ipv4: str, job_id: str) -> dict:
    workload = runpy.run_path(str(retained / 'workflow.py'))
    outcome = workload['validate'](retained / 'frozen/manifest.json', retained / 'frozen/reference.json', output,
                                   'staged', 8, expected_hosts=4, expected_job=job_id)
    baseline = json.loads((retained / 'staged/validation.json').read_bytes())
    keys = ('date', 'sha256', 'valid_cells', 'mean_anomaly_c')
    if (baseline['scientific_result'] != 'pass' or baseline['route'] != 'staged'
            or [{key: day[key] for key in keys} for day in baseline['days']]
            != [{key: day[key] for key in keys} for day in outcome['days']]):
        raise ValueError('restricted science did not exactly match the retained staged route')
    proofs = []
    for rank in range(8):
        policy = json.loads((output / f'policy-{rank}.json').read_bytes())
        worker = json.loads((output / f'worker-{rank}.json').read_bytes())
        if policy['policy'] != _POLICY:
            raise ValueError('unexpected worker policy')
        validate_worker_policy(policy, worker, probe_ipv4)
        proofs.append(policy)
    result = dict(policy=_POLICY, baseline_job_id=baseline['job_id'], job_id=job_id,
                  scientific_result='pass', exact_baseline_match=True, workers=proofs,
                  scientific_values=outcome['days'])
    workload['write_json'](output / 'restriction-validation.json', result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('launch', 'worker', 'validate', 'profile-launch', 'profile-worker'))
    parser.add_argument('retained', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('noaa_ipv4')
    parser.add_argument('--job')
    parser.add_argument('--profile', choices=('allow', 'deny'))
    parser.add_argument('--route', choices=('direct', 'staged'))
    args = parser.parse_args()
    if (args.action == 'validate') != (args.job is not None):
        parser.error('--job is required for validation only')
    if args.action.startswith('profile-'):
        if not args.profile or not args.route or (args.profile == 'deny' and args.route == 'direct'):
            parser.error('profile worker requires a permitted route and a declared policy')
        raise SystemExit(study_worker(args.action, args.retained, args.output, args.noaa_ipv4, args.profile, args.route))
    if args.action == 'launch':
        raise SystemExit(launch_worker(args.retained, args.output, args.noaa_ipv4))
    if args.action == 'worker':
        run_worker(args.retained, args.output, args.noaa_ipv4)
    else:
        print(json.dumps(validate_run(args.retained, args.output, args.noaa_ipv4, args.job), sort_keys=True))


if __name__ == '__main__':
    main()
