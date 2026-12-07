"""Active DNS controls need real packet exchange and native process support."""
from dataclasses import replace
import json
import os
import subprocess
import sys

import pytest

from tests.ambit.test_slurm_observer_native_qualification import controls
from tests.ambit.test_network_dns_dynamic_capture import raw_pair, raw_record, terminal
from tests.ambit.test_network_sensor_records import context
from src.ambit.network_dns_dynamic_capture import build_dynamic_dns_capture


def subject(pid=2001):
    return dict(task_pid=pid,uid=1000,native_cgroup_id=42,
                birth_boot_ns=11,exec_boot_ns=20,death_boot_ns=300)


def witness(pid=2001):
    return dict(pid=pid,uid=1000,server_address='127.0.0.53',server_port=53,
                client_port=40001,query_hex=raw_record_query().hex())


def raw_record_query():
    from tests.ambit.test_network_dns_calibration_capture import query
    return query()


def captured(payload=None):
    raw=(raw_pair()+raw_record(pid=2002,cookie=302,kind=3)+raw_record(pid=2002,cookie=302)
         if payload is None else payload)
    return build_dynamic_dns_capture(replace(context(),started_boot_ns=1),raw,terminal(count=2))


def test_queries_with_identical_name_and_transaction_stay_separate_by_native_actor():
    report=controls.audit_dns_controls(captured(),subjects=[subject()],witnesses=[witness()],
        unrelated_subject=subject(2002),unrelated_witnesses=[witness(2002)])
    assert report['subjects_verified']==1
    assert report['resolutions_verified']==1
    assert report['unrelated_resolutions_verified']==1
    assert report['unrelated_activity_excluded'] is True
    assert report['measurement_complete'] is False


@pytest.mark.parametrize('fault',['pid','tid','uid','cgroup','early','late','start','port',
                                  'address','question','missing','duplicate','unrelated','failed'])
def test_dns_actor_resource_outcome_and_unique_pair_cannot_be_substituted(fault):
    capture=captured(); records=list(capture.records); subjects=[subject()]; witnesses=[witness()]
    # Keep packet decoding/source-health separate from this actor-control test.
    if fault=='unrelated': subjects=[subject(2002)]; witnesses=[witness(2002)]
    elif fault=='question': witnesses[0]=dict(witness(),query_hex=(b'x'*20).hex())
    elif fault=='missing': records=[r for r in records if r.pid!=2001]
    elif fault=='duplicate': records+=records[:2]
    else:
        changes={'pid':dict(pid=2003,tgid=2003),'tid':dict(pid=2003),'uid':dict(uid=1001),
            'cgroup':dict(cgroup_id=43),'early':dict(query_boot_ns=19),
            'late':dict(response_boot_ns=301),'start':dict(process_start_boot_ns=12,task_start_boot_ns=12),
            'port':dict(server_port=54),'address':dict(server_address=b'\x7f\0\0\x36'+b'\0'*12),
            'failed':dict(record_type=2,result_errno=13,response_payload=b'')}
        records=[replace(r,**changes[fault]) if r.pid==2001 else r for r in records]
    with pytest.raises(ValueError):
        controls.audit_dns_controls(replace(capture,records=tuple(records)),subjects=subjects,witnesses=witnesses,
            unrelated_subject=subject(2002),unrelated_witnesses=[witness(2002)])


def test_empty_or_failed_dns_source_cannot_establish_active_coverage():
    from src.ambit.schemas.network_sensor_records import NetworkSensorStatus
    for capture in (replace(captured(),records=(),events=()),replace(captured(),status=NetworkSensorStatus.FAILED)):
        with pytest.raises(ValueError):
            controls.audit_dns_controls(capture,subjects=[subject()],witnesses=[witness()],
                unrelated_subject=subject(2002),unrelated_witnesses=[witness(2002)])


@pytest.mark.environment_dependent
def test_real_dns_control_exchanges_packets_without_any_observer(tmp_path):
    worker=tmp_path/'dns-worker.py'
    controls.stage_dns_worker(worker)
    result=subprocess.run([sys.executable,'-I','-S',str(worker),'0','127.0.0.1'],
        env=dict(os.environ,SLURM_PROCID='0'),capture_output=True,text=True,timeout=10)
    assert result.returncode==0,result.stderr
    rows=controls.read_dns_witnesses(result.stdout)
    assert len(rows)==1
    assert rows[0]['server_port']>0 and rows[0]['client_port']>0
    assert rows[0]['query_hex']==controls.DNS_QUERY.hex()


