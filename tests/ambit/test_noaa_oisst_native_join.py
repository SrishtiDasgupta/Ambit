import base64
from dataclasses import replace
import hashlib
import json
from types import SimpleNamespace

import pytest

from src.ambit.noaa_oisst_native_join import Actor, _workload_actors, match_lifetime, transfer_supports_connection
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from src.ambit.schemas.process_sensor_records import (
    ExitEvent, ForkEvent, ProcessEventCommon, ProcessEventKind, ProcessLifecycleEvent,
)
from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation


def samples():
    actor = Actor('stage', 'white-lion-login', 'boot', 21, 100, 160, 90,
                  (b'/run/workflow.py', b'stage'), None, None, None, ())
    process = ProcessEventCommon('process', 1, 90, 0, 10, 20, 20, 1000, 1000, b'python')
    fork = ProcessLifecycleEvent(process, ProcessEventKind.FORK, ForkEvent(20, 21, b'parent', b'python'))
    exit_event = ProcessLifecycleEvent(replace(process, sequence=2, boot_ns=170, pid=21, tgid=21),
                                      ProcessEventKind.EXIT, ExitEvent(21, b'python', 0))
    argv = b'python\0/run/workflow.py\0stage\0'
    executable = TrustedSuccessfulExecObservation('exec', 1, 95, 10, 21, 21, 21, 8, 0, 100,
        4096, 10, 0o100555, b'/python', False, 'ambit.trusted-successful-exec/v0.2',
        argv, 'complete', len(argv))
    return actor, fork, exit_event, executable


def test_match_requires_same_lifetime_and_exact_executed_arguments():
    actor, start, end, executable = samples()
    assert match_lifetime(actor, (start, end), (executable,)) == (start, executable, end)
    wrong_role = replace(actor, argv=(b'/run/workflow.py', b'worker'))
    with pytest.raises(ValueError, match='exact executed command'):
        match_lifetime(wrong_role, (start, end), (executable,))
    with pytest.raises(ValueError, match='lifetime'):
        match_lifetime(actor, (start,), (executable,))
    reused = replace(start, common=replace(start.common, sequence=2, boot_ns=110))
    with pytest.raises(ValueError, match='lifetime'):
        match_lifetime(actor, (start, reused, end), (executable,))


def test_match_uses_active_exec_after_setup_on_the_same_pid():
    actor, start, end, executable = samples()
    setup_argv = b'setpriv\0prepare\0'
    setup = replace(executable, boot_ns=92, sequence=1, argv=setup_argv, argv_bytes_total=len(setup_argv))
    executed = replace(executable, sequence=2, cgroup_id=12)
    assert match_lifetime(actor, (start, end), (setup, executed)) == (start, executed, end)
    for superseded in (replace(setup, boot_ns=98), replace(setup, boot_ns=110), replace(setup, boot_ns=95)):
        with pytest.raises(ValueError, match='exact executed command'):
            match_lifetime(actor, (start, end), (executed, superseded))


def test_socket_transfer_support_checks_peer_cookie_namespace_and_order():
    connect = dict(address='192.0.2.1', port=443, socket_cookie=31,
                   network_namespace=8, connect_exit_boottime_ns=105)
    values = dict(operation=NetworkOperation.RECEIVE, transport=NetworkTransport.TCP,
                  remote_endpoint=SimpleNamespace(address=b'192.0.2.1', port=443),
                  socket_cookie=31, network_namespace_inode=8, entry_boot_ns=108,
                  bytes_transferred=20, result_errno=0)
    assert transfer_supports_connection(connect, SimpleNamespace(**values))
    for key, value in [('network_namespace_inode', 9), ('socket_cookie', 5),
                       ('entry_boot_ns', 104), ('result_errno', 32), ('bytes_transferred', 0),
                       ('remote_endpoint', SimpleNamespace(address=b'192.0.2.1', port=1443))]:
        assert not transfer_supports_connection(connect, SimpleNamespace(**{**values, key: value}))


def test_controller_pilot_maps_receipts_to_the_original_workload_and_trial_cache():
    def package(report):
        raw = json.dumps(report).encode()
        return {'sha256': hashlib.sha256(raw).hexdigest(),
                'bytes_base64': base64.b64encode(raw).decode(), 'json': report}

    label = 'controller-example'
    root = '/nfshome/user_srishti/ambit-oisst-' + label
    retained = '/nfshome/user_srishti/ambit-oisst-20261120t205347z'
    start = {'host': 'white-lion-node4', 'boot_id': 'boot', 'pid': 22, 'start_ticks': 9,
             'clock_ticks_per_second': 100, 'observed_boottime_ns': 100_000_000}
    worker = {'host': start['host'], 'process_begin': start,
              'process_end': {**start, 'observed_boottime_ns': 150_000_000}, 'route': 'staged',
              'job_id': '10', 'step_id': '0', 'rank': 2, 'days': [{'date': '2023-05-03'}]}
    login = {**start, 'host': 'white-lion-login', 'boot_id': 'login-boot', 'pid': 31}
    reports = {'partial-agent/attempts/00000011/worker-2.json': package(worker),
               'partial-agent/journal/00000002.json': package({'process': login}),
               'partial-fixed/journal/00000003.json': package({'process': {**login, 'observed_boottime_ns': 160_000_000}})}
    evidence = {'kind': 'controller-pilot', 'run_directory': root, 'reports': reports}
    worker_actor, = _workload_actors(evidence, label, 'white-lion-node4', 'boot')
    assert worker_actor.argv == tuple(part.encode() for part in (
        retained + '/workflow.py', 'worker', retained + '/frozen/manifest.json',
        root + '/partial-agent/attempts/00000011', 'staged', '--staged', root + '/partial-agent/cache'))
    assert worker_actor.files == ((root + '/partial-agent/cache/oisst-avhrr-v02r01.20230503.nc').encode(),)
    assert worker_actor.trial == 'partial-agent'
    login_actor, = _workload_actors(evidence, label, 'white-lion-login', 'login-boot')
    assert (login_actor.role, login_actor.pid, login_actor.begin_ns, login_actor.end_ns) == (
        'controller', 31, 100_000_000, 160_000_000)
