"""Real child exits must preserve uncertainty instead of aborting source reporting."""
import importlib.util
import os
from pathlib import Path
import select
import subprocess
import sys

import pytest


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/observer_ingestion_pressure_v01.py'
spec = importlib.util.spec_from_file_location('pressure_helper_exit', SOURCE)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
pytestmark = pytest.mark.skipif(sys.platform != 'linux', reason='real Linux /proc child identity and affinity')


@pytest.fixture
def child():
    handle = subprocess.Popen([sys.executable, '-I', '-S', '-c',
        'import sys; print("ready",flush=True); sys.stdin.read(); sys.exit(7)'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        assert select.select([handle.stdout], [], [], 5)[0], 'child did not become ready'
        assert handle.stdout.readline() == b'ready\n'
        cpus = sorted(os.sched_getaffinity(0))
        initial = probe.owned_placement(handle, cpus)
        yield handle, cpus, initial
    finally:
        if handle.poll() is None:
            handle.terminate()
        handle.wait(timeout=5)
        for stream in (handle.stdin, handle.stdout):
            if not stream.closed:
                stream.close()


def test_already_exited_child_has_real_returncode_and_no_invented_final_affinity(child):
    handle, cpus, initial = child
    handle.communicate(timeout=5)
    with pytest.raises(ValueError, match='identity unavailable'):
        probe.owned_placement(handle, cpus)
    final = probe.final_owned_snapshot(handle, initial,
        lambda: pytest.fail('must not inspect a reaped child PID'))
    assert final['available'] is False
    assert final['returncode'] == 7
    assert final['initial_started_ticks'] == initial['started_ticks']
    assert 'affinity_cpus' not in final
    assert final['final_attributes_verified'] is False


def test_exit_during_inspection_retains_failed_inspection_without_raising(child):
    handle, cpus, initial = child
    def inspect():
        handle.communicate(timeout=5)
        return probe.owned_placement(handle, cpus)
    final = probe.final_owned_snapshot(handle, initial, inspect)
    assert final['available'] is False and final['returncode'] == 7
    assert 'identity unavailable' in final['inspection_error']
    assert 'affinity_cpus' not in final


def test_live_affinity_disagreement_still_fails_closed(child):
    handle, cpus, initial = child
    with pytest.raises(ValueError, match='affinity disagrees'):
        probe.final_owned_snapshot(handle, initial,
            lambda: probe.owned_placement(handle, [max(cpus) + 1]))
    assert handle.poll() is None


def test_live_child_is_verified_against_initial_identity(child):
    handle, cpus, initial = child
    final = probe.final_owned_snapshot(handle, initial,
        lambda: probe.owned_placement(handle, cpus))
    assert final['available'] is True
    assert final['pid'] == initial['pid'] and final['started_ticks'] == initial['started_ticks']
    assert final['affinity_cpus'] == cpus
    with pytest.raises(ValueError, match='initial helper identity'):
        probe.final_owned_snapshot(handle, dict(initial, pid=handle.pid + 1),
            lambda: pytest.fail('invalid baseline must be refused first'))


def test_lifetime_disagreement_is_not_excused_by_a_later_exit(child):
    handle, cpus, initial = child
    def inspect():
        facts = probe.owned_placement(handle, cpus)
        handle.communicate(timeout=5)
        return dict(facts, started_ticks=facts['started_ticks'] + 1)
    with pytest.raises(ValueError, match='lifetime disagrees'):
        probe.final_owned_snapshot(handle, initial, inspect)
