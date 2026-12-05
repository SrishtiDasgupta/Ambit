"""Real native-schema replay must still satisfy independent control witnesses."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path

import pytest

from tests.ambit.test_slurm_observer_native_qualification import controls,kernel_sources,filesystem_sources,reseal_notice
from tests.ambit.test_observer_reconstructed_audit import reconstructed,seal,CAPTURE_PIN
from tests.ambit.test_observer_source_health import encoded


def dataset(tmp_path, *, filesystem_capacity=262144):
    from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record
    from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream
    from src.ambit.storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record,encode_filesystem_sensor_record
    from src.ambit.filesystem_sensor_abi import decode_filesystem_open_record,encode_filesystem_open_record,FILESYSTEM_SENSOR_RECORD_BYTES_V01
    root,_=reconstructed(tmp_path)
    profile=json.loads((root/'capture-profile.json').read_bytes())
    if filesystem_capacity != 262144:
        profile['filesystem_ring_capacity_bytes'] = filesystem_capacity
    binding=json.loads((root/'capture-binding.json').read_bytes())
    terminal=json.loads((root/'capture-terminal.json').read_bytes())
    _,_,process,success,notice=kernel_sources()
    pc=replace(process[0],node_name=binding['source_host'],boot_id=binding['boot_id'],
        cluster_name=profile['cluster_name'],collector_pid=binding['collector_pids']['process'],
        sensor_binary_sha256=profile['process_collector_sha256'],target_cgroup_id=binding['target_cgroup_id'],
        target_cgroup_path=profile['capture_cgroup'])
    process=(pc,*process[1:])
    sc=replace(success[0],source_host=pc.node_name,boot_id=pc.boot_id,target_cgroup_id=pc.target_cgroup_id,
        target_cgroup_path=pc.target_cgroup_path,scope_match='target_and_descendants')
    success=(sc,*success[1:])
    binding.update(session_id=sc.run_id,producer_instance_id=sc.producer_instance_id,collectors_ready_boottime_ns=1100)
    terminal.update(session_id=sc.run_id,capture_stopped_boottime_ns=5000)
    notice.update(source_host=pc.node_name,boot_id=pc.boot_id)
    reseal_notice(notice)
    _,_,fc_bytes,raw,end,_,witness=filesystem_sources()
    fc=replace(decode_filesystem_sensor_record(fc_bytes),node_name=pc.node_name,boot_id=pc.boot_id,
        cluster_name=pc.cluster_name,collector_pid=binding['collector_pids']['filesystem'],
        sensor_binary_sha256=profile['filesystem_collector_sha256'],target_cgroup_id=pc.target_cgroup_id,
        target_cgroup_path=pc.target_cgroup_path, ring_buffer_capacity_bytes=filesystem_capacity)
    binding['filesystem_sensor_instance_id']=fc.sensor_instance_id
    moved=[]
    for index,offset in enumerate(range(0,len(raw),FILESYSTEM_SENSOR_RECORD_BYTES_V01)):
        observed=decode_filesystem_open_record(raw[offset:offset+FILESYSTEM_SENSOR_RECORD_BYTES_V01])
        shift=2050+index*10-observed.entry_boot_ns
        moved.append(encode_filesystem_open_record(replace(observed,pid=200,tgid=200,cgroup_id=4182,
            uid=process[3].common.uid,gid=process[3].common.gid,
            entry_boot_ns=observed.entry_boot_ns+shift,exit_boot_ns=observed.exit_boot_ns+shift,
            object_boot_ns=observed.object_boot_ns+shift if observed.object_enriched else 0)))
    raw=b''.join(moved)
    changes={'capture-profile.json':encoded(profile),'capture-binding.json':encoded(binding),
        'capture-terminal.json':encoded(terminal),
        'process/events.jsonl':b''.join(encode_process_sensor_record(item) for item in process),
        'success/events.jsonl':encode_trusted_successful_exec_stream(success),
        'filesystem/context.jsonl':encode_filesystem_sensor_record(fc),
        'filesystem/filesystem.raw':raw,'filesystem/collector-terminal.json':encoded(end)}
    replay=json.loads((root/'replay.json').read_bytes())
    for channel in ('process','success','filesystem'):
        item=replay['sources'][channel];data=changes[item['raw_path']]
        item['native_bytes']=len(data)
        item['record_count']=len(data.splitlines()) if channel!='filesystem' else len(data)//FILESYSTEM_SENSOR_RECORD_BYTES_V01
    changes['replay.json']=encoded(replay)
    for name,data in changes.items():
        path=root/name;path.chmod(0o600);path.write_bytes(data);path.chmod(0o400)
    return root,seal(root),profile,binding,notice,witness


@pytest.mark.parametrize('capacity', [262144, 4194304, 64 << 20, 128 << 20])
def test_archived_control_replay_retains_independent_process_and_file_checks(tmp_path, capacity):
    root,pin,profile,binding,notice,witness=dataset(tmp_path, filesystem_capacity=capacity)
    inputs=controls.load_archived_calibration_inputs(root,replay_pin=pin,capture_pin=CAPTURE_PIN,
        health_output=tmp_path/'health.json',trusted_uid=os.geteuid())
    kernel=controls.audit_kernel_capture(profile,binding,inputs['process'],inputs['success'],[notice],job=812)
    fs=controls.audit_filesystem_capture(profile,binding,inputs['payloads']['filesystem/context.jsonl'],
        inputs['payloads']['filesystem/filesystem.raw'],inputs['payloads']['filesystem/collector-terminal.json'],kernel,witness)
    assert kernel['rank_executions_verified']==1
    assert fs['successful_opens_verified']==fs['denied_attempts_verified']==fs['failed_attempts_verified']==1
    assert inputs['source_health']['all_sources_clean'] is True
    with pytest.raises(ValueError,match='no callback-selected'):
        controls.audit_kernel_capture(profile,binding,inputs['process'],inputs['success'],[],job=812)
    foreign=dict(witness,allowed=dict(witness['allowed'],inode=witness['allowed']['inode']+1))
    with pytest.raises(ValueError,match='known filesystem controls'):
        controls.audit_filesystem_capture(profile,binding,inputs['payloads']['filesystem/context.jsonl'],
            inputs['payloads']['filesystem/filesystem.raw'],inputs['payloads']['filesystem/collector-terminal.json'],kernel,foreign)


def test_bad_archive_source_does_not_reach_native_control_claims(tmp_path):
    root,pin,*_=dataset(tmp_path)
    path=root/'filesystem/filesystem.raw';path.chmod(0o600)
    path.write_bytes(b'\0'*path.stat().st_size);path.chmod(0o400)
    with pytest.raises(ValueError,match='archived native sources are not clean'):
        controls.load_archived_calibration_inputs(root,replay_pin=seal(root),capture_pin=CAPTURE_PIN,
            health_output=tmp_path/'health.json',trusted_uid=os.geteuid())
    assert json.loads((tmp_path/'health.json').read_bytes())['all_sources_clean'] is False


def test_reviewed_notice_only_baseline_is_exact_and_unknown_site_configuration_is_refused():
    from src.ambit.slurm_observer_deployment import optional_stack
    candidate=optional_stack(Path('/opt/ambit/slurm-observer')/('a'*64)/'observer.so')
    assert controls.verify_reviewed_baseline(candidate,hashlib.sha256(candidate).hexdigest())==candidate
    assert controls.verify_reviewed_baseline(controls.LEGACY_STACK,controls.LEGACY_SHA256)==controls.LEGACY_STACK
    for payload,pin in ((candidate,'0'*64),(candidate+b'required /site/enforcement.so\n',hashlib.sha256(candidate+b'required /site/enforcement.so\n').hexdigest())):
        with pytest.raises(ValueError):controls.verify_reviewed_baseline(payload,pin)
    foreign=candidate.replace(b'/run/ambit-slurm-observer/s',b'/run/other/s')
    with pytest.raises(ValueError):controls.verify_reviewed_baseline(foreign,hashlib.sha256(foreign).hexdigest())


def test_continuous_candidate_profile_is_complete_pinned_and_does_not_modify_installed_selection(tmp_path):
    from tests.ambit.test_slurm_observer_continuous_capture import executable_sources
    profile=executable_sources(tmp_path)
    profile.update(cluster_name='white-lion',capture_cgroup='/sys/fs/cgroup')
    from src.ambit.slurm_observer_capture import _ROLES
    for role in _ROLES:
        Path(profile[role]).chmod(0o444 if role.endswith('_bpf') else 0o555)
    path=tmp_path/'continuous-profile.json'
    data=encoded(profile);path.write_bytes(data);path.chmod(0o444)
    pin=hashlib.sha256(data).hexdigest()
    assert controls.load_continuous_calibration_profile(path,pin,assets=tmp_path,
        trusted_uid=os.geteuid())==profile
    assert path.read_bytes()==data
    with pytest.raises(ValueError,match='unsafe or changed'):
        controls.load_continuous_calibration_profile(path,'0'*64,assets=tmp_path,trusted_uid=os.geteuid())
    profile['capture_cgroup']='/some/other/scope'
    path.chmod(0o600);path.write_bytes(encoded(profile));path.chmod(0o444)
    with pytest.raises(ValueError,match='unsupported continuous calibration scope'):
        controls.load_continuous_calibration_profile(path,hashlib.sha256(path.read_bytes()).hexdigest(),
            assets=tmp_path,trusted_uid=os.geteuid())


@pytest.mark.parametrize('extra',[['--filesystem-failure'],['--network-failure-role','network-transfer'],
    ['--network-inputs','/unused','--network-inputs-sha256','a'*64]])
def test_unsupported_continuous_fault_or_mixed_inputs_are_refused_before_native_actions(monkeypatch,extra):
    argv=['qualification.py','--id','obsh-fixture','--plugin','/unused/observer.so',
        '--plugin-sha256','a'*64,'--runtime','/unused/runtime.pyz','--runtime-sha256','b'*64,
        '--slurm-config-uid','128','--slurm-config-gid','128','--capture-passive',
        '--continuous-profile','/unused/continuous-profile.json','--continuous-profile-sha256','c'*64,*extra]
    monkeypatch.setattr('sys.argv',argv)
    with pytest.raises(ValueError,match='clean complete profile without mixed overrides'):
        controls.main()


def test_ansible_continuous_copy_emits_canonical_json_with_a_physical_record_terminator(tmp_path):
    import yaml
    from jinja2 import Environment, StrictUndefined
    from tests.ambit.test_slurm_observer_continuous_capture import executable_sources
    from src.ambit.slurm_observer_capture import decode_capture_profile

    play = yaml.safe_load((Path(__file__).resolve().parents[2] /
        'deploy/ansible/slurm_observer_native_qualification_v01.yml').read_text())[0]
    task = next(t for t in play['tasks'] if t['name'] ==
        'Stage the complete explicitly selected continuous calibration profile')
    template = task['ansible.builtin.copy']['content']
    # Ansible preserved the escaped terminator in the original expression.
    # A physical YAML terminator is independent of expression escape handling.
    assert template.endswith('\n'), 'copy content needs a physical JSON record terminator'
    environment = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
    environment.filters['to_json'] = json.dumps
    profile = executable_sources(tmp_path)
    payload = environment.from_string(template).render(
        observer_control_continuous_profile=profile).encode()
    assert payload == encoded(profile)
    assert decode_capture_profile(payload) == profile
    with pytest.raises(ValueError, match='invalid passive capture profile'):
        decode_capture_profile(payload[:-1] + b'\\n')


def test_ansible_continuous_arguments_are_pinned_and_legacy_selection_remains_unchanged():
    import yaml
    from jinja2 import StrictUndefined
    from jinja2.nativetypes import NativeEnvironment
    play=yaml.safe_load((Path(__file__).resolve().parents[2]/'deploy/ansible/slurm_observer_native_qualification_v01.yml').read_text())[0]
    fact=next(t['ansible.builtin.set_fact'] for t in play['tasks'] if t['name']=='Select the explicit passive-capture test mode')
    environment=NativeEnvironment(undefined=StrictUndefined);environment.filters['bool']=bool
    context=dict(observer_capture_passive=True,observer_filesystem_failure=False,
        observer_control_assets='/opt/candidate',observer_control_filesystem_bpf_source='',
        observer_control_filesystem_collector_source='',observer_network_input_stat={'stat':{'checksum':'a'*64}})
    render=environment.from_string(fact['observer_capture_arguments'])
    assert render.render(context)==['--capture-passive','--network-inputs','/opt/candidate/network-inputs.json',
        '--network-inputs-sha256','a'*64]
    context.update(observer_control_continuous_profile={'schema_version':'ambit.slurm-observer-capture-profile/v0.4'},
        observer_continuous_profile_stat={'stat':{'checksum':'b'*64}})
    assert render.render(context)==['--capture-passive','--continuous-profile','/opt/candidate/continuous-profile.json',
        '--continuous-profile-sha256','b'*64]
