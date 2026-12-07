"""An owned recorder crash must stay incomplete while independent work survives."""
from dataclasses import replace
import json
import os
import hashlib
from pathlib import Path
import subprocess
import sys

import pytest

from tests.ambit.test_slurm_observer_native_qualification import controls
from tests.ambit.test_slurm_observer_capture import network_replay_inputs


CHANNELS=('network-dns','network-connect','network-transfer')
ROLE={'network-dns':'dns','network-connect':'socket-connect-shutdown',
      'network-transfer':'socket-lifecycle-transfer'}


def terminal_for(config,binding,terminal,channel):
    result=dict(terminal,capture_lifecycle_complete=False,stop_reason='requested',
        source_semantic_verification='pending-independent-replay')
    result['collector_exit_codes']=dict.fromkeys(('process','success','filesystem',*CHANNELS),0)
    result['collector_exit_codes'][channel]=-9
    result['collector_failures']={channel:{'returncode':-9,'reason':'collector-exited-before-session-stop'}}
    return result


@pytest.mark.parametrize('channel',CHANNELS)
def test_expected_network_crash_is_never_promoted_to_a_clean_capture(tmp_path,channel):
    config,binding,original,items=network_replay_inputs(tmp_path)
    terminal=terminal_for(config,binding,original,channel)
    controls.audit_network_failure(terminal,channel)
    killed=next(item for item in items if item.role.value==ROLE[channel])
    survivors=tuple(item for item in items if item is not killed)
    report=controls.replay_network_survivors(config,binding,terminal,survivors,
        failed_channel=channel,killed_context=killed.context,signal_boot_ns=3)
    assert report['network_channel_clean'] is False
    assert report['failed_roles']==[ROLE[channel]]
    assert report['measurement_complete'] is False
    assert {row['role'] for row in report['surviving_sources']}==set(ROLE.values())-{ROLE[channel]}
    assert all(row['status']=='clean' for row in report['surviving_sources'])


@pytest.mark.parametrize('fault',['clean','missing-death','peer-death','owner-error','budget','false-complete','wrong-code'])
def test_crash_control_rejects_extra_failure_or_false_success(tmp_path,fault):
    config,binding,original,items=network_replay_inputs(tmp_path)
    terminal=terminal_for(config,binding,original,'network-transfer')
    if fault=='clean': terminal['capture_lifecycle_complete']=True
    elif fault=='missing-death': terminal['collector_failures']={}
    elif fault=='peer-death': terminal['collector_exit_codes']['process']=-9
    elif fault=='owner-error': terminal['errors']=[{'detail':'other failure'}]
    elif fault=='budget': terminal['budget_exceeded']=True
    elif fault=='false-complete': terminal['measurement_complete']=True
    else: terminal['collector_exit_codes']['network-transfer']=1
    with pytest.raises(ValueError):
        controls.audit_network_failure(terminal,'network-transfer')


@pytest.mark.parametrize('fault',['missing','duplicate','includes-killed','foreign-host','foreign-pid','foreign-killed',
                                  'loss','after-stop','no-post-fault-event'])
def test_survivor_replay_keeps_source_identity_health_and_interval_checks(tmp_path,fault):
    config,binding,original,items=network_replay_inputs(tmp_path)
    terminal=terminal_for(config,binding,original,'network-dns')
    killed=next(item for item in items if item.role.value=='dns')
    survivors=[item for item in items if item.role.value!='dns']
    killed_context=killed.context
    when=3
    if fault=='missing': survivors.pop()
    elif fault=='duplicate': survivors[1]=survivors[0]
    elif fault=='includes-killed': survivors[1]=killed
    elif fault=='foreign-host': survivors[0]=replace(survivors[0],context=replace(survivors[0].context,node_name='foreign'))
    elif fault=='foreign-pid': survivors[0]=replace(survivors[0],context=replace(survivors[0].context,collector_pid=9999))
    elif fault=='foreign-killed': killed_context=replace(killed_context,collector_pid=9999)
    elif fault=='loss':
        data=json.loads(survivors[0].terminal_payload)
        data.update(disposition='detected-incomplete',pending_misses=1)
        survivors[0]=replace(survivors[0],terminal_payload=json.dumps(data).encode())
    elif fault=='after-stop': terminal['capture_stopped_boottime_ns']=3
    else: when=900
    with pytest.raises(ValueError):
        controls.replay_network_survivors(config,binding,terminal,tuple(survivors),
            failed_channel='network-dns',killed_context=killed_context,signal_boot_ns=when)


