"""Owned-process scheduling control; these tests do not establish capture capacity."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/observer_ingestion_pressure_v01.py'
spec = importlib.util.spec_from_file_location('pressure_delivery_priority', SOURCE)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def request(value):
    return dict(probe_id='obs-pressure-priority-fixture', output_parent='/local',
                archive_parent='/archive', profile={}, delivery_priority_comparison=value)


@pytest.mark.parametrize('value', [False, 0, 10, {}, {'nice': 10}])
def test_priority_selection_is_explicit_and_not_an_arbitrary_scheduler_override(value):
    with pytest.raises(ValueError, match='delivery priority'):
        probe.validate_request(request(value))


def test_priority_comparison_keeps_a_repeated_control_and_refuses_combined_affinity_changes():
    probe.validate_request(request(True))
    cells = probe.delivery_priority_cells()
    assert [c['delivery_nice'] for c in cells] == [0, 10, 10, 0]
    assert len({c['cell'] for c in cells}) == 4
    for key, value in [('cpu_placement_comparison', {'producer_cpu': 0, 'other_cpu': 1}),
                       ('cpu_capacity_comparison', {'producer_cpus': [0, 1], 'observer_cpus': [2, 3]})]:
        with pytest.raises(ValueError, match='delivery priority'):
            probe.validate_request(dict(request(True), **{key: value}))


def test_priority_summary_rejects_missing_or_reordered_cells():
    cells = probe.delivery_priority_cells()
    cases = [dict(case='segmented', delivery_priority=c,
                  native_terminal={'events_written': 100000 - index}) for index, c in enumerate(cells)]
    result = probe.summarize_delivery_priority(cases)
    assert result['scientific_measurement'] is False
    assert result['original_capture_loss_cause_established'] is False
    assert [c['native_terminal']['events_written'] for c in result['cases']] == [100000, 99999, 99998, 99997]
    for bad in (cases[:-1], list(reversed(cases))):
        with pytest.raises(ValueError, match='priority cases'):
            probe.summarize_delivery_priority(bad)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux per-process nice and /proc evidence')
def test_real_owned_child_priority_changes_without_changing_owner_or_sibling():
    children = [subprocess.Popen([sys.executable, '-I', '-S', '-c', 'import time; time.sleep(30)'])
                for _ in range(2)]
    try:
        owner_nice = os.getpriority(os.PRIO_PROCESS, 0)
        if owner_nice != 0:
            pytest.skip('diagnostic requires an ordinary nice-0 owner')
        before = probe.owned_scheduling(children[0])
        sibling = probe.owned_scheduling(children[1])
        after = probe.lower_owned_delivery_priority(children[0], 10)
        assert before['nice'] == 0
        assert after['nice'] == 10
        assert after['started_ticks'] == before['started_ticks']
        assert after['cgroup'] == sibling['cgroup']
        assert after['autogroup'] == sibling['autogroup']
        assert probe.owned_scheduling(children[1])['nice'] == 0
        assert os.getpriority(os.PRIO_PROCESS, 0) == owner_nice
        children[0].terminate()
        children[0].wait(timeout=5)
        with pytest.raises(ValueError, match='identity unavailable'):
            probe.lower_owned_delivery_priority(children[0], 10)
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux per-thread nice and /proc evidence')
def test_multithreaded_delivery_is_refused_instead_of_partially_changing_its_priority():
    child = subprocess.Popen([sys.executable, '-I', '-S', '-c',
        'import threading,time; threading.Thread(target=time.sleep,args=(30,),daemon=True).start(); '
        'print("ready",flush=True); time.sleep(30)'], stdout=subprocess.PIPE)
    try:
        import select
        assert select.select([child.stdout], [], [], 5)[0], 'child thread did not start'
        assert child.stdout.readline() == b'ready\n'
        before = probe.owned_scheduling(child)
        assert len(before['tasks']) == 2
        with pytest.raises(ValueError, match='single-threaded'):
            probe.lower_owned_delivery_priority(child, 10)
        after = probe.owned_scheduling(child)
        assert after['tasks'] == before['tasks']
    finally:
        child.terminate()
        child.wait(timeout=5)
        child.stdout.close()


def test_priority_control_rejects_unsupported_values_before_touching_a_process():
    for value in (-20, 1, True, 19):
        with pytest.raises(ValueError, match='delivery nice'):
            probe.lower_owned_delivery_priority(None, value)
