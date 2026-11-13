from __future__ import annotations

import signal

import pytest

from src.ambit.executable_exec_stop_diagnostic import TraceOwnership, assess_pair, validate_exec_identity


def completed(*, traced: bool) -> dict:
    return dict(traced=traced, errors=[], timed_out=False, root_exit_code=0,
                cleanup_complete=True, exec_stops=1 if traced else 0,
                handle_count=1 if traced else 0, outstanding_tasks=[],
                stdout_sha256='a' * 64, stderr_sha256='b' * 64)


def test_execution_stop_acquisition_is_not_platform_or_complete_coverage():
    result = assess_pair(completed(traced=False), completed(traced=True))
    assert result['assessment'] == 'exec-stop-handles-acquired'
    assert result['full_workflow_qualified'] is False
    assert result['independent_success_join'] is False
    assert result['observer_effects_excluded'] is False
    assert result['container_target_identity_established'] is False


@pytest.mark.parametrize('changes', [dict(handle_count=0), dict(exec_stops=0, handle_count=0),
    dict(errors=['open failed']), dict(timed_out=True), dict(cleanup_complete=False),
    dict(outstanding_tasks=[42]), dict(root_exit_code=-signal.SIGKILL),
    dict(stdout_sha256='c' * 64), dict(stderr_sha256='c' * 64)])
def test_missed_handles_failures_and_observed_behavior_changes_cannot_pass(changes):
    traced = completed(traced=True)
    traced.update(changes)
    assert assess_pair(completed(traced=False), traced)['assessment'] == 'inconclusive'


def test_failed_baseline_does_not_become_an_instrumentation_success():
    baseline = completed(traced=False)
    baseline['root_exit_code'] = 1
    assert assess_pair(baseline, completed(traced=True))['assessment'] == 'inconclusive'


def test_nonleader_exec_replaces_old_tid_without_creating_a_new_owned_process():
    ledger = TraceOwnership(100)
    ledger.born(100, 101, tgid=100)
    ledger.born(100, 102, tgid=100)
    ledger.exec(100, 101)
    assert ledger.live == {100, 102}
    assert ledger.retired == {101}
    ledger.exited(102)
    ledger.exited(100)
    assert not ledger.live


def test_nonleader_exec_can_handover_after_the_old_leader_exit():
    ledger = TraceOwnership(100)
    ledger.born(100, 101, tgid=100)
    ledger.exited(100)
    ledger.exec(100, 101)
    assert ledger.live == {100}


def test_foreign_exec_birth_and_pid_substitution_are_rejected():
    ledger = TraceOwnership(100)
    for parent, child in [(999, 101), (100, 100), (100, -1)]:
        with pytest.raises(ValueError):
            ledger.born(parent, child)
    with pytest.raises(ValueError):
        ledger.exec(100, 999)
    with pytest.raises(ValueError):
        ledger.exec(999, 100)


def test_reused_task_id_is_only_admitted_after_a_new_owned_birth():
    ledger = TraceOwnership(100)
    ledger.born(100, 101)
    ledger.exited(101)
    with pytest.raises(ValueError):
        ledger.exec(101, 101)
    ledger.born(100, 101)
    ledger.exec(101, 101)
    assert ledger.live == {100, 101}


def test_handle_identity_requires_unchanged_open_file_and_task_credentials():
    identity = dict(device_major=8, device_minor=1, inode=7, file_size=20, ctime_ns=100,
                    executable_sha256='d' * 64)
    task = {'Uid': (1000, 1000, 1000, 1000), 'Gid': (1000, 1000, 1000, 1000),
            'Tgid': 10, 'TracerPid': 2}
    validate_exec_identity(identity, identity, task, task, tracer_pid=2, expected_uid=1000)
    for changed in (dict(identity, inode=8), dict(identity, executable_sha256='e' * 64)):
        with pytest.raises(ValueError):
            validate_exec_identity(identity, changed, task, task, tracer_pid=2, expected_uid=1000)
    for changed in (dict(task, TracerPid=3), dict(task, Uid=(1000, 0, 0, 0))):
        with pytest.raises(ValueError):
            validate_exec_identity(identity, identity, task, changed, tracer_pid=2, expected_uid=1000)
