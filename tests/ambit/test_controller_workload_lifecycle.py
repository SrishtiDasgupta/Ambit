"""Exercise the production wait path with actual subprocesses and signals.

Portable scope callbacks do not qualify Linux cgroup ownership or a Slurm run.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from src.ambit.controller_workload_lifecycle import wait_for_released_controller
from src.ambit.process_channel_runtime_linux import (
    ProcessChannelLinuxSystem, ProcessChannelLinuxSystemConfiguration, ProcessChannelLinuxCollectorHandle,
)


def spawn(code, **kwargs):
    return subprocess.Popen([sys.executable, '-I', '-S', '-c', code], **kwargs)


def reap(child):
    if child.poll() is None:
        child.kill()
    child.wait(timeout=5)


@pytest.mark.parametrize('source', ['process', 'filesystem', 'executable', 'network', 'credentials'])
def test_actual_collector_death_cannot_terminate_or_relabel_actual_workload(tmp_path, source):
    marker = tmp_path / 'output'
    cancellations = []
    failures = {}
    with marker.open('wb') as output:
        child = spawn("import os,time; os.write(1,b'before\\n'); time.sleep(.5); os.write(1,b'after\\n'); raise SystemExit(7)", stdout=output)
        collector = spawn('import time; time.sleep(20)')
        unrelated = spawn('import time; time.sleep(20)')
        try:
            deadline = time.monotonic() + 5
            while marker.read_bytes() != b'before\n':
                assert time.monotonic() < deadline
                time.sleep(.005)
            assert child.poll() is None
            collector.kill(); collector.wait(timeout=5)
            def health():
                if source == 'process':
                    system = ProcessChannelLinuxSystem(ProcessChannelLinuxSystemConfiguration(Path('/not-invoked')))
                    system.require_live(ProcessChannelLinuxCollectorHandle(collector, None))
                if collector.poll() is not None:
                    raise OSError('actual collector exited')
            result = wait_for_released_controller(child, deadline=deadline, stop_event=None,
                checks={source: health}, scope_empty=lambda: True,
                stop_workload=lambda: cancellations.append(True), failures=failures)
            assert result['process_returncode'] == 7
            assert result['stop_reason'] is None
            assert result['scope_empty'] is True
            assert source + '/health' in failures
            assert cancellations == []
            assert marker.read_bytes() == b'before\nafter\n'
            assert unrelated.poll() is None
        finally:
            reap(child); reap(collector); reap(unrelated)


@pytest.mark.parametrize('reason', ['explicit-cancellation', 'workload-deadline'])
def test_execution_policy_still_stops_actual_owned_child_despite_observer_failure(reason):
    child = spawn('import time; time.sleep(20)')
    unrelated = spawn('import time; time.sleep(20)')
    stopped = threading.Event()
    if reason == 'explicit-cancellation':
        stopped.set()
    failures = {}
    cancellations = []
    def unhealthy():
        raise ValueError('observer unavailable')
    def cancel():
        cancellations.append(True)
        child.kill()
    try:
        result = wait_for_released_controller(child, deadline=time.monotonic() + .15,
            stop_event=stopped, checks={'network': unhealthy}, scope_empty=lambda: True,
            stop_workload=cancel, failures=failures)
        assert result['stop_reason'] == reason
        assert result['process_returncode'] < 0
        assert cancellations == [True]
        assert unrelated.poll() is None
        assert 'network/health' in failures
    finally:
        reap(child); reap(unrelated)


def test_root_exit_does_not_cancel_remaining_owned_work(tmp_path):
    child = spawn('raise SystemExit(0)')
    marker = tmp_path / 'remaining-work'
    remaining = subprocess.Popen([sys.executable, '-I', '-S', '-c',
        "import pathlib,sys,time; time.sleep(.3); pathlib.Path(sys.argv[1]).write_text('done')", str(marker)])
    try:
        result = wait_for_released_controller(child, deadline=time.monotonic() + 5, stop_event=None,
            checks={}, scope_empty=lambda: remaining.poll() is not None,
            stop_workload=lambda: pytest.fail('root exit cancelled remaining work'), failures={})
        assert result['process_returncode'] == 0 and result['scope_empty'] is True
        assert marker.read_text() == 'done'
        assert result['stop_reason'] is None
    finally:
        reap(child); reap(remaining)


def test_scope_read_failure_stays_unknown_without_extending_declared_deadline():
    child = spawn('import time; time.sleep(20)')
    failures = {}
    cancellations = []
    def scope_empty():
        raise OSError('scope status unavailable')
    def cancel():
        cancellations.append(True)
        child.kill()
    try:
        result = wait_for_released_controller(child, deadline=time.monotonic() + .15,
            stop_event=None, checks={}, scope_empty=scope_empty, stop_workload=cancel,
            failures=failures)
        assert result['scope_empty'] is None
        assert result['stop_reason'] == 'workload-deadline'
        assert result['process_returncode'] < 0
        assert cancellations == [True]
        assert 'scope/inspect' in failures
    finally:
        reap(child)