@pytest.mark.environment_dependent
def test_real_fault_work_generates_activity_and_child_execs_without_any_observer(tmp_path):
    worker=tmp_path/'worker.py'
    controls.stage_network_worker(worker)
    env=dict(PATH='/usr/bin:/bin',LC_ALL='C',SLURM_JOB_ID='812',SLURM_STEP_ID='7',SLURM_PROCID='0')
    result=subprocess.run([sys.executable,'-I','-S',str(worker),'fault-work','traffic-only'],
                          env=env,capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
    assert result.stdout.splitlines()[0]=='AMBIT_NET_STARTED|812|7|0'
    assert result.stdout.splitlines()[-1]=='AMBIT_NET_FINISHED|812|7|0'
    assert len(controls.read_network_witnesses(result.stdout,repeated=True))==controls.NETWORK_BACKGROUND_ROUNDS


def continuation_sources():
    from tests.ambit.test_production_operation_normalizer import process_stream,projection
    from tests.ambit.test_successful_exec_arguments import stream
    from tests.ambit.test_filesystem_sensor_abi import raw_record
    from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
    process=list(process_stream()); native=list(stream())
    process[2]=replace(process[2],event=replace(process[2].event,filename=b'/usr/bin/true'))
    native[1]=replace(native[1],filename=b'/usr/bin/true')
    raw=encode_filesystem_open_record(replace(raw_record(),entry_boot_ns=2001,object_boot_ns=2002,
                    exit_boot_ns=2003,uid=1001))
    return tuple(process),tuple(native),raw,dict(session_id=projection().run_id)


def test_post_fault_continuation_requires_paired_execution_and_real_file_record():
    process,native,raw,binding=continuation_sources()
    report=controls.audit_post_fault_recording(process,native,raw,binding=binding,
        signal_boot_ns=1900,stopped_boot_ns=3000,work_uid=1001)
    assert report['paired_execs_after_signal']==1
    assert report['filesystem_records_after_signal']==1
    assert report['workflow_membership_established'] is False


@pytest.mark.parametrize('fault',['before-fault','foreign-user','missing-exec','missing-file','truncated-file'])
def test_exit_zero_or_unrelated_old_records_cannot_prove_post_fault_recording(fault):
    process,native,raw,binding=continuation_sources()
    when=1900; uid=1001
    if fault=='before-fault': when=2500
    elif fault=='foreign-user': uid=9999
    elif fault=='missing-exec': native=(native[0],replace(native[1],filename=b'/different'),native[2])
    elif fault=='missing-file': raw=b''
    else: raw=raw[:-1]
    with pytest.raises(ValueError):
        controls.audit_post_fault_recording(process,native,raw,binding=binding,
            signal_boot_ns=when,stopped_boot_ns=3000,work_uid=uid)


@pytest.mark.parametrize('channel',CHANNELS)
def test_playbook_renders_exactly_one_explicit_network_fault_role(channel):
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    path=Path(controls.__file__).parent.parent/'slurm_observer_native_qualification_v01.yml'
    play=yaml.safe_load(path.read_text())[0]
    task=next(t for t in play['tasks'] if t.get('name')=='Run the bounded actual Slurm controls and always inspect rollback')['block'][0]
    environment=NativeEnvironment(); environment.filters['bool']=bool
    argv=environment.from_string(task['ansible.builtin.command']['argv']).render(
        observer_driver_arguments=['driver'],observer_capture_arguments=['--capture-passive'],
        observer_network_actor_controls=False,observer_network_failure_role=channel)
    assert argv==['driver','--capture-passive','--network-failure-role',channel]


@pytest.mark.parametrize('mode',['disabled','healthy','filesystem',*CHANNELS])
@pytest.mark.parametrize('outcome',['correct','missing','false','wrong-mode','wrong-role','false-clean'])
def test_final_playbook_gate_requires_the_selected_control_result(mode,outcome):
    """Evaluate the real final assertion, including the previously omitted fault path."""
    import yaml
    from jinja2.nativetypes import NativeEnvironment
    path=Path(controls.__file__).parent.parent/'slurm_observer_native_qualification_v01.yml'
    play=yaml.safe_load(path.read_text())[0]
    task=next(t for t in play['tasks'] if t.get('name')==
              'Require native hook controls and verified rollback without claiming full observation')
    expression=next(value for value in task['ansible.builtin.assert']['that']
                    if 'filesystem_failure_qualified' in value)
    field=('filesystem_failure_qualified' if mode=='filesystem' else
           'network_failure_qualified' if mode in CHANNELS else 'passive_prearming_qualified')
    report={field:True,'network_failure_role':mode,'network_failed_source_complete':False}
    if outcome=='missing': report.pop(field)
    elif outcome=='false': report[field]=False
    elif outcome=='wrong-mode':
        report.pop(field); report.update(filesystem_failure_qualified=field!='filesystem_failure_qualified',
            network_failure_qualified=field!='network_failure_qualified',
            passive_prearming_qualified=field!='passive_prearming_qualified')
    elif outcome=='wrong-role': report['network_failure_role']='foreign'
    elif outcome=='false-clean': report['network_failed_source_complete']=True
    environment=NativeEnvironment()
    environment.filters.update(bool=bool,from_json=json.loads)
    result=environment.from_string('{{ '+expression+' }}').render(
        observer_capture_passive=mode!='disabled',observer_filesystem_failure=mode=='filesystem',
        observer_network_failure_role=mode if mode in CHANNELS else '',
        observer_execution={'stdout':json.dumps(report)})
    expected=(mode=='disabled' or (outcome=='correct') or
              (outcome in ('wrong-role','false-clean') and mode not in CHANNELS))
    assert result is expected


def seal_inventory(root):
    paths=sorted(p for p in root.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
    manifest=root/'SHA256SUMS'
    if manifest.exists(): manifest.chmod(0o600)
    manifest.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(root).as_posix()+'\n' for p in paths))
    manifest.chmod(0o400)


