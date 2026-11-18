"""CPU-placement controls: actual child inheritance on Linux, never cluster claims."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/observer_ingestion_pressure_v01.py'
spec = importlib.util.spec_from_file_location('pressure_placement', SOURCE)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def request(placement):
    return dict(probe_id='obs-pressure-placement-fixture', output_parent='/local',
        archive_parent='/archive', profile={}, cpu_placement_comparison=placement)


@pytest.mark.parametrize('placement', [True, {}, {'producer_cpu': 0},
    {'producer_cpu': True, 'other_cpu': 1}, {'producer_cpu': 0, 'other_cpu': 0},
    {'producer_cpu': -1, 'other_cpu': 1}, {'producer_cpu': 0, 'other_cpu': '1'},
    {'producer_cpu': 0, 'other_cpu': 1, 'extra': 2}])
def test_ambiguous_cpu_controls_fail_before_creating_a_test(placement):
    with pytest.raises(ValueError, match='CPU placement'):
        probe.validate_request(request(placement))


def test_comparison_fixes_cpu_allowances_and_reverses_order_without_claiming_capacity():
    placement = {'producer_cpu': 0, 'other_cpu': 1}
    probe.validate_request(request(placement))
    cells = probe.placement_cells(placement, {0, 1})
    assert [c['cell'] for c in cells] == ['shared-1', 'split-1', 'split-2', 'shared-2']
    assert [c['producer_cpu'] for c in cells] == [0, 0, 0, 0]
    assert [c['observer_cpu'] for c in cells] == [0, 1, 1, 0]
    with pytest.raises(ValueError, match='available'):
        probe.placement_cells(placement, {0})


def test_summary_preserves_native_loss_and_refuses_reordered_or_misplaced_cells():
    cells = probe.placement_cells({'producer_cpu': 0, 'other_cpu': 1}, {0, 1})
    results = [dict(case='segmented', cpu_placement=cell,
        native_terminal={'ring_reservation_failures': index}) for index, cell in enumerate(cells)]
    report = probe.summarize_placement(results, cells)
    assert [c['native_terminal']['ring_reservation_failures'] for c in report['cases']] == [0, 1, 2, 3]
    assert report['scientific_measurement'] is False
    assert report['additional_cpu_capacity_tested'] is False
    assert report['physical_cpu_exclusivity_established'] is False
    assert report['original_capture_loss_cause_established'] is False
    assert report['workflow_jobs_submitted'] == 0
    with pytest.raises(ValueError, match='placement'):
        probe.summarize_placement(results[::-1], cells)
    changed = [dict(r) for r in results]
    changed[1]['cpu_placement'] = dict(cells[1], producer_cpu=1)
    with pytest.raises(ValueError, match='placement'):
        probe.summarize_placement(changed, cells)


@pytest.mark.parametrize('placement', [
    {'producer_cpus': [0, 1], 'observer_cpus': [1, 2]},
    {'producer_cpus': [0], 'observer_cpus': [2, 3]},
    {'producer_cpus': [1, 0], 'observer_cpus': [2, 3]},
    {'producer_cpus': [0, 0], 'observer_cpus': [2, 3]},
    {'producer_cpus': [False, 1], 'observer_cpus': [2, 3]},
    {'producer_cpus': [0, 1], 'observer_cpus': [2, '3']},
    {'producer_cpus': [0, 1], 'observer_cpus': [2, 1048576]},
])
def test_capacity_request_requires_distinct_canonical_two_cpu_sets(placement):
    value = request({'producer_cpu': 0, 'other_cpu': 1})
    del value['cpu_placement_comparison']
    value['cpu_capacity_comparison'] = placement
    with pytest.raises(ValueError, match='CPU capacity'):
        probe.validate_request(value)


def test_capacity_preserves_two_generator_cpus_and_never_falls_back_on_a_small_host():
    control = {'producer_cpus': [0, 1], 'observer_cpus': [2, 3]}
    value = request({'producer_cpu': 0, 'other_cpu': 1})
    value['cpu_capacity_comparison'] = control
    with pytest.raises(ValueError, match='one CPU comparison'):
        probe.validate_request(value)
    del value['cpu_placement_comparison']
    probe.validate_request(value)
    with pytest.raises(ValueError, match='requested CPUs'):
        probe.capacity_cells(control, {0, 1})
    cells = probe.capacity_cells(control, {0, 1, 2, 3})
    assert [c['producer_cpus'] for c in cells] == [[0, 1]] * 4
    assert [c['observer_cpus'] for c in cells] == [[0, 1], [2, 3], [2, 3], [0, 1]]
    assert [c['cell'] for c in cells] == ['shared-1', 'split-1', 'split-2', 'shared-2']
    cases = [dict(case='segmented', cpu_placement=cell,
        native_terminal={'ring_reservation_failures': index}) for index, cell in enumerate(cells)]
    report = probe.summarize_placement(cases, cells, capacity=True)
    assert report['schema_version'] == 'ambit.observer-cpu-capacity-control/v0.1'
    assert report['additional_cpu_availability_tested'] is True
    assert report['physical_cpu_exclusivity_established'] is False
    assert [c['native_terminal']['ring_reservation_failures'] for c in report['cases']] == [0, 1, 2, 3]


def test_observer_capacity_can_use_the_remaining_guest_cpus_without_expanding_producers():
    control = {'producer_cpus': [0, 1], 'observer_cpus': list(range(2, 16))}
    value = dict(probe_id='obs-pressure-more-cpus', output_parent='/local',
                 archive_parent='/archive', profile={}, cpu_capacity_comparison=control)
    probe.validate_request(value)
    cells = probe.capacity_cells(control, set(range(16)))
    assert [c['producer_cpus'] for c in cells] == [[0, 1]] * 4
    assert [c['observer_cpus'] for c in cells] == [[0, 1], list(range(2, 16)),
                                                 list(range(2, 16)), [0, 1]]
    with pytest.raises(ValueError, match='requested CPUs'):
        probe.capacity_cells(control, set(range(15)))
    cases = [dict(case='segmented', cpu_placement=cell, host_cpu_count=16) for cell in cells]
    report = probe.summarize_placement(cases, cells, capacity=True)
    assert all(c['host_cpu_count'] == 16 for c in report['cases'])
    assert report['physical_cpu_exclusivity_established'] is False


def test_exited_final_helper_stays_unknown_without_hiding_native_loss():
    cells = probe.capacity_cells({'producer_cpus': [0, 1], 'observer_cpus': [2, 3]}, {0, 1, 2, 3})
    cases = [dict(case='segmented', cpu_placement=cell,
                  owned_helper_placement_after={'collector': {'available': True}},
                  native_terminal={'events_written': 100000}) for cell in cells]
    assert probe.summarize_placement(cases, cells, capacity=True)['all_final_helper_snapshots_available'] is True
    cases[0]['owned_helper_placement_after']['collector'] = dict(
        available=False, returncode=1, final_attributes_verified=False)
    cases[0]['native_terminal'] = {'events_written': 61000, 'userspace_write_failures': 1}
    report = probe.summarize_placement(cases, cells, capacity=True)
    assert report['all_final_helper_snapshots_available'] is False
    assert report['cases'][0]['native_terminal']['events_written'] == 61000
    assert report['cases'][0]['owned_helper_placement_after']['collector']['returncode'] == 1
    assert report['scientific_measurement'] is False


@pytest.mark.parametrize('producer', [[0], [0, 1, 2]])
def test_larger_observer_allowance_does_not_admit_a_changed_producer_allowance(producer):
    value = dict(probe_id='obs-pressure-more-cpus', output_parent='/local',
                 archive_parent='/archive', profile={},
                 cpu_capacity_comparison={'producer_cpus': producer, 'observer_cpus': [4, 5, 6]})
    with pytest.raises(ValueError, match='CPU capacity'):
        probe.validate_request(value)


LINUX = pytest.mark.skipif(sys.platform != 'linux', reason='real Linux affinity required')


@LINUX
def test_real_child_inherits_placement_and_owner_restores_after_an_exception():
    code = r'''
import importlib.util,json,os,subprocess,sys
spec=importlib.util.spec_from_file_location('placement',sys.argv[1])
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
before=set(os.sched_getaffinity(0)); chosen=min(before)
try:
    with p.own_cpu_placement(chosen):
        assert os.sched_getaffinity(0)=={chosen}
        child=subprocess.run([sys.executable,'-I','-S','-c',
            'import json,os; print(json.dumps(sorted(os.sched_getaffinity(0))))'],
            check=True,capture_output=True,text=True,timeout=5)
        assert json.loads(child.stdout)==[chosen]
        held=subprocess.Popen([sys.executable,'-I','-S','-c',
            "import sys; print('ready',flush=True); sys.stdin.read()"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            assert held.stdout.readline().strip()=='ready'
            snapshot=p.owned_placement(held,chosen)
            assert snapshot['pid']==held.pid and snapshot['affinity_cpus']==[chosen]
            try: p.owned_placement(held,chosen+1048576)
            except ValueError: pass
            else: raise AssertionError('incorrect helper affinity accepted')
        finally:
            held.communicate(timeout=5)
        raise RuntimeError('deliberate test failure')
except RuntimeError:
    pass
assert os.sched_getaffinity(0)==before
try:
    with p.own_cpu_placement(max(before)+1048576): pass
except ValueError: pass
else: raise AssertionError('unavailable CPU accepted')
assert os.sched_getaffinity(0)==before
import threading
release=threading.Event(); thread=threading.Thread(target=release.wait); thread.start()
try:
    try:
        with p.own_cpu_placement(chosen): pass
    except ValueError: pass
    else: raise AssertionError('multithreaded owner accepted')
finally:
    release.set();thread.join(timeout=5)
assert os.sched_getaffinity(0)==before
print('restored')
'''
    result = subprocess.run([sys.executable, '-I', '-S', '-c', code, str(SOURCE)],
        capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'restored'


@LINUX
def test_real_load_uses_declared_cpu_before_scope_entry_and_retains_actual_times(tmp_path):
    (tmp_path / 'cgroup.procs').write_text('')
    fixture = tmp_path / 'fixture'
    fixture.write_bytes(b'unchanged')
    cpu = min(os.sched_getaffinity(0))
    result = subprocess.run([sys.executable, '-I', '-S', '-c', probe.WORKER,
        str(tmp_path), str(fixture), '64', str(cpu)], capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, result.stderr
    value = json.loads(result.stdout)
    assert value['affinity_cpus'] == [cpu] and value['opens'] == 64
    assert value['finished_monotonic_nanoseconds'] > value['started_monotonic_nanoseconds']
    assert value['elapsed_nanoseconds'] == (
        value['finished_monotonic_nanoseconds'] - value['started_monotonic_nanoseconds'])
    assert (tmp_path / 'cgroup.procs').read_text() == str(value['pid'])
    assert fixture.read_bytes() == b'unchanged'


@LINUX
def test_real_owner_and_load_preserve_a_two_cpu_allowance(tmp_path):
    cpus = sorted(os.sched_getaffinity(0))[:2]
    if len(cpus) != 2:
        pytest.skip('two eligible CPUs required')
    (tmp_path / 'cgroup.procs').write_text('')
    fixture = tmp_path / 'fixture'
    fixture.write_bytes(b'unchanged')
    code = r'''
import importlib.util,json,os,subprocess,sys
spec=importlib.util.spec_from_file_location('placement',sys.argv[1])
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
cpus=json.loads(sys.argv[2]);before=os.sched_getaffinity(0)
with p.own_cpu_placement(cpus):
    assert os.sched_getaffinity(0)==set(cpus)
    child=subprocess.run([sys.executable,'-I','-S','-c',p.WORKER,
        sys.argv[3],sys.argv[4],'64',','.join(map(str,cpus))],
        capture_output=True,text=True,timeout=5,check=True)
    assert json.loads(child.stdout)['affinity_cpus']==cpus
assert os.sched_getaffinity(0)==before
print('restored')
'''
    result = subprocess.run([sys.executable, '-I', '-S', '-c', code, str(SOURCE),
        json.dumps(cpus), str(tmp_path), str(fixture)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'restored'
    assert fixture.read_bytes() == b'unchanged'


@LINUX
def test_real_larger_observer_mask_keeps_load_on_two_other_cpus(tmp_path):
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) < 5:
        pytest.skip('two producer and at least three observer CPUs required')
    (tmp_path / 'cgroup.procs').write_text('')
    fixture = tmp_path / 'fixture'
    fixture.write_bytes(b'unchanged')
    code = r'''
import importlib.util,json,os,subprocess,sys
spec=importlib.util.spec_from_file_location('placement',sys.argv[1])
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
cpus=json.loads(sys.argv[2]);producer,observer=cpus[:2],cpus[2:]
before=os.sched_getaffinity(0)
with p.own_cpu_placement(observer):
    helper=subprocess.Popen([sys.executable,'-I','-S','-c','import time; time.sleep(30)'])
    try:
        assert p.owned_placement(helper,observer)['affinity_cpus']==observer
        child=subprocess.run([sys.executable,'-I','-S','-c',p.WORKER,
            sys.argv[3],sys.argv[4],'64',','.join(map(str,producer))],
            capture_output=True,text=True,timeout=5,check=True)
        assert json.loads(child.stdout)['affinity_cpus']==producer
        assert p.owned_placement(helper,observer)['affinity_cpus']==observer
        assert os.sched_getaffinity(0)==set(observer)
    finally:
        helper.terminate();helper.wait(timeout=5)
assert os.sched_getaffinity(0)==before
print('larger-mask-restored')
'''
    result = subprocess.run([sys.executable, '-I', '-S', '-c', code, str(SOURCE),
        json.dumps(cpus), str(tmp_path), str(fixture)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'larger-mask-restored'
    assert fixture.read_bytes() == b'unchanged'


@LINUX
def test_failed_load_placement_cannot_register_or_open_the_fixture(tmp_path):
    scope = tmp_path / 'cgroup.procs'
    scope.write_text('not-entered')
    fixture = tmp_path / 'fixture'
    fixture.write_bytes(b'unchanged')
    cpu = max(os.sched_getaffinity(0)) + 1048576
    result = subprocess.run([sys.executable, '-I', '-S', '-c', probe.WORKER,
        str(tmp_path), str(fixture), '64', str(cpu)], capture_output=True, timeout=5)
    assert result.returncode != 0 and not result.stdout
    assert scope.read_text() == 'not-entered'
    assert fixture.read_bytes() == b'unchanged'
