"""Reject plausible but wrong native outcomes, peers, actors and coverage."""
from dataclasses import replace
import errno
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from src.ambit.network_disconnect_qualification import CASES, assess, workload, _receive_address
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from tests.ambit.test_network_socket_disconnect import disconnect
from tests.ambit.test_network_socket_operation_v03 import record, ipv4


def sources(role):
    probes, witnesses, events = [], [], []
    for index, case in enumerate(CASES):
        pid = 100 + index
        probes.append(dict(case=case, pid=pid, uid=1000, gid=1000, released=1,
                           finished=1000, cgroup_id=30 if index < 2 else 31,
                           network_namespace_inode=40))
        observations = []
        names = [('connect-first', 'connect', 4000), ('disconnect', 'disconnect', None),
                 ('connect-second', 'connect', 5000), ('failed-unix-disconnect', 'disconnect', None),
                 ('unassociated-receive', 'receive', None), ('send-second', 'send', 5000),
                 ('failed-zero-port-send', 'send', 0)]
        for number, (name, op, port) in enumerate(names):
            code = errno.EINVAL if name in ('failed-unix-disconnect', 'failed-zero-port-send') else 0
            size = None if code else 12 if op == 'receive' else 11 if op == 'send' else None
            tick = 10 + number * 10
            observations.append(dict(name=name, operation=op, cookie=50, errno=code,
                started=tick, finished=tick+2, peer_port=port, byte_count=size))
            required = op in ('send', 'receive') if role == 'transfer' else op in ('connect', 'disconnect')
            if index == 2 or not required:
                continue
            fields = dict(pid=pid, tgid=pid, entry_boot_ns=tick, exit_boot_ns=tick+1,
                          result_errno=code, transport=NetworkTransport.UDP)
            value = (disconnect(**fields) if op == 'disconnect' else record(**fields,
                operation=NetworkOperation(op), bytes_transferred=size,
                remote_endpoint=None if port is None else replace(ipv4(port), transport=NetworkTransport.UDP)))
            events.append(value.to_network_socket_event(
                sensor_instance_id='network-sensor:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', sequence=len(events)+1))
        witnesses.append(dict(observations=observations))
    return tuple(events), tuple(probes), tuple(witnesses)


@pytest.mark.parametrize('role,count', [('shutdown', 8), ('transfer', 6)])
def test_calibration_matches_each_independent_syscall_witness_once(role, count):
    assert assess(*sources(role), role)['verified_occurrences'] == count


@pytest.mark.parametrize('change', ['missing', 'duplicate', 'errno', 'actor', 'sibling', 'old-peer', 'bytes'])
def test_calibration_refuses_incomplete_or_misattributed_native_evidence(change):
    role = 'transfer' if change in ('old-peer', 'bytes') else 'shutdown'
    events, probes, witnesses = sources(role)
    if change == 'missing':
        events = events[1:]
    elif change == 'duplicate':
        events = events + (events[0],)
    elif change == 'errno':
        # Both are genuine failures. The recorder must preserve the actual one.
        event = events[3]
        events = events[:3] + (replace(event, errno=errno.EIO),) + events[4:]
    elif change in ('actor', 'sibling'):
        event = events[0]
        common = replace(event.common, uid=1001) if change == 'actor' else replace(
            event.common, pid=102, tgid=102, cgroup_id=31)
        events = (replace(event, common=common),) + events[1:]
    elif change == 'old-peer':
        # Successful receive without a source buffer must not reuse peer A.
        events = (replace(events[0], remote_endpoint=replace(ipv4(4000), transport=NetworkTransport.UDP)),) + events[1:]
    else:
        events = (replace(events[0], bytes_transferred=999),) + events[1:]
    with pytest.raises(ValueError):
        assess(events, probes, witnesses, role)


@pytest.mark.skipif(sys.platform != 'linux' or os.getuid() == 0,
                    reason='unprivileged Linux AF_UNSPEC and SO_COOKIE control')
@pytest.mark.parametrize('length', [2, 16])
def test_real_unprivileged_disconnect_reconnect_fixture(length):
    result = workload(length)
    calls = {item['name']: item for item in result['observations']}
    assert calls['disconnect']['errno'] == 0
    assert calls['failed-unix-disconnect']['errno'] == errno.EINVAL
    assert calls['failed-zero-port-send']['errno'] == errno.EINVAL
    assert calls['failed-zero-port-send']['byte_count'] is None
    assert result['receive_address'][1] > 0
    assert calls['connect-first']['peer_port'] != calls['connect-second']['peer_port']
    assert calls['connect-first']['cookie'] == calls['disconnect']['cookie'] == calls['connect-second']['cookie']


@pytest.mark.parametrize('initial_port', [0, 54321])
def test_receive_setup_uses_current_kernel_address_after_disconnect(initial_port):
    class SocketState:
        port = initial_port
        binds = 0
        def getsockname(self):
            return ('127.0.0.1', self.port)
        def bind(self, address):
            assert self.port == 0 and address == ('127.0.0.1', 0)
            self.port = 12345
            self.binds += 1
    sock = SocketState()
    address = _receive_address(sock)
    assert address == ('127.0.0.1', 12345 if initial_port == 0 else initial_port)
    assert sock.binds == (1 if initial_port == 0 else 0)


def test_receive_setup_cannot_send_to_a_still_unbound_socket():
    class UnboundSocket:
        def getsockname(self):
            return ('127.0.0.1', 0)
        def bind(self, address):
            pass
    with pytest.raises(ValueError, match='receive address'):
        _receive_address(UnboundSocket())


def test_unknown_recorder_role_cannot_select_transfer_checks():
    with pytest.raises(ValueError, match='role'):
        assess(*sources('transfer'), 'unknown')


def test_qualification_imports_from_complete_archive(tmp_path):
    from src.ambit.production_seven_channel_zipapp import build_production_seven_channel_zipapp_v01
    archive = tmp_path/'runtime.pyz'
    build_production_seven_channel_zipapp_v01(Path(__file__).resolve().parents[2], archive)
    result = subprocess.run([sys.executable, '-I', '-S', '-c',
        "import sys,runpy; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module(sys.argv.pop(1),run_name='__main__')",
        str(archive), 'src.ambit.network_disconnect_qualification', '--help'],
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert '--manifest-sha256' in result.stdout


@pytest.mark.environment_dependent
def test_actual_ansible_configuration_render_is_canonical_not_literal_backslash_n():
    import yaml
    play = yaml.safe_load((Path(__file__).resolve().parents[2]/'deploy/ansible/network_disconnect_qualification_v01.yml').read_text())[0]
    template = next(t['ansible.builtin.copy']['content'] for t in play['tasks']
                    if t['name'] == 'Freeze canonical configuration with a real newline')
    python = Path(os.environ.get('FLEXCLUSTER_VENV_BIN', str(Path.home()/'.venv/flexcluster/bin')))/'python3'
    if not python.is_file():
        pytest.skip('documented FlexCluster Ansible environment unavailable')
    result = subprocess.run([str(python), '-c', '''import json,sys
from ansible.template import Templar,trust_as_template
value=json.load(sys.stdin)
sys.stdout.write(Templar(variables=value['variables']).template(trust_as_template(value['template'])))
'''], input=json.dumps(dict(template=template, variables=dict(disconnect_configuration={'uid': 1000, 'path': '/opt/code'}))),
        text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout == '{"path":"/opt/code","uid":1000}\n'