def capture_inventory(root,channel):
    # Integrity fixtures only. These are not semantic native sensor records.
    names=['profile.json','binding.json','terminal.json','process/events.jsonl','success/events.jsonl',
           'filesystem/context.jsonl','filesystem/filesystem.raw','filesystem/runtime-provenance.json',
           'filesystem/collector-terminal.json']
    for role in CHANNELS:
        names.extend(role+'/'+name for name in ('context.jsonl','events.raw','collector.stderr'))
        if role!=channel: names.append(role+'/terminal.json')
    for name in names:
        path=root/name; path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b'integrity fixture only\n'); path.chmod(0o400)
    seal_inventory(root)


@pytest.mark.parametrize('channel',CHANNELS)
def test_only_the_killed_recorder_can_lack_its_terminal_and_inventory_is_read_only(tmp_path,channel):
    capture_inventory(tmp_path,channel)
    before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in tmp_path.rglob('*') if p.is_file()}
    controls.verify_capture_files(tmp_path,failed_network_channel=channel,trusted_uid=os.geteuid())
    assert before=={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in tmp_path.rglob('*') if p.is_file()}
    with pytest.raises(ValueError):
        controls.verify_capture_files(tmp_path,trusted_uid=os.geteuid())


@pytest.mark.parametrize('fault',['false-terminal','missing-peer','changed-bytes','path-traversal'])
def test_fault_inventory_exception_does_not_waive_other_integrity_checks(tmp_path,fault):
    capture_inventory(tmp_path,'network-transfer')
    if fault=='false-terminal':
        (tmp_path/'network-transfer/terminal.json').write_bytes(b'false clean terminal')
        seal_inventory(tmp_path)
    elif fault=='missing-peer':
        (tmp_path/'network-connect/terminal.json').unlink(); seal_inventory(tmp_path)
    elif fault=='changed-bytes':
        path=tmp_path/'network-connect/events.raw'; path.chmod(0o600); path.write_bytes(b'changed')
    else:
        path=tmp_path/'SHA256SUMS'; path.chmod(0o600)
        path.write_text('a'*64+'  ../outside\n'); path.chmod(0o400)
    with pytest.raises(ValueError):
        controls.verify_capture_files(tmp_path,failed_network_channel='network-transfer',trusted_uid=os.geteuid())


@pytest.mark.parametrize('flags',[[],['--capture-passive','--filesystem-failure'],
                                  ['--capture-passive','--network-actors']])
def test_incompatible_fault_modes_fail_before_any_root_or_signal_operation(monkeypatch,flags):
    argv=['driver','--id','obsh-test','--plugin','/unused','--plugin-sha256','a'*64,
          '--runtime','/unused','--runtime-sha256','b'*64,'--slurm-config-uid','0','--slurm-config-gid','0',
          '--network-failure-role','network-transfer',*flags]
    monkeypatch.setattr(sys,'argv',argv)
    with pytest.raises(ValueError): controls.main()
