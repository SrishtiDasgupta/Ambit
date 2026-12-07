"""Known socket calls, native identities and deliberately unrelated activity."""
from dataclasses import replace
import os
import stat
import json
import shlex
import subprocess
import sys

import pytest

from tests.ambit.test_slurm_observer_native_qualification import controls
from tests.ambit.test_network_socket_operation_v03 import record, ipv4
from src.ambit.network_socket_operation_v03 import encode_network_socket_operation_record_v03 as encode
from src.ambit.schemas.network_sensor_records import NetworkOperation as Op, NetworkTransport as Transport


@pytest.mark.environment_dependent
def test_staged_worker_is_readable_under_the_actual_private_driver_umask(tmp_path):
    path=tmp_path/'network-worker.py'
    original=os.umask(0o077)
    try:
        controls.stage_network_worker(path)
    finally:
        os.umask(original)
    assert stat.S_IMODE(path.stat().st_mode)==0o444
    assert path.read_text()==controls.NETWORK_WORKER
    with pytest.raises(FileExistsError):
        controls.stage_network_worker(path)
    # Exercise the staged file, not only the embedded -c string. The Linux
    # refusal gate remains separate from portable traffic verification.
    result=subprocess.run([sys.executable,'-I','-S',str(path),'traffic-only'],
                          capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stderr
    assert len(controls.read_network_witnesses(result.stdout))==1


def test_work_parser_accepts_two_declared_report_types_only_when_selected():
    markers='AMBIT_OBSERVER_WORK|812|3|0|node4\nAMBIT_OBSERVER_WORK|812|3|1|node4\n'
    reports=''.join('AMBIT_OBSERVER_NETWORK|'+json.dumps(witness(pid))+'\n' for pid in (100,200))
    output=markers+reports
    assert controls.check_work(output,812,'node4',network_actors=True)=={(3,0),(3,1)}
    with pytest.raises(ValueError):
        controls.check_work(output,812,'node4')
    for invalid in (markers,output+'unrecognized output\n',output+reports,
                    output.replace('|812|','|813|'),output.replace('"pid": 200','"pid": 100'),
                    output.replace('"tcp_server": 41001','"tcp_server": 0'),
                    output+'AMBIT_OBSERVER_NETWORK|not-json\n'):
        with pytest.raises(ValueError):
            controls.check_work(invalid,812,'node4',network_actors=True)


def subject(pid):
    return dict(task_pid=pid, uid=1000, native_cgroup_id=30, birth_boot_ns=1,
                exec_boot_ns=2, death_boot_ns=100)


def witness(pid):
    return dict(pid=pid, uid=1000, tcp_server=41001, tcp_client=41002,
                refused=41003, udp_server=41004, udp_client=41005)


def records(pid):
    rows = []
    for op, port, transport, error, amount in (
        (Op.CONNECT,41001,Transport.TCP,0,None),
        (Op.ACCEPT,41002,Transport.TCP,0,None),
        (Op.SEND,41001,Transport.TCP,0,8),
        (Op.RECEIVE,41001,Transport.TCP,0,8),
        (Op.CONNECT,41003,Transport.TCP,111,None),
        (Op.SEND,41004,Transport.UDP,0,8),
        (Op.RECEIVE,41005,Transport.UDP,0,8),
    ):
        rows.append(record(pid=pid,tgid=pid,operation=op,transport=transport,
            remote_endpoint=replace(ipv4(port),transport=transport),result_errno=error,
            bytes_transferred=amount))
    return rows


def payload(rows):
    return {'socket-connect-shutdown': b''.join(encode(r) for r in rows if r.operation is Op.CONNECT),
            'socket-lifecycle-transfer': b''.join(encode(r) for r in rows if r.operation is not Op.CONNECT)}


def audit(rows=None, witnesses=None, subjects=None):
    return controls.audit_network_controls(payload(records(100)+records(200) if rows is None else rows),
        subjects=[subject(100)] if subjects is None else subjects,
        witnesses=[witness(100)] if witnesses is None else witnesses,
        unrelated_subject=subject(200), unrelated_witnesses=[witness(200)])


def test_same_uid_and_same_endpoints_do_not_merge_separate_processes():
    result=audit()
    assert result['subjects_verified']==1
    assert result['control_events_verified']==7
    assert result['unrelated_control_events_verified']==7
    assert result['unrelated_activity_excluded'] is True
    assert result['workflow_attribution']=='selected-native-controls-only'
    assert result['measurement_complete'] is False
    assert {r['task_pid'] for r in result['subjects']}=={100}
    assert {r['role'] for r in result['subjects'][0]['references']}=={
        'socket-connect-shutdown','socket-lifecycle-transfer'}


@pytest.mark.parametrize('fault',['uid','cgroup','tid','lifetime','port','outcome','missing','truncated'])
def test_wrong_native_actor_resource_or_outcome_cannot_pass(fault):
    rows=records(100)+records(200)
    changes={'uid':{'uid':1001},'cgroup':{'cgroup_id':31},'tid':{'pid':101},
             'lifetime':{'entry_boot_ns':101,'exit_boot_ns':102},
             'port':{'remote_endpoint':ipv4(42000)},'outcome':{'result_errno':13}}
    if fault=='missing':
        rows.pop(0)
    elif fault=='truncated':
        raw=payload(rows); raw['socket-connect-shutdown']=raw['socket-connect-shutdown'][:-1]
        with pytest.raises(ValueError):
            controls.audit_network_controls(raw,subjects=[subject(100)],witnesses=[witness(100)],
                unrelated_subject=subject(200),unrelated_witnesses=[witness(200)])
        return
    else:
        rows[0]=replace(rows[0],**changes[fault])
    with pytest.raises(ValueError):
        audit(rows)


def test_pid_reuse_or_unrelated_actor_substitution_does_not_establish_membership():
    with pytest.raises(ValueError):
        audit(subjects=[subject(100),subject(100)])
    with pytest.raises(ValueError):
        audit(subjects=[subject(200)],witnesses=[witness(200)])
    # A valid but earlier lifecycle with the same PID is not this control.
    with pytest.raises(ValueError):
        audit(subjects=[dict(subject(100),birth_boot_ns=200,exec_boot_ns=201,death_boot_ns=300)])


def test_extra_unselected_events_remain_outside_control_results():
    report=audit(records(100)+records(200)+records(300))
    assert report['unselected_socket_records']==14
    assert report['unrelated_control_events_verified']==7


def test_overlapping_process_lifetimes_without_overlapping_network_activity_fail():
    # Reproduce the retained test-setup failure: all seven operations and actor
    # identities are valid, but the other process is between traffic bursts.
    rows=[replace(r,entry_boot_ns=40,exit_boot_ns=50) for r in records(100)]+records(200)
    with pytest.raises(ValueError,match='no unrelated network activity'):
        audit(rows,subjects=[dict(subject(100),exec_boot_ns=30)])


@pytest.mark.environment_dependent
def test_real_independent_background_traffic_keeps_its_first_resource_ports_reserved():
    result=subprocess.run([sys.executable,'-I','-S','-c',controls.NETWORK_WORKER,'unrelated','traffic-only'],
                          capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
    rows=controls.read_network_witnesses(result.stdout,repeated=True)
    assert len(rows)==controls.NETWORK_BACKGROUND_ROUNDS
    assert len({r['pid'] for r in rows})==1
    first_tcp={rows[0][k] for k in ('tcp_server','tcp_client','refused')}
    first_udp={rows[0][k] for k in ('udp_server','udp_client')}
    for row in rows[1:]:
        assert first_tcp.isdisjoint(row[k] for k in ('tcp_server','tcp_client','refused'))
        assert first_udp.isdisjoint(row[k] for k in ('udp_server','udp_client'))


def test_ambiguous_repeated_control_is_not_selected_by_time_proximity():
    with pytest.raises(ValueError,match='unique'):
        audit(records(100)+records(200)+[replace(records(100)[0],entry_boot_ns=21,exit_boot_ns=22)])


def unrelated_sources():
    from tests.ambit.test_production_operation_normalizer import process_stream, projection
    from tests.ambit.test_successful_exec_arguments import stream
    from src.ambit.schemas.process_sensor_records import ForkEvent, ExitEvent, ProcessEventKind as Kind
    original=process_stream()
    execution=replace(original[2],event=replace(original[2].event,filename=b'/usr/bin/python3.10'))
    birth=replace(execution,common=replace(execution.common,sequence=3,boot_ns=1500,pid=88,tgid=88,uid=0),
                  event_kind=Kind.FORK,event=ForkEvent(88,200,b'operator',b'operator'))
    death=replace(execution,common=replace(execution.common,sequence=5,boot_ns=2100),
                  event_kind=Kind.EXIT,event=ExitEvent(200,b'python3.10',120))
    end=replace(original[-1],boot_ns=2200,kernel_events_observed=3,ring_events_submitted=3,
                userspace_events_received=3,events_written=3)
    native=stream()
    native=(native[0],replace(native[1],filename=b'/usr/bin/python3.10'),native[2])
    binding=dict(session_id=projection().run_id,source_host=original[0].node_name,boot_id=original[0].boot_id)
    launched=dict(pid=200,parent_pid=88,uid=1001,before_boot_ns=1400,after_boot_ns=2200)
    return (*original[:2],birth,execution,death,end),native,binding,launched


def test_unrelated_actor_requires_actual_direct_parent_birth_exec_and_death():
    process,native,binding,launched=unrelated_sources()
    result=controls.audit_unrelated_network_process(process,native,binding=binding,launched=launched)
    assert result['task_pid']==200 and result['uid']==1001
    assert result['birth_boot_ns']==1500 and result['death_boot_ns']==2100
    assert result['process_event_sequence']==4


@pytest.mark.parametrize('fault',['pid','parent','uid','clock','host','boot','exec','missing-exit','loss'])
def test_unrelated_process_identity_cannot_be_supplied_by_its_stdout(fault):
    process,native,binding,launched=unrelated_sources()
    if fault in ('pid','parent','uid','clock'):
        launched[{'pid':'pid','parent':'parent_pid','uid':'uid','clock':'before_boot_ns'}[fault]]+=5000
    elif fault in ('host','boot'):
        binding[{'host':'source_host','boot':'boot_id'}[fault]]='foreign'
    elif fault=='exec':
        native=(native[0],replace(native[1],filename=b'/bin/other'),native[2])
    elif fault=='missing-exit':
        process=(*process[:-2],replace(process[-1],kernel_events_observed=2,ring_events_submitted=2,
                    userspace_events_received=2,events_written=2))
    else:
        from src.ambit.schemas.process_sensor_records import ProcessSensorStatus
        # A real lost event was observed but could not be submitted. Keep the
        # health record internally valid so this exercises attribution refusal,
        # rather than failing while constructing an impossible test fixture.
        process=(*process[:-1],replace(process[-1],status=ProcessSensorStatus.FAILED,
                    error_code='ring-loss',kernel_events_observed=4,ring_reservation_failures=1))
    with pytest.raises(ValueError):
        controls.audit_unrelated_network_process(process,native,binding=binding,launched=launched)


def test_socket_cookie_and_namespace_are_checked_across_producers():
    for change in ({'socket_cookie':51},{'network_namespace_inode':41}):
        rows=records(100)+records(200)
        rows[2]=replace(rows[2],**change)
        with pytest.raises(ValueError,match='socket identity'):
            audit(rows)


def run_real_worker(*arguments):
    result=subprocess.run([sys.executable,'-I','-S','-c',controls.NETWORK_WORKER,*arguments],
                          capture_output=True,text=True,timeout=10,check=False)
    assert result.returncode==0, result.stderr
    rows=controls.read_network_witnesses(result.stdout)
    assert len(rows)==1 and rows[0]['uid']>=0
    assert all(rows[0][k]>0 for k in ('tcp_server','tcp_client','udp_server','udp_client','refused'))
    assert 'AMBIT_OBSERVER_NETWORK|' in result.stdout
    with pytest.raises(ValueError):
        controls.read_network_witnesses(result.stdout+result.stdout)
    return result.stdout


@pytest.mark.environment_dependent
def test_complete_real_worker_output_reaches_rank_validation(tmp_path):
    worker=tmp_path/'network-worker.py'
    controls.stage_network_worker(worker)
    command=controls.WORK+'; exec '+shlex.quote(sys.executable)+' -I -S '+shlex.quote(str(worker))+' traffic-only'
    output=''
    for rank in (0,1):
        # Execute the actual shell/exec/staged-worker composition. These local
        # environment values test framing; they do not pretend Slurm ran here.
        env=dict(PATH='/usr/bin:/bin',LC_ALL='C',SLURM_JOB_ID='812',SLURM_STEP_ID='3',
                 SLURM_PROCID=str(rank),SLURMD_NODENAME='node4')
        result=subprocess.run(['/bin/sh','-c',command],env=env,cwd=tmp_path,
                              capture_output=True,text=True,timeout=10)
        assert result.returncode==0,result.stderr
        assert result.stderr==''
        output+=result.stdout
    assert controls.check_work(output,812,'node4',network_actors=True)=={(3,0),(3,1)}


@pytest.mark.environment_dependent
def test_real_worker_exercises_tcp_udp_and_finishes_without_observer():
    run_real_worker('traffic-only')


@pytest.mark.skipif(sys.platform!='linux',reason=(
    'Held non-listening TCP refusal is a Linux native control; portable TCP/UDP '
    'traffic is tested separately.'))
def test_real_worker_exercises_tcp_udp_refusal_and_finishes_without_observer():
    run_real_worker()


def test_traffic_without_refusal_cannot_pass_the_native_control():
    # Printing a held port does not prove a refused operation occurred. Native
    # admission must require its actual failed connect, even for traffic-only.
    rows=records(100)+records(200)
    rows=[r for r in rows if not (r.tgid==100 and r.result_errno==111)]
    with pytest.raises(ValueError,match='native actor/resource/outcome'):
        audit(rows)


def test_pending_connect_is_not_relabelled_as_success_or_refusal():
    for index in (0,4):
        rows=records(100)+records(200)
        rows[index]=replace(rows[index],result_errno=115)
        with pytest.raises(ValueError,match='native actor/resource/outcome'):
            audit(rows)


@pytest.mark.environment_dependent
def test_calibration_connect_is_blocking_at_the_actual_socket_call():
    import ast
    import socket
    program=ast.parse(controls.NETWORK_WORKER)
    node=next(n for n in program.body if isinstance(n,ast.FunctionDef) and n.name=='connect_control_socket')
    namespace={}
    exec(compile(ast.Module(body=[node],type_ignores=[]),'<actual-control-connect>','exec'),namespace)
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as server:
        server.bind(('127.0.0.1',0)); server.listen(1)
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:
            client.settimeout(2)
            class CheckedSocket:
                def settimeout(self,value): client.settimeout(value)
                def connect(self,address):
                    assert client.gettimeout() is None
                    return client.connect(address)
            namespace['connect_control_socket'](CheckedSocket(),server.getsockname())
            assert client.gettimeout()==2
            accepted,_=server.accept()
            accepted.close()


def test_driver_uses_opt_in_controls_and_preserves_original_work_and_failures():
    source=controls.__file__
    from pathlib import Path
    text=Path(source).read_text()
    assert "parser.add_argument('--network-actors', action='store_true')" in text
    assert 'args.network_actors and (not args.capture_passive or args.filesystem_failure)' in text
    assert 'audit_unrelated_network_process(' in text
    assert 'result[\'native_network_actor_audit\'] = audit_network_controls(' in text


@pytest.mark.parametrize('enabled',[False,True])
def test_playbook_renders_only_the_explicit_network_actor_control_flag(enabled):
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    from pathlib import Path
    play=yaml.safe_load((Path(controls.__file__).parent.parent/'slurm_observer_native_qualification_v01.yml').read_text())[0]
    task=next(t for t in play['tasks'] if t.get('name')=='Run the bounded actual Slurm controls and always inspect rollback')['block'][0]
    environment=NativeEnvironment()
    environment.filters['bool']=bool
    argv=environment.from_string(task['ansible.builtin.command']['argv']).render(
        observer_driver_arguments=['driver'],observer_capture_arguments=['--capture-passive'],
        observer_network_actor_controls=enabled)
    assert argv==['driver','--capture-passive']+(['--network-actors'] if enabled else [])
