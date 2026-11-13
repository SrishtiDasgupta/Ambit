from __future__ import annotations

from copy import deepcopy

import pytest

from src.ambit.executable_mount_coverage_diagnostic import CASES, assess_case, assess_matrix


def cell(case: str, *, observed: bool = True) -> dict:
    identity = dict(device_major=252, device_minor=1, inode=42, file_size=123,
                    ctime_ns=100, executable_sha256='a' * 64)
    if case.startswith('new-filesystem'):
        identity.update(device_major=0, device_minor=99)
    return dict(case=case, child_pid=123, parent_mount_namespace=10,
        child_mount_namespace=10 if case == 'host-mount' else 11,
        host_identity=dict(device_major=252, device_minor=1, inode=42, file_size=123,
                           ctime_ns=100, executable_sha256='a' * 64),
        target_identity=identity, target_exit_code=0, errors=[], queue_overflows=0,
        events=[dict(caller_pid=123, identity=identity, mark='explicit-new-mount'
                     if case.endswith('explicit-mark') else 'host-mount')] if observed else [])


def test_distinguishes_missing_mount_events_from_failed_or_incomplete_controls():
    assert assess_case(cell('host-mount')) == 'observed'
    assert assess_case(cell('cloned-mount', observed=False)) == 'not-observed'
    for changes in ({'target_exit_code': 125}, {'queue_overflows': 1}, {'errors': ['read failed']},
                    {'target_exit_code': False}, {'queue_overflows': False}):
        value = cell('cloned-mount', observed=False)
        value.update(changes)
        assert assess_case(value) == 'inconclusive'


@pytest.mark.parametrize('field,value', [('inode', 43), ('executable_sha256', 'b' * 64), ('ctime_ns', 101)])
def test_matching_path_or_process_does_not_replace_exact_handle_identity(field, value):
    value_cell = cell('host-mount')
    value_cell['events'] = deepcopy(value_cell['events'])
    value_cell['events'][0]['identity'][field] = value
    assert assess_case(value_cell) == 'not-observed'
    value_cell['events'][0]['identity'] = value_cell['target_identity']
    value_cell['events'][0]['caller_pid'] = 999
    assert assess_case(value_cell) == 'not-observed'


def test_topology_must_be_established_before_absence_can_be_interpreted():
    value = cell('cloned-mount', observed=False)
    value['child_mount_namespace'] = value['parent_mount_namespace']
    assert assess_case(value) == 'inconclusive'
    value = cell('new-filesystem-unmarked', observed=False)
    value['target_identity'] = value['host_identity']
    assert assess_case(value) == 'inconclusive'


def test_matrix_requires_both_positive_controls_and_never_claims_apptainer_qualification():
    cells = [cell(case, observed=case in ('host-mount', 'new-filesystem-explicit-mark')) for case in CASES]
    report = assess_matrix(cells)
    assert report['assessment'] == 'mount-coverage-gap-reproduced'
    assert report['full_workflow_qualified'] is False
    assert report['retained_apptainer_cause_proven'] is False
    cells[-1]['events'] = []
    assert assess_matrix(cells)['assessment'] == 'inconclusive'
    with pytest.raises(ValueError, match='case inventory'):
        assess_matrix(cells[:-1])


def test_all_observed_is_not_misreported_as_a_gap():
    assert assess_matrix([cell(case) for case in CASES])['assessment'] == 'gap-not-reproduced'


def test_explicit_mount_positive_control_requires_an_event_from_that_watch():
    value = cell('new-filesystem-explicit-mark')
    value['events'][0]['mark'] = 'host-mount'
    assert assess_case(value) == 'not-observed'


def filesystem_cell(case: str, *, observed: bool = True) -> dict:
    value = cell(case, observed=observed)
    value['mark_scope'] = 'filesystem'
    for event in value['events']:
        event['mark'] = 'explicit-new-filesystem' if case.endswith('explicit-mark') else 'host-filesystem'
    return value


def test_filesystem_watch_can_demonstrate_clone_coverage_without_claiming_new_filesystems():
    cells = [filesystem_cell(case, observed=case != 'new-filesystem-unmarked') for case in CASES]
    result = assess_matrix(cells, mark_scope='filesystem')
    assert result['cloned_mount_observation'] == 'observed'
    assert result['new_filesystem_unwatched_observation'] == 'not-observed'
    assert result['assessment'] == 'mount-coverage-gap-reproduced'
    assert result['new_filesystem_automatic_coverage_established'] is False
    assert result['full_workflow_qualified'] is False


def test_mixed_watch_modes_cannot_support_one_matrix_claim():
    cells = [filesystem_cell(case) for case in CASES]
    cells[1]['mark_scope'] = 'mount'
    with pytest.raises(ValueError, match='watch scope'):
        assess_matrix(cells, mark_scope='filesystem')
    cells[1]['mark_scope'] = 'automatic'
    with pytest.raises(ValueError, match='watch scope'):
        assess_case(cells[1])


def test_legacy_mount_event_cannot_be_relabelled_as_filesystem_watch_evidence():
    value = cell('cloned-mount')
    value['mark_scope'] = 'filesystem'
    assert assess_case(value) == 'not-observed'
