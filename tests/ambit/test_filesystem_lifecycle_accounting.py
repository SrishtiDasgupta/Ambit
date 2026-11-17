"""Execute real collector C lifecycle logic; never qualify native hooks from stubs."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from src.ambit.filesystem_sensor_capture import build_filesystem_sensor_stream_from_bytes
from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
from src.ambit.schemas.filesystem_sensor_records import FilesystemSensorStatus
from tests.ambit.test_filesystem_sensor_capture import terminal, capture_context
from tests.ambit.test_filesystem_sensor_abi import raw_record


ROOT=Path(__file__).resolve().parents[2]
SOURCES=ROOT/'src/ambit/sensors/filesystem'


def function(source,signature):
    start=source.index(signature); opening=source.index('{',start)
    depth=1; end=opening+1
    while depth:
        depth+=(source[end]=='{')-(source[end]=='}'); end+=1
    return source[start:end]


def compile_control(tmp_path,program,fault=0):
    compiler=shutil.which('cc')
    if compiler is None: pytest.skip('C compiler required')
    unit=tmp_path/'control.c'; binary=tmp_path/'control'
    unit.write_text(program)
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic',f'-DFAULT={fault}',
        '-I',str(SOURCES),str(unit),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True,timeout=5)


@pytest.mark.parametrize('fault',range(9),ids=['clean','detach','poll','callback','timeout','map','clock','counter','consume'])
def test_actual_runtime_keeps_returns_armed_until_admitted_calls_finish(tmp_path,fault):
    source=(SOURCES/'filesystem_runtime_v01.c').read_text()
    fragments='\n'.join(function(source,signature) for signature in (
        'static int pending_operations(',
        'static enum ambit_filesystem_runtime_status_v01 drain_admitted_calls(',
        'enum ambit_filesystem_runtime_status_v01 ambit_filesystem_runtime_stop_v01('))
    program=(ROOT/'tests/ambit/native/filesystem_stop_control.c').read_text()
    compile_control(tmp_path,program.replace('/* PRODUCTION_FUNCTIONS */',fragments),fault)


def test_actual_return_hook_keeps_unadmitted_counts_but_cannot_hide_a_lost_admitted_call(tmp_path):
    producer=(SOURCES/'filesystem_open_v01.bpf.c').read_text()
    structs=producer[producer.index('struct pending_entry_v01 {'):producer.index('\nstruct {')]
    hook=function(producer,'int on_sys_exit_openat(')
    collector=(SOURCES/'filesystem_collector_v01.c').read_text()
    clean=function(collector,'static int clean_result(')
    program=(ROOT/'tests/ambit/native/filesystem_return_control.c').read_text()
    compile_control(tmp_path,program.replace('/* PRODUCTION_STRUCTS */',structs)
        .replace('/* PRODUCTION_FUNCTIONS */',hook+'\n'+clean))


@pytest.mark.parametrize('fault',[0,1,2],ids=['paired-layout','old-layout','wrong-map-kind'])
def test_actual_loader_rejects_incompatible_counter_map_before_loading(tmp_path,fault):
    loader=function((SOURCES/'filesystem_bpf_load_v01.c').read_text(),
        'enum ambit_filesystem_bpf_load_status_v01 ambit_filesystem_bpf_load_v01(')
    program=(ROOT/'tests/ambit/native/filesystem_loader_control.c').read_text()
    compile_control(tmp_path,program.replace('/* PRODUCTION_FUNCTIONS */',loader),fault)


def v2_terminal():
    return dict(terminal(),schema_version='ambit.filesystem-collector-terminal/v0.2',
        operation_boundary='entry-admitted-openat',unadmitted_exits=2,syscall_exits_observed=3)


def test_explicit_new_terminal_preserves_total_and_unadmitted_counts_through_jsonl():
    from src.ambit.storage.jsonl_filesystem_sensor_records import (
        encode_filesystem_sensor_record,decode_filesystem_sensor_record,validate_filesystem_sensor_stream)
    raw=encode_filesystem_open_record(raw_record()); value=v2_terminal()
    payload=json.dumps(value).encode()
    result=build_filesystem_sensor_stream_from_bytes(raw,payload,capture_context())
    assert result[-1].status is FilesystemSensorStatus.STOPPED
    assert result[-1].syscall_entries_observed==1 and result[-1].syscall_exits_observed==3
    assert result[-1].unadmitted_exits==2
    assert result[-1].operation_boundary=='entry-admitted-openat'
    replay=tuple(decode_filesystem_sensor_record(encode_filesystem_sensor_record(r)) for r in result)
    assert validate_filesystem_sensor_stream(replay)==result
    encoded=encode_filesystem_sensor_record(result[-1])
    value=json.loads(encoded)
    assert value['payload']['unadmitted_exits']==2
    value['schema_version']='ambit.filesystem-sensor-jsonl/v0.1'
    with pytest.raises(ValueError): decode_filesystem_sensor_record(json.dumps(value).encode())
    assert json.loads(payload)['syscall_exits_observed']==3
    assert json.loads(payload)['unadmitted_exits']==2


@pytest.mark.parametrize('changes',[{'syscall_entries_observed':2},{'unadmitted_exits':4},
    {'unadmitted_exits':True},{'unadmitted_exits':-1},{'pending_misses':1},
    {'pending_update_failures':1},{'ring_reservation_failures':1},{'runtime_status':16},
    {'operation_boundary':'all-returns'},{'schema_version':'ambit.filesystem-collector-terminal/v0.1'}])
def test_new_boundary_declaration_cannot_hide_real_loss_or_downgrade_into_old_schema(changes):
    with pytest.raises(ValueError):
        build_filesystem_sensor_stream_from_bytes(encode_filesystem_open_record(raw_record()),
            json.dumps(dict(v2_terminal(),**changes)).encode(),capture_context())


def test_old_node5_style_terminal_stays_incomplete_and_cannot_acquire_new_boundary_semantics():
    old=dict(terminal(disposition='detected-incomplete'),pending_misses=1,syscall_exits_observed=2)
    raw=encode_filesystem_open_record(raw_record())
    result=build_filesystem_sensor_stream_from_bytes(raw,json.dumps(old).encode(),capture_context())
    assert result[-1].status is FilesystemSensorStatus.FAILED
    assert result[-1].pending_misses==1 and result[-1].syscall_exits_observed==2
    old['disposition']='clean'
    with pytest.raises(ValueError): build_filesystem_sensor_stream_from_bytes(raw,json.dumps(old).encode(),capture_context())


def test_stream_cannot_mix_old_and_new_health_accounting():
    from dataclasses import replace
    from src.ambit.storage.jsonl_filesystem_sensor_records import validate_filesystem_sensor_stream
    result=build_filesystem_sensor_stream_from_bytes(encode_filesystem_open_record(raw_record()),
        json.dumps(v2_terminal()).encode(),capture_context())
    changed=(result[0],replace(result[1],operation_boundary=None),*result[2:])
    with pytest.raises(ValueError): validate_filesystem_sensor_stream(changed)


def test_unfinished_admitted_call_remains_failed_with_all_boundary_counts_visible():
    value=dict(v2_terminal(),disposition='detected-incomplete',runtime_status=16,syscall_entries_observed=2)
    result=build_filesystem_sensor_stream_from_bytes(encode_filesystem_open_record(raw_record()),
        json.dumps(value).encode(),capture_context())
    assert result[-1].status is FilesystemSensorStatus.FAILED
    assert result[-1].syscall_entries_observed==2 and result[-1].kernel_operations_observed==1
    assert result[-1].unadmitted_exits==2 and result[-1].syscall_exits_observed==3


def test_interruption_qualification_uses_admitted_not_total_returns():
    from dataclasses import replace
    from tests.ambit import test_filesystem_sensor_qualification as campaign
    cell=campaign.cell(campaign.FilesystemQualificationProfile.INTERRUPTED_INFLIGHT)
    context=replace(campaign.context(),scope_match=cell.scope_match,
        ring_buffer_capacity_bytes=cell.ring_capacity_bytes,drain_interval_microseconds=cell.drain_interval_microseconds)
    start=replace(campaign.health(FilesystemSensorStatus.STARTED),operation_boundary='entry-admitted-openat')
    end=replace(campaign.health(),status=FilesystemSensorStatus.FAILED,syscall_entries_observed=1,
        objects_enriched=0,syscall_exits_observed=2,unadmitted_exits=2,kernel_operations_observed=0,
        ring_events_submitted=0,userspace_events_received=0,events_written=0,
        operation_boundary='entry-admitted-openat',error_code='collector-incomplete')
    assert campaign.validate_filesystem_qualification_cell(cell,(context,start,end),None).disposition is campaign.FilesystemQualificationDisposition.PASS


def test_qualification_selects_a_pinned_collector_and_bpf_pair_without_changing_installed_inputs(tmp_path):
    import hashlib
    import os
    from tests.ambit.test_slurm_observer_native_qualification import controls
    collector=tmp_path/'filesystem-collector'; collector.write_bytes(b'collector fixture'); collector.chmod(0o555)
    bpf=tmp_path/'filesystem_open_v01.bpf.o'; bpf.write_bytes(b'BPF fixture'); bpf.chmod(0o444)
    installed=dict(filesystem_collector='/installed/collector',filesystem_collector_sha256='a'*64,
        filesystem_bpf='/installed/object',filesystem_bpf_sha256='b'*64)
    selected,receipt=controls.bind_filesystem_pair_candidate(installed,collector=collector,
        collector_pin=hashlib.sha256(collector.read_bytes()).hexdigest(),candidate=bpf,
        pin=hashlib.sha256(bpf.read_bytes()).hexdigest(),assets=tmp_path,trusted_uid=os.geteuid())
    assert selected['filesystem_collector']==str(collector) and selected['filesystem_bpf']==str(bpf)
    assert installed['filesystem_collector']=='/installed/collector'
    assert receipt['installed_profile_changed'] is False
    with pytest.raises(ValueError):
        controls.bind_filesystem_pair_candidate(installed,collector=None,collector_pin=None,
            candidate=bpf,pin=hashlib.sha256(bpf.read_bytes()).hexdigest(),assets=tmp_path)
    with pytest.raises(ValueError):
        controls.bind_filesystem_pair_candidate(installed,collector=collector,collector_pin='f'*64,
            candidate=bpf,pin=hashlib.sha256(bpf.read_bytes()).hexdigest(),assets=tmp_path,trusted_uid=os.geteuid())


def test_playbook_stages_and_passes_both_filesystem_artifacts_as_a_pair():
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    play=yaml.safe_load((ROOT/'deploy/ansible/slurm_observer_native_qualification_v01.yml').read_text())[0]
    facts={task['name']:task['ansible.builtin.set_fact'] for task in play['tasks'] if 'ansible.builtin.set_fact' in task}
    env=NativeEnvironment(); env.filters['bool']=bool
    context=dict(observer_control_artifacts=[],observer_control_assets='/opt/test',
        observer_control_filesystem_bpf_source='/source/object',observer_control_filesystem_bpf_sha256='a'*64,
        observer_control_filesystem_collector_source='/source/collector',observer_control_filesystem_collector_sha256='b'*64,
        observer_capture_passive=True,observer_filesystem_failure=False,observer_network_input_stat={'stat':{'checksum':'c'*64}})
    inventory=env.from_string(facts['Bind the optional qualification-only filesystem candidate inventory']['observer_effective_artifacts']).render(context)
    assert [(row['destination'],row['mode']) for row in inventory]==[
        ('filesystem_open_v01.bpf.o','0444'),('filesystem-collector','0555')]
    argv=env.from_string(facts['Select the explicit passive-capture test mode']['observer_capture_arguments']).render(context)
    assert argv[-8:]==['--filesystem-bpf','/opt/test/filesystem_open_v01.bpf.o','--filesystem-bpf-sha256','a'*64,
        '--filesystem-collector','/opt/test/filesystem-collector','--filesystem-collector-sha256','b'*64]
