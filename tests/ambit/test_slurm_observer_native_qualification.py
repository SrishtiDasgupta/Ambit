"""Exercise actual file transitions and hostile native qualification receipts.

These tests do not claim a Slurm launch occurred. The documented native run must
execute the same driver against Slurm and independently produced task output.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest


DRIVER = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/slurm_observer_native_qualification_v01.py'
spec = importlib.util.spec_from_file_location('observer_native_controls', DRIVER)
controls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controls)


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
