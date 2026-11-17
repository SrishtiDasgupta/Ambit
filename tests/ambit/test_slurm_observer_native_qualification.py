"""Exercise actual file transitions and hostile native qualification receipts.

These tests do not claim a Slurm launch occurred. The documented native run must
execute the same driver against Slurm and independently produced task output.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from dataclasses import replace

import pytest


DRIVER = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/slurm_observer_native_qualification_v01.py'
spec = importlib.util.spec_from_file_location('observer_native_controls', DRIVER)
controls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controls)


def test_candidate_filesystem_bpf_is_pinned_without_changing_installed_profile(tmp_path):
    candidate = tmp_path / 'filesystem_open_v01.bpf.o'
    payload = b'candidate BPF fixture, not a qualified kernel object'
    candidate.write_bytes(payload)
    candidate.chmod(0o444)
    pin = hashlib.sha256(payload).hexdigest()
    installed = {'filesystem_bpf': '/opt/installed/filesystem.bpf.o', 'filesystem_bpf_sha256': 'a'*64}
    selected, receipt = controls.bind_filesystem_candidate(installed, candidate=candidate,
        pin=pin, assets=tmp_path, trusted_uid=os.geteuid())
    assert installed['filesystem_bpf'] == '/opt/installed/filesystem.bpf.o'
    assert selected == {'filesystem_bpf': str(candidate), 'filesystem_bpf_sha256': pin}
    assert receipt['installed_sha256'] == 'a'*64
    assert receipt['candidate_sha256'] == pin
    assert receipt['installed_profile_changed'] is False


@pytest.mark.parametrize('fault', ['wrong-hash', 'missing-hash', 'missing-path', 'wrong-path',
                                  'writable', 'owner-writable', 'symlink', 'hardlink'])
def test_candidate_filesystem_bpf_rejects_unbound_or_unsafe_inputs(tmp_path, fault):
    candidate = tmp_path / 'filesystem_open_v01.bpf.o'
    payload = b'candidate fixture'
    candidate.write_bytes(payload)
    candidate.chmod(0o444)
    pin = hashlib.sha256(payload).hexdigest()
    if fault == 'wrong-hash':
        pin = 'f'*64
    elif fault == 'missing-hash':
        pin = None
    elif fault == 'missing-path':
        candidate = None
    elif fault == 'wrong-path':
        other = tmp_path / 'other.bpf.o'
        candidate.rename(other)
        candidate = other
    elif fault == 'writable':
        candidate.chmod(0o666)
    elif fault == 'owner-writable':
        candidate.chmod(0o644)
    elif fault == 'symlink':
        actual = tmp_path / 'actual'
        candidate.rename(actual)
        candidate.symlink_to(actual)
    else:
        os.link(candidate, tmp_path / 'alias')
    with pytest.raises((ValueError, OSError)):
        controls.bind_filesystem_candidate({'filesystem_bpf': '/old', 'filesystem_bpf_sha256': 'a'*64},
            candidate=candidate, pin=pin, assets=tmp_path, trusted_uid=os.geteuid())


def test_no_filesystem_candidate_preserves_installed_selection():
    installed = {'filesystem_bpf': '/old', 'filesystem_bpf_sha256': 'a'*64}
    selected, receipt = controls.bind_filesystem_candidate(installed, candidate=None, pin=None, assets=Path('/opt/test'))
    assert selected == installed
    assert selected is not installed
    assert receipt is None


def test_recorder_diagnostics_retain_failures_read_only_and_do_not_follow_aliases(tmp_path):
    capture = tmp_path / 'passive'
    capture.mkdir()
    terminal = capture / 'terminal.json'
    terminal.write_text(json.dumps({'capture_lifecycle_complete':False, 'collector_exit_codes':{'network-transfer':1}}))
    directory = capture / 'network-transfer'
    directory.mkdir()
    source_terminal = directory / 'terminal.json'
    source_terminal.write_text(json.dumps({'abi_records_rejected':1, 'runtime_status':76}))
    stderr = directory / 'collector.stderr'
    stderr.write_bytes(b'rejected_record_hex=0102\n')
    original = {p:(p.read_bytes(),p.stat().st_mtime_ns) for p in (terminal,source_terminal,stderr)}
    other = capture / 'network-connect'
    other.mkdir()
    foreign = tmp_path / 'foreign'
    foreign.write_bytes(b'not a trusted source log')
    (other / 'collector.stderr').symlink_to(foreign)
    result = controls.recorder_diagnostics(capture, trusted_uid=os.geteuid())
    assert result['terminal']['capture_lifecycle_complete'] is False
    assert result['sources']['network-transfer']['terminal']['abi_records_rejected'] == 1
    assert result['sources']['network-transfer']['stderr_tail'] == 'rejected_record_hex=0102\n'
    assert 'diagnostic_error' in result['sources']['network-connect']
    assert 'not a trusted source log' not in json.dumps(result)
    for path,(content,mtime) in original.items():
        assert (path.read_bytes(),path.stat().st_mtime_ns) == (content,mtime)


def staged_network_inputs(tmp_path):
    producers = {}
    for role in ('dns', 'socket-connect-shutdown', 'socket-lifecycle-transfer'):
        declared = {}
        for field, suffix, mode in (('collector','.collector',0o555), ('bpf_object','.bpf.o',0o444)):
            path = tmp_path / (role + suffix)
            payload = (role + field + ' non-native fixture').encode()
            path.write_bytes(payload)
            path.chmod(mode)
            declared[field] = str(path)
            declared[field+'_sha256'] = hashlib.sha256(payload).hexdigest()
        producers[role] = declared
    return {'dns_server_port':53, 'producers':producers}


def test_network_candidates_require_explicit_full_role_set_and_preserve_installed_inputs(tmp_path):
    inputs = staged_network_inputs(tmp_path)
    original = {'cluster_name':'white-lion'}
    selected = controls.bind_network_candidates(original, inputs, assets=tmp_path, trusted_uid=os.geteuid())
    assert original == {'cluster_name':'white-lion'}
    assert selected['dns_server_port'] == 53
    assert selected['network_dns_collector'] == inputs['producers']['dns']['collector']
    assert selected['network_lifecycle_transfer_bpf_sha256'] == inputs['producers']['socket-lifecycle-transfer']['bpf_object_sha256']


def test_playbook_network_inventory_and_command_bind_the_actual_candidate_roles(tmp_path):
    import yaml
    NativeEnvironment = pytest.importorskip('jinja2.nativetypes').NativeEnvironment
    inputs = staged_network_inputs(tmp_path)
    play = yaml.safe_load((DRIVER.parent.parent / 'slurm_observer_native_qualification_v01.yml').read_text())[0]
    def fact(name):
        return next(task['ansible.builtin.set_fact'] for task in play['tasks'] if task.get('name') == name)
    environment = NativeEnvironment()
    environment.filters['combine'] = lambda left,right: {**left,**right}
    environment.filters['to_json'] = json.dumps
    environment.filters['bool'] = bool
    context = dict(observer_effective_artifacts=[], observer_network_local_producers={},
        observer_control_assets=str(tmp_path), observer_network_dns_port=53)
    declaration = fact('Bind network artifacts to exact root-local producer roles')
    for role, producer in inputs['producers'].items():
        context['item'] = {'key':role, 'value':dict(collector_source=producer['collector'],
            collector_sha256=producer['collector_sha256'], bpf_source=producer['bpf_object'],
            bpf_sha256=producer['bpf_object_sha256'])}
        updates = {key:environment.from_string(value).render(context) for key,value in declaration.items()}
        context.update(updates)
    assert len(context['observer_effective_artifacts']) == 6
    assert {item['destination'] for item in context['observer_effective_artifacts']} == {
        role+suffix for role in inputs['producers'] for suffix in ('.collector','.bpf.o')}
    payload = environment.from_string(fact('Bind the exact operator network input bytes')['observer_network_payload']).render(context)
    decoded = json.loads(payload) if isinstance(payload, str) else payload
    assert decoded == inputs
    controls.bind_network_candidates({}, decoded, assets=tmp_path, trusted_uid=os.geteuid())
    pin = hashlib.sha256(json.dumps(decoded).encode()).hexdigest()
    context.update(observer_capture_passive=True, observer_filesystem_failure=False,
        observer_control_filesystem_bpf_source='', observer_network_input_stat={'stat':{'checksum':pin}})
    argv = environment.from_string(fact('Select the explicit passive-capture test mode')['observer_capture_arguments']).render(context)
    assert argv == ['--capture-passive', '--network-inputs', str(tmp_path/'network-inputs.json'),
                    '--network-inputs-sha256', pin]


@pytest.mark.parametrize('fault', ['missing-role', 'extra-role', 'subject-pid', 'bad-port', 'wrong-hash',
                                  'foreign-path', 'symlink', 'writable'])
def test_network_candidate_admission_rejects_ambiguous_or_changed_inputs(tmp_path, fault):
    inputs = staged_network_inputs(tmp_path)
    dns = inputs['producers']['dns']
    if fault == 'missing-role':
        del inputs['producers']['dns']
    elif fault == 'extra-role':
        inputs['producers']['inferred-network'] = dns
    elif fault == 'subject-pid':
        inputs['subject_pid'] = 123
    elif fault == 'bad-port':
        inputs['dns_server_port'] = True
    elif fault == 'wrong-hash':
        dns['bpf_object_sha256'] = 'f'*64
    elif fault == 'foreign-path':
        dns['collector'] = '/opt/old/collector'
    elif fault == 'symlink':
        path = Path(dns['bpf_object'])
        real = tmp_path / 'actual'
        path.rename(real)
        path.symlink_to(real)
    else:
        Path(dns['collector']).chmod(0o777)
    with pytest.raises((ValueError, OSError)):
        controls.bind_network_candidates({}, inputs, assets=tmp_path, trusted_uid=os.geteuid())


def test_filesystem_failure_receipt_requires_failed_source_and_surviving_peers():
    terminal = dict(setup_ready=True, capture_lifecycle_complete=False, measurement_complete=False,
        collector_exit_codes={'process':0, 'success':0, 'filesystem':-9,
            'network-dns':0, 'network-connect':0, 'network-transfer':0},
        collector_failures={'filesystem':{'returncode':-9, 'reason':'collector-exited-before-session-stop'}},
        errors=[], budget_exceeded=False, stop_reason='requested',
        source_semantic_verification='pending-independent-replay')
    controls.audit_filesystem_failure(terminal)
    for key, value in [('measurement_complete', True), ('capture_lifecycle_complete', True),
                       ('collector_exit_codes', {'process':-9, 'success':0, 'filesystem':-9}),
                       ('collector_failures', {}), ('budget_exceeded', True), ('errors', [{'detail':'other failure'}])]:
        with pytest.raises(ValueError):
            controls.audit_filesystem_failure(dict(terminal, **{key:value}))


@pytest.mark.skipif(not hasattr(os, 'pidfd_open'), reason='actual Linux pidfd signalling required')
@pytest.mark.parametrize('target_case', ['owned', 'foreign-parent', 'wrong-command', 'wrong-uid'])
def test_recorder_fault_targets_a_verified_owned_process_only(tmp_path, target_case):
    import shutil
    import subprocess
    import signal
    compiler = shutil.which('cc')
    if compiler is None or not hasattr(signal, 'pidfd_send_signal'):
        pytest.skip('Linux compiler and pidfd_send_signal required')
    source = tmp_path / 'collector.c'
    source.write_text('#include <unistd.h>\n#include <stdio.h>\nint main(void) { puts("ready"); fflush(stdout); for (;;) pause(); }\n')
    executable = tmp_path / 'collector'
    subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    str(source), '-o', str(executable)], check=True)
    executable.chmod(0o555)
    prefix = [str(executable), 'bounded-producer-fixture']
    child = subprocess.Popen(prefix + ['3'], stdout=subprocess.PIPE)
    try:
        assert child.stdout.readline() == b'ready\n'
        if target_case != 'owned':
            with pytest.raises(ValueError, match='ownership'):
                controls.kill_owned_collector(child.pid,
                    owner_pid=os.getpid() + (1 if target_case == 'foreign-parent' else 0),
                    expected_prefix=prefix + (['foreign-argument'] if target_case == 'wrong-command' else []),
                    trusted_uid=os.geteuid() + (1 if target_case == 'wrong-uid' else 0))
            assert child.poll() is None
        else:
            receipt = controls.kill_owned_collector(child.pid, owner_pid=os.getpid(),
                expected_prefix=prefix, trusted_uid=os.geteuid())
            assert child.wait(timeout=3) == -signal.SIGKILL
            assert receipt['pidfd_target_verified'] is True
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=3)


def test_exact_stack_transition_and_restore_uses_real_files(tmp_path):
    target = tmp_path / 'plugstack.conf'
    target.write_bytes(controls.LEGACY_STACK)
    target.chmod(0o444)
    candidate = b'optional /opt/observer.so notice-socket=/run/observer/s\n'
    controls.replace_stack(target, controls.LEGACY_STACK, candidate, owner=os.geteuid())
    assert target.read_bytes() == candidate
    assert target.stat().st_mode & 0o777 == 0o444
    controls.replace_stack(target, candidate, controls.LEGACY_STACK, owner=os.geteuid())
    assert target.read_bytes() == controls.LEGACY_STACK
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize('substitution', ['changed', 'symlink', 'hardlink', 'writable'])
def test_stack_transition_refuses_unreviewed_boundary_without_overwrite(tmp_path, substitution):
    original = tmp_path / 'original'
    original.write_bytes(controls.LEGACY_STACK)
    original.chmod(0o444)
    target = tmp_path / 'plugstack.conf'
    if substitution == 'symlink':
        target.symlink_to(original)
    elif substitution == 'hardlink':
        os.link(original, target)
    else:
        target.write_bytes(b'include /etc/site/required.conf\n' if substitution == 'changed'
                           else controls.LEGACY_STACK)
        target.chmod(0o644 if substitution == 'writable' else 0o444)
    before = target.read_bytes()
    with pytest.raises(ValueError):
        controls.replace_stack(target, controls.LEGACY_STACK, b'# temporary\n', owner=os.geteuid())
    assert target.read_bytes() == before
    assert original.read_bytes() == controls.LEGACY_STACK


def test_rollback_refuses_to_clobber_a_concurrent_administrative_change(tmp_path):
    target = tmp_path / 'plugstack.conf'
    candidate = b'optional /opt/observer.so notice-socket=/run/observer/s\n'
    target.write_bytes(candidate)
    target.chmod(0o444)
    foreign = b'required /opt/site/changed-by-administrator.so\n'
    target.chmod(0o600)
    target.write_bytes(foreign)
    target.chmod(0o444)
    with pytest.raises(ValueError):
        controls.replace_stack(target, candidate, controls.LEGACY_STACK, owner=os.geteuid())
    assert target.read_bytes() == foreign


def test_preallocation_path_check_reports_the_actual_rejected_parent(tmp_path):
    parent = tmp_path / 'site-slurm'
    parent.mkdir(mode=0o700)
    target = parent / 'plugstack.conf'
    target.write_bytes(controls.LEGACY_STACK)
    target.chmod(0o444)
    parent.chmod(0o770)
    try:
        with pytest.raises(ValueError, match='unsafe plugstack ancestry') as rejected:
            controls.check_stack_ancestry(target, owner=os.geteuid())
        assert str(parent) in str(rejected.value)
        assert '0770' in str(rejected.value)
        assert target.read_bytes() == controls.LEGACY_STACK
    finally:
        parent.chmod(0o700)


def test_preallocation_path_check_does_not_silently_follow_a_parent_alias(tmp_path):
    actual = tmp_path / 'actual'
    actual.mkdir(mode=0o700)
    target = actual / 'plugstack.conf'
    target.write_bytes(controls.LEGACY_STACK)
    target.chmod(0o444)
    alias = tmp_path / 'alias'
    alias.symlink_to(actual, target_is_directory=True)
    with pytest.raises(ValueError, match='unsafe plugstack ancestry') as rejected:
        controls.check_stack_ancestry(alias / 'plugstack.conf', owner=os.geteuid())
    assert str(alias) in str(rejected.value)
    assert target.read_bytes() == controls.LEGACY_STACK


def test_reviewed_service_parent_is_an_exact_path_and_metadata_binding(tmp_path):
    parent = tmp_path / 'service-config'
    parent.mkdir(mode=0o755)
    parent.chmod(0o755)
    target = parent / 'plugstack.conf'
    target.write_bytes(controls.LEGACY_STACK)
    target.chmod(0o444)
    trusted = {parent: (os.geteuid(), os.getegid(), 0o755)}
    controls.check_stack_ancestry(target, owner=os.geteuid(), trusted_parents=trusted)
    candidate = b'optional /opt/observer.so notice-socket=/run/observer/s\n'
    controls.replace_stack(target, controls.LEGACY_STACK, candidate,
                           owner=os.geteuid(), trusted_parents=trusted)
    controls.replace_stack(target, candidate, controls.LEGACY_STACK,
                           owner=os.geteuid(), trusted_parents=trusted)
    assert target.read_bytes() == controls.LEGACY_STACK
    # An explicit reviewed binding must match even if the general owner check
    # would otherwise accept this same parent.
    with pytest.raises(ValueError, match='unsafe plugstack ancestry'):
        controls.check_stack_ancestry(target, owner=os.geteuid(),
                                     trusted_parents={parent: (os.geteuid() + 1, os.getegid(), 0o755)})
    parent.chmod(0o775)
    try:
        with pytest.raises(ValueError, match='unsafe plugstack ancestry'):
            controls.replace_stack(target, controls.LEGACY_STACK, candidate,
                                   owner=os.geteuid(), trusted_parents=trusted)
        assert target.read_bytes() == controls.LEGACY_STACK
    finally:
        parent.chmod(0o755)


def test_reviewed_parent_does_not_authorize_a_writable_parent_or_alias(tmp_path):
    parent = tmp_path / 'service-config'
    parent.mkdir(mode=0o775)
    parent.chmod(0o775)
    with pytest.raises(ValueError, match='unsafe plugstack ancestry'):
        controls.check_stack_ancestry(parent / 'plugstack.conf', owner=os.geteuid(),
                                     trusted_parents={parent: (os.geteuid(), os.getegid(), 0o775)})
    parent.chmod(0o755)
    alias = tmp_path / 'alias'
    alias.symlink_to(parent, target_is_directory=True)
    with pytest.raises(ValueError, match='unsafe plugstack ancestry'):
        controls.check_stack_ancestry(alias / 'plugstack.conf', owner=os.geteuid(),
                                     trusted_parents={alias: (os.geteuid(), os.getegid(), 0o777)})


def task_output():
    return 'AMBIT_OBSERVER_WORK|812|3|0|node4\nAMBIT_OBSERVER_WORK|812|3|1|node4\n'


def receipt(rank):
    notice = dict(schema_version='ambit.slurm-observer-notice/v0.1', action='rank-entry',
                  job_id=812, step_id=3, local_task_id=rank, global_task_id=rank,
                  task_pid=400 + rank, emitter_pid=400 + rank, notice_sequence=1,
                  callback_ns=100, clock_kind='boottime', argv_status='complete',
                  argv_hex=[x.encode().hex() for x in ['/bin/sh', '-c', controls.WORK]],
                  locally_queued_before=0, dropped_or_uncertain_before=0)
    raw = (json.dumps(notice) + '\n').encode()
    return dict(schema_version='ambit.slurm-observer-receipt/v0.1', notice=notice,
                peer={'pid': 400 + rank, 'uid': 0, 'gid': 0}, source_host='node4',
                boot_id='boot-1', raw_notice_hex=raw.hex(),
                raw_notice_sha256=hashlib.sha256(raw).hexdigest())


def test_native_audit_joins_exact_job_step_rank_and_unmodified_arguments():
    rows = controls.check_work(task_output(), 812, 'node4')
    assert controls.audit_entries([receipt(0), receipt(1)], rows, 'node4', 'boot-1', job=812) == 2


@pytest.mark.parametrize('mutation', ['job', 'step', 'rank', 'peer', 'argv', 'host', 'boot', 'raw'])
def test_native_audit_does_not_accept_foreign_or_resealed_rank_claims(mutation):
    records = [receipt(0), receipt(1)]
    record = records[1]
    if mutation in ('job', 'step', 'rank'):
        record['notice'][{'job': 'job_id', 'step': 'step_id', 'rank': 'global_task_id'}[mutation]] += 1
    elif mutation == 'peer':
        record['peer']['uid'] = 1234
    elif mutation == 'argv':
        record['notice']['argv_hex'][0] = b'/bin/false'.hex()
    elif mutation == 'raw':
        record['raw_notice_sha256'] = '0' * 64
    else:
        record[{'host': 'source_host', 'boot': 'boot_id'}[mutation]] = 'foreign'
    if mutation != 'raw':
        raw = (json.dumps(record['notice']) + '\n').encode()
        record['raw_notice_hex'] = raw.hex()
        record['raw_notice_sha256'] = hashlib.sha256(raw).hexdigest()
    with pytest.raises(ValueError):
        controls.audit_entries(records, controls.check_work(task_output(), 812, 'node4'), 'node4', 'boot-1', job=812)


@pytest.mark.parametrize('output', ['', task_output() + task_output(), task_output().replace('|812|', '|813|')])
def test_missing_duplicate_or_foreign_task_output_cannot_pass(output):
    with pytest.raises(ValueError):
        controls.check_work(output, 812, 'node4')


def test_control_manifest_hashes_real_partial_and_complete_files_without_rewriting(tmp_path):
    partial = tmp_path / 'notices.jsonl.partial'
    original = b'{"incomplete":true}\n'
    partial.write_bytes(original)
    controls.save(tmp_path / 'qualification.json', {'verification': 'failed'})
    controls.seal_controls(tmp_path)
    assert partial.read_bytes() == original
    assert partial.stat().st_mode & 0o777 == 0o400
    entries = (tmp_path / 'SHA256SUMS').read_text().splitlines()
    assert len(entries) == 2
    for entry in entries:
        digest, name = entry.split('  ')
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest


def test_scheduler_accounting_corroborates_success_and_preserves_deliberate_failure():
    output = '812.3|COMPLETED|0:0|node4|2\n812.4|FAILED|7:0|node4|2\n'
    assert controls.audit_accounting(output, 812, 'node4', {3}) == {
        'successful_steps': [3], 'failed_step': 4}


@pytest.mark.parametrize('output', [
    '',
    '812.3|COMPLETED|0:0|node4|2\n',
    '812.3|FAILED|7:0|node4|2\n812.4|FAILED|7:0|node4|2\n',
    '812.3|COMPLETED|0:0|node4|2\n812.4|COMPLETED|0:0|node4|2\n',
    '812.3|COMPLETED|0:0|node5|2\n812.4|FAILED|7:0|node4|2\n',
    '813.3|COMPLETED|0:0|node4|2\n813.4|FAILED|7:0|node4|2\n',
    '812.3|COMPLETED|0:0|node4|2\n812.3|COMPLETED|0:0|node4|2\n812.4|FAILED|7:0|node4|2\n',
])
def test_incomplete_or_contradictory_accounting_cannot_qualify_continuation(output):
    with pytest.raises(ValueError):
        controls.audit_accounting(output, 812, 'node4', {3})


def kernel_sources():
    from tests.ambit.test_production_operation_normalizer import process_stream
    from tests.ambit.test_successful_exec_arguments import stream
    from src.ambit.schemas.process_sensor_records import ProcessEventKind, ForkEvent, ExitEvent
    p = process_stream()
    execution = replace(p[2], common=replace(p[2].common, sequence=2))
    birth = replace(execution, common=replace(execution.common, sequence=1, boot_ns=1200,
        pid=100, tgid=100), event_kind=ProcessEventKind.FORK,
        event=ForkEvent(parent_pid=100, child_pid=200, parent_comm=b'parent', child_comm=b'child'))
    death = replace(execution, common=replace(execution.common, sequence=3, boot_ns=2200),
        event_kind=ProcessEventKind.EXIT, event=ExitEvent(pid=200, comm=b'worker', priority=120))
    terminal = replace(p[-1], boot_ns=2300, kernel_events_observed=3, ring_events_submitted=3,
        userspace_events_received=3, events_written=3)
    process = (p[0], p[1], birth, execution, death, terminal)
    success = stream(b'/bin/worker\0')
    context = process[0]
    binding = dict(session_id=success[0].run_id, source_host=context.node_name,
        boot_id=context.boot_id, target_cgroup_id=context.target_cgroup_id,
        capture_cgroup=context.target_cgroup_path, producer_instance_id=success[0].producer_instance_id,
        collector_pids={'process': context.collector_pid}, collectors_ready_boottime_ns=1100)
    profile = dict(cluster_name=context.cluster_name, process_collector_sha256=context.sensor_binary_sha256,
                   capture_cgroup=context.target_cgroup_path)
    record = receipt(0)
    record['notice'].update(task_pid=200, emitter_pid=200, callback_ns=1500,
                           argv_hex=[b'/bin/worker'.hex()])
    record['peer']['pid'] = 200
    record['source_host'], record['boot_id'] = context.node_name, context.boot_id
    reseal_notice(record)
    return profile, binding, process, success, record


def reseal_notice(record):
    raw = (json.dumps(record['notice']) + '\n').encode()
    record['raw_notice_hex'] = raw.hex()
    record['raw_notice_sha256'] = hashlib.sha256(raw).hexdigest()


def test_prearmed_native_audit_requires_correlated_sources_and_an_observed_pid_lifetime():
    profile, binding, process, success, record = kernel_sources()
    report = controls.audit_kernel_capture(profile, binding, process, success, [record], job=812)
    assert report['rank_executions_verified'] == 1
    assert report['arguments_verified'] == 1
    assert report['workflow_attribution'] == 'not-established'


@pytest.mark.parametrize('mutation', ['missing-birth', 'missing-death', 'foreign-peer',
                                     'foreign-job', 'before-ready', 'wrong-clock', 'wrong-artifact'])
def test_prearmed_native_audit_refuses_pid_only_or_foreign_source_matches(mutation):
    profile, binding, process, success, record = kernel_sources()
    if mutation in ('missing-birth', 'missing-death'):
        removed = 2 if mutation == 'missing-birth' else 4
        process = tuple(r for index, r in enumerate(process) if index != removed)
        process = (*process[:-1], replace(process[-1], kernel_events_observed=2,
            ring_events_submitted=2, userspace_events_received=2, events_written=2))
    elif mutation == 'foreign-peer':
        record['peer']['uid'] = 1001
    elif mutation == 'foreign-job':
        record['notice']['job_id'] = 999
    elif mutation == 'before-ready':
        record['notice']['callback_ns'] = 1099
    elif mutation == 'wrong-clock':
        record['notice']['clock_kind'] = 'monotonic'
    else:
        profile['process_collector_sha256'] = 'f' * 64
    reseal_notice(record)
    with pytest.raises(ValueError):
        controls.audit_kernel_capture(profile, binding, process, success, [record], job=812)


@pytest.mark.parametrize('mutation', [None, 'user', 'kill-mode', 'runtime', 'profile', 'pin'])
def test_observer_cleanup_requires_the_reviewed_unit_command_not_just_its_name(mutation):
    runtime, profile, pin = Path('/opt/observer/receiver.pyz'), Path('/var/lib/observer/profile.json'), 'a' * 64
    properties = ('User=root\nKillMode=mixed\nExecStart={ path=/usr/bin/python3.10 ; argv[]='
                  '/usr/bin/python3.10 -c src.ambit.slurm_observer_capture '
                  f'{runtime} --profile {profile} --profile-sha256 {pin} --session-id test ; }}\n')
    substitutions = {'user': ('User=root', 'User=somebody'),
                     'kill-mode': ('KillMode=mixed', 'KillMode=process'),
                     'runtime': (str(runtime), '/opt/foreign/receiver.pyz'),
                     'profile': (str(profile), '/var/lib/foreign/profile.json'),
                     'pin': (pin, 'b' * 64)}
    if mutation is None:
        controls.check_owned_capture_unit(properties, runtime=runtime, profile=profile, pin=pin)
    else:
        old, new = substitutions[mutation]
        with pytest.raises(ValueError):
            controls.check_owned_capture_unit(properties.replace(old, new), runtime=runtime, profile=profile, pin=pin)


def filesystem_sources():
    import errno
    from tests.ambit.test_filesystem_sensor_capture import capture_context, terminal
    from tests.ambit.test_filesystem_sensor_abi import raw_record
    from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
    from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_PATH_CAPACITY_V01
    from src.ambit.storage.jsonl_filesystem_sensor_records import encode_filesystem_sensor_record
    context = replace(capture_context(), maximum_path_bytes=FILESYSTEM_SENSOR_PATH_CAPACITY_V01,
                      drain_interval_microseconds=1000)
    profile = dict(cluster_name=context.cluster_name, capture_cgroup=context.target_cgroup_path,
                   filesystem_collector_sha256=context.sensor_binary_sha256)
    binding = dict(source_host=context.node_name, boot_id=context.boot_id,
        collector_pids={'filesystem':context.collector_pid}, target_cgroup_id=context.target_cgroup_id,
        capture_cgroup=context.target_cgroup_path, filesystem_sensor_instance_id=context.sensor_instance_id,
        filesystem_platform_source='live-linux', collectors_ready_boottime_ns=4)
    original = raw_record()
    # A zero-major fixture cannot expose the old kernel/userspace dev_t mix-up.
    allowed = replace(original, cgroup_id=context.target_cgroup_id, device_major=252, device_minor=1)
    denied_path, missing_path = b'/tmp/ambit-denied', b'/tmp/ambit-missing'
    denied = replace(raw_record(result=-errno.EACCES, enriched=False), entry_boot_ns=14, exit_boot_ns=16,
        cgroup_id=context.target_cgroup_id, input_path=denied_path, input_path_status=len(denied_path)+1)
    missing = replace(raw_record(result=-errno.ENOENT, enriched=False), entry_boot_ns=18, exit_boot_ns=20,
        cgroup_id=context.target_cgroup_id, input_path=missing_path, input_path_status=len(missing_path)+1)
    raw = b''.join(encode_filesystem_open_record(r) for r in (allowed, denied, missing))
    end = terminal(count=3)
    end['objects_enriched'] = 1
    kernel = {'subjects':[dict(task_pid=44, native_cgroup_id=context.target_cgroup_id, uid=1000,
        birth_boot_ns=5, exec_boot_ns=7, death_boot_ns=30)]}
    witness = dict(allowed=dict(path=allowed.input_path.decode(), device_major=allowed.device_major,
                               device_minor=allowed.device_minor, inode=allowed.inode),
                   denied=dict(path=denied_path.decode()), missing=dict(path=missing_path.decode()))
    return profile, binding, encode_filesystem_sensor_record(context), raw, end, kernel, witness


def test_native_filesystem_audit_preserves_success_denial_and_missing_file_as_distinct_outcomes():
    p,b,c,raw,end,k,w = filesystem_sources()
    result = controls.audit_filesystem_capture(p,b,c,raw,json.dumps(end).encode(),k,w)
    assert result['subjects_verified'] == 1
    assert result['successful_opens_verified'] == 1
    assert result['denied_attempts_verified'] == 1
    assert result['failed_attempts_verified'] == 1
    assert result['failed_attempt_object_identity_established'] is False
    assert result['workflow_attribution'] == 'not-established'


@pytest.mark.parametrize('capacity', [262144, 4194304])
def test_native_filesystem_audit_uses_selected_buffer_and_retains_independent_checks(capacity):
    from dataclasses import replace
    from src.ambit.storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record, encode_filesystem_sensor_record
    p,b,c,raw,end,k,w = filesystem_sources()
    p.update(schema_version='ambit.slurm-observer-capture-profile/v0.4',
        filesystem_ring_capacity_bytes=capacity)
    c = encode_filesystem_sensor_record(replace(decode_filesystem_sensor_record(c),
        ring_buffer_capacity_bytes=capacity))
    result = controls.audit_filesystem_capture(p,b,c,raw,json.dumps(end).encode(),k,w)
    assert result['successful_opens_verified'] == result['denied_attempts_verified'] == result['failed_attempts_verified'] == 1
    mismatched = encode_filesystem_sensor_record(replace(decode_filesystem_sensor_record(c),
        ring_buffer_capacity_bytes=4194304 if capacity == 262144 else 262144))
    with pytest.raises(ValueError, match='source context disagrees'):
        controls.audit_filesystem_capture(p,b,mismatched,raw,json.dumps(end).encode(),k,w)
    foreign = dict(w, allowed=dict(w['allowed'], inode=w['allowed']['inode']+1))
    with pytest.raises(ValueError, match='known filesystem controls'):
        controls.audit_filesystem_capture(p,b,c,raw,json.dumps(end).encode(),k,foreign)
    failed = dict(end, disposition='detected-incomplete', kernel_operations_observed=4,
        syscall_entries_observed=4, syscall_exits_observed=4, ring_reservation_failures=1)
    with pytest.raises(ValueError, match='incomplete'):
        controls.audit_filesystem_capture(p,b,c,raw,json.dumps(failed).encode(),k,w)


@pytest.mark.parametrize('mutation', ['wrong-pid', 'wrong-cgroup', 'outside-lifetime', 'wrong-object', 'wrong-device',
                                     'wrong-boot', 'wrong-binary', 'unqualified-platform', 'source-loss'])
def test_native_filesystem_audit_refuses_unproven_actor_resource_or_cleanliness(mutation):
    p,b,c,raw,end,k,w = filesystem_sources()
    if mutation == 'wrong-pid':
        k['subjects'][0]['task_pid'] = 45
    elif mutation == 'wrong-cgroup':
        k['subjects'][0]['native_cgroup_id'] += 1
    elif mutation == 'outside-lifetime':
        k['subjects'][0]['death_boot_ns'] = 9
    elif mutation == 'wrong-object':
        w['allowed']['inode'] += 1
    elif mutation == 'wrong-device':
        # Same inode, distinct device: never weaken object identity to pass replay.
        w['allowed'].update(device_major=0, device_minor=64513)
    elif mutation == 'wrong-boot':
        b['boot_id'] = '11111111-1111-4111-8111-111111111111'
    elif mutation == 'wrong-binary':
        p['filesystem_collector_sha256'] = 'f'*64
    elif mutation == 'unqualified-platform':
        b['filesystem_platform_source'] = 'explicit-test-context'
    else:
        end.update(disposition='detected-incomplete', kernel_operations_observed=4,
                   syscall_entries_observed=4, syscall_exits_observed=4, ring_reservation_failures=1)
    with pytest.raises(ValueError):
        controls.audit_filesystem_capture(p,b,c,raw,json.dumps(end).encode(),k,w)
