from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from src.ambit.workflow_script_submission_qualification import check_attempt, diagnostics, validate_node_inventory, wait_terminal, write_once


def test_inventory_requires_every_node_to_be_staged_or_explicitly_excluded():
    eligible = ['node3', 'node4', 'node5', 'node6']
    excluded = ['node1', 'node2']
    validate_node_inventory(eligible + excluded, eligible, excluded)
    for observed, admitted, omitted in (
        (eligible + excluded + ['surprise'], eligible, excluded),
        (eligible + excluded, eligible, ['node1']),
        (eligible + excluded, eligible, ['node1', 'node2', 'node3']),
        (eligible, eligible, excluded),
        (eligible + excluded, eligible[:3], excluded),
    ):
        with pytest.raises(ValueError, match='inventory'):
            validate_node_inventory(observed, admitted, omitted)


def attempt(tmp_path, *, failure=False, ranks=2):
    control = tmp_path / 'attempt'
    data = control / 'work'
    data.mkdir(parents=True)
    (control / 'execution.returncode').write_bytes(b'7\n' if failure else b'0\n')
    (control / 'restart-validation.returncode').write_bytes(b'125\n' if failure else b'0\n')
    (data / 'task.stderr').write_bytes(b'explicit repair required\n' if failure else b'')
    (data / 'task.stdout').write_text(''.join(f'AMBIT_SCRIPT_RANK={rank}/{ranks}\n' for rank in range(ranks)))
    if not failure:
        (data / 'final.data').write_bytes(b'retained fixture data')
        (data / 'final.restart').write_bytes(b'retained fixture restart')
    return control, data


def test_checks_real_retained_files_and_preserves_failure_vs_success(tmp_path):
    control, data = attempt(tmp_path, failure=True)
    summary = check_attempt(control, data, expected_returncode=7, ranks=2)
    assert summary['execution_returncode'] == 7
    assert summary['checker_returncode'] == 125
    assert summary['task_succeeded'] is False
    (control / 'execution.returncode').write_bytes(b'0\n')
    with pytest.raises(ValueError, match='execution return code'):
        check_attempt(control, data, expected_returncode=7, ranks=2)


@pytest.mark.parametrize('mutation', ['duplicate-rank', 'missing-rank', 'wrong-size', 'checker-failed', 'empty-output', 'linked-output'])
def test_rejects_incomplete_native_success_witnesses(tmp_path, mutation):
    control, data = attempt(tmp_path)
    if mutation == 'duplicate-rank':
        (data / 'task.stdout').write_text('AMBIT_SCRIPT_RANK=0/2\nAMBIT_SCRIPT_RANK=0/2\n')
    elif mutation == 'missing-rank':
        (data / 'task.stdout').write_text('AMBIT_SCRIPT_RANK=0/2\n')
    elif mutation == 'wrong-size':
        (data / 'task.stdout').write_text('AMBIT_SCRIPT_RANK=0/8\nAMBIT_SCRIPT_RANK=1/8\n')
    elif mutation == 'checker-failed':
        (control / 'restart-validation.returncode').write_bytes(b'1\n')
    elif mutation == 'empty-output':
        (data / 'final.data').write_bytes(b'')
    else:
        (data / 'final.data').unlink()
        (data / 'final.data').symlink_to(data / 'final.restart')
    with pytest.raises(ValueError):
        check_attempt(control, data, expected_returncode=0, ranks=2)


def test_bounded_wait_never_interprets_query_failure_as_a_stopped_job():
    class Scheduler:
        calls = 0
        def observe_attempt(self, facts, *, attempt_id):
            self.calls += 1
            return SimpleNamespace(reason='scheduler-query-failed', transitions=())
    scheduler = Scheduler()
    with pytest.raises(ValueError, match='outcome is unknown'):
        wait_terminal(scheduler, None, 'slurm-job:test:1', timeout_seconds=10, progress=lambda value: None)
    assert scheduler.calls == 1


def test_bounded_wait_expires_without_submitting_or_cancelling_implicitly():
    class Scheduler:
        def observe_attempt(self, facts, *, attempt_id):
            return SimpleNamespace(reason='attempt-observed', transitions=('attempt-running',))
    clock = [0.0]
    def advance(seconds):
        clock[0] += seconds
    with pytest.raises(TimeoutError):
        wait_terminal(Scheduler(), None, 'slurm-job:test:1', timeout_seconds=4,
                      clock=lambda: clock[0], sleep=advance, progress=lambda value: None)
    assert clock[0] == 4


def test_publication_cannot_overwrite_existing_evidence(tmp_path):
    path = tmp_path / 'receipt.json'
    write_once(path, b'first\n')
    with pytest.raises(FileExistsError):
        write_once(path, b'second\n')
    assert path.read_bytes() == b'first\n'


def test_administrator_configuration_is_readable_but_never_writable_by_workflow(tmp_path):
    path = tmp_path / 'configuration.json'
    write_once(path, b'{}\n', public=True)
    assert path.stat().st_mode & 0o777 == 0o444
    assert path.read_bytes() == b'{}\n'
    with pytest.raises(FileExistsError):
        write_once(path, b'changed', public=True)


def test_diagnostics_retains_only_bounded_tails_without_changing_originals(tmp_path):
    import base64
    control = tmp_path / 'attempts/attempt-1'
    control.mkdir(parents=True)
    path = control / 'batch.stderr'
    payload = b'a' * 70000 + b'last diagnostic'
    path.write_bytes(payload)
    before = path.stat()
    result = diagnostics([(None, SimpleNamespace(workspace_path=str(tmp_path)), None)])
    record = result[str(path)]
    assert record['offset'] == len(payload) - 65536
    assert base64.b64decode(record['tail_base64']) == payload[-65536:]
    assert path.read_bytes() == payload
    assert path.stat().st_mtime_ns == before.st_mtime_ns


def test_staging_covers_the_whole_scheduler_inventory_and_keeps_execution_unprivileged():
    root = Path(__file__).resolve().parents[2]
    path = root / 'deploy/ansible/workflow_script_submission_qualification_v01.yml'
    plays = yaml.safe_load(path.read_text())
    assert plays[0]['hosts'] == 'login:compute'
    assert plays[1]['hosts'] == 'login'
    assert plays[0]['any_errors_fatal'] is True
    excluded = plays[0]['vars']['ambit_script_excluded_nodes']
    assert excluded == ['white-lion-node-small', 'white-lion-node1',
                        'white-lion-node2', 'white-lion-node3']
    inventory = ['white-lion-node-small', *(f'white-lion-node{i}' for i in range(1, 17))]
    eligible = sorted(set(inventory) - set(excluded))
    validate_node_inventory(inventory, eligible, excluded)
    assert len(eligible) == 13 and 'white-lion-node3' not in eligible
    texts = path.read_text()
    assert "groups['compute']" in texts and 'ansible_play_hosts_all | sort' in texts
    assert 'workflow_script_submission_qualification.py' in texts
    assert 'runpy.run_path' in texts  # Separate source-bound driver uses the existing archive.
    assert '/usr/sbin/runuser' in texts
    run = next(task for task in plays[1]['tasks'] if 'block' in task)['block']
    command = next(task for task in run if task.get('register') == 'script_run')
    assert command['async'] == 2400 and command['poll'] == 10
    assert command['ansible.builtin.command']['argv'][:4] == ['/usr/sbin/runuser', '-u', 'user_srishti', '--']
    assert 'always:' in texts and 'no_log: true' not in texts