def test_dns_stdout_cannot_supply_rank_identity_or_unrecognized_output():
    markers='AMBIT_OBSERVER_WORK|812|3|0|node4\nAMBIT_OBSERVER_WORK|812|3|1|node4\n'
    reports=''.join('AMBIT_OBSERVER_DNS|'+json.dumps(witness(pid))+'\n' for pid in (2001,2002))
    assert controls.check_work(markers+reports,812,'node4',dns_actors=True)=={(3,0),(3,1)}
    for output in (markers,markers+reports+'unexpected\n',markers+reports+reports):
        with pytest.raises(ValueError): controls.check_work(output,812,'node4',dns_actors=True)
    with pytest.raises(ValueError): controls.check_work(markers+reports,812,'node4')


def test_dns_mode_is_explicit_and_separate_from_faults_and_socket_controls():
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    from pathlib import Path
    play=yaml.safe_load((Path(controls.__file__).parent.parent/'slurm_observer_native_qualification_v01.yml').read_text())[0]
    task=next(t for t in play['tasks'] if t.get('name')=='Run the bounded actual Slurm controls and always inspect rollback')['block'][0]
    env=NativeEnvironment(); env.filters['bool']=bool
    result=env.from_string(task['ansible.builtin.command']['argv']).render(observer_driver_arguments=['driver'],
        observer_capture_arguments=['--capture-passive'],observer_network_actor_controls=False,
        observer_network_failure_role='',observer_dns_actor_controls=True)
    assert result==['driver','--capture-passive','--dns-actors']


@pytest.mark.parametrize('flags',[[],['--capture-passive','--filesystem-failure'],
    ['--capture-passive','--network-actors'],['--capture-passive','--network-failure-role','network-dns']])
def test_incompatible_dns_modes_stop_before_root_operations(monkeypatch,flags):
    monkeypatch.setattr(sys,'argv',['driver','--id','obsh-test','--plugin','/unused',
        '--plugin-sha256','a'*64,'--runtime','/unused','--runtime-sha256','b'*64,
        '--slurm-config-uid','0','--slurm-config-gid','0','--dns-actors',*flags])
    with pytest.raises(ValueError,match='DNS actor controls'): controls.main()


@pytest.mark.parametrize('report',[{}, {'native_dns_actor_audit':{}},
    {'native_dns_actor_audit':{'dns_activity_qualified':False}},
    {'native_dns_actor_audit':{'dns_activity_qualified':True}}])
def test_final_wrapper_cannot_accept_healthy_capture_in_place_of_active_dns(report):
    import yaml
    from pathlib import Path
    from jinja2.nativetypes import NativeEnvironment
    play=yaml.safe_load((Path(controls.__file__).parent.parent/'slurm_observer_native_qualification_v01.yml').read_text())[0]
    task=next(t for t in play['tasks'] if t.get('name')==
        'Require native hook controls and verified rollback without claiming full observation')
    expression=next(row for row in task['ansible.builtin.assert']['that'] if 'native_dns_actor_audit' in row)
    env=NativeEnvironment(); env.filters.update(bool=bool,from_json=json.loads)
    for selected in (True,False):
        actual=env.from_string('{{ '+expression+' }}').render(observer_dns_actor_controls=selected,
            observer_execution={'stdout':json.dumps(dict(report,passive_prearming_qualified=True))})
        assert actual is (not selected or report.get('native_dns_actor_audit',{}).get('dns_activity_qualified',False))


@pytest.mark.parametrize('changes',[{'pid':True},{'uid':-1},{'server_port':0},{'client_port':65536},
    {'server_address':'192.0.2.10'},{'query_hex':'00'},{'foreign':'value'}])
def test_printed_witness_format_is_closed_and_rejects_invalid_resources(changes):
    with pytest.raises(ValueError):
        controls.read_dns_witnesses('AMBIT_OBSERVER_DNS|'+json.dumps(dict(witness(),**changes)))
