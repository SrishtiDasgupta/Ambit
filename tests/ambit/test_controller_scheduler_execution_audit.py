from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.controller_scheduler_execution_audit import ClientExec, GatewayCommand, compare_executions


def execution(sequence=10, **changes):
    return replace(ClientExec(sequence, 'process:client', 'process:gateway', 'a' * 64, 150, True), **changes)


def gateway(sequence=1, **changes):
    return replace(GatewayCommand(sequence, 'process:gateway', 'a' * 64, 100, 200, 'succeeded'), **changes)


def audit(execs, registrations=(), *, complete=True):
    return compare_executions(execs=tuple(execs), registrations=tuple(registrations),
        selected_digests=('a' * 64,), registered_coverage_complete=complete)


def test_matches_native_birth_lineage_digest_and_interval_without_using_paths():
    report = audit([execution()], [gateway()])
    assert report['matched_execution_count'] == 1
    assert report['executions'][0]['registered_sequence'] == 1
    assert report['executions'][0]['scheduler_outcome'] == 'succeeded'
    assert report['all_scheduler_access_covered'] is False
    assert report['not_applicable_established'] is False


def test_direct_client_execution_is_retained_when_inventory_is_empty():
    report = audit([execution(parent_process_vertex_id='process:controller')])
    assert report['unaccounted_execution_count'] == 1
    assert report['executions'][0]['scheduler_outcome'] == 'unknown'
    assert report['executions'][0]['successful_exec_observed'] is True


@pytest.mark.parametrize('changes', [dict(parent_process_vertex_id='process:other-birth'), dict(boot_ns=200)])
def test_pid_name_or_command_similarity_cannot_replace_exact_lineage_and_lifetime(changes):
    assert audit([execution(**changes)], [gateway()])['unaccounted_execution_count'] == 1


def test_different_executable_bytes_are_not_inferred_from_the_observed_filename():
    report = audit([execution(executable_sha256='b' * 64)], [gateway()])
    assert report['selected_execution_count'] == 0
    assert report['other_execution_count'] == 1
    assert report['registrations_without_unique_exec'] == [1]
    assert report['all_scheduler_access_covered'] is False


@pytest.mark.parametrize('outcome', ['failed', 'unknown'])
def test_exec_success_does_not_promote_failed_or_unknown_scheduler_outcomes(outcome):
    row = audit([execution()], [gateway(outcome=outcome)])['executions'][0]
    assert row['successful_exec_observed'] is True
    assert row['scheduler_outcome'] == outcome
    assert row['scheduler_outcome_uncertain'] is (outcome == 'unknown')


def test_missing_identity_and_incomplete_registration_remain_uncertain():
    for value, complete in ((execution(lineage_confirmed=False), True), (execution(), False),
                            (execution(executable_sha256=None), True)):
        report = audit([value], complete=complete)
        assert report['unaccounted_execution_count'] == 0
        assert report['unresolved_execution_count'] == 1
        assert report['executions'][0]['uncertain'] is True


def test_overlapping_registrations_and_repeated_execs_are_not_greedily_assigned():
    report = audit([execution()], [gateway(), gateway(2)])
    assert report['matched_execution_count'] == 0
    assert report['executions'][0]['candidate_registered_sequences'] == [1, 2]
    assert report['executions'][0]['uncertain'] is True
    report = audit([execution(), execution(11, boot_ns=160)], [gateway()])
    assert report['matched_execution_count'] == 0
    assert report['unresolved_execution_count'] == 2
    assert report['registrations_without_unique_exec'] == [1]


def test_no_observed_clients_is_not_scheduler_non_applicability():
    report = audit([])
    assert report['selected_execution_count'] == 0
    assert report['not_applicable_established'] is False
    assert report['all_scheduler_access_covered'] is False


def test_duplicate_evidence_is_rejected_and_input_order_is_irrelevant():
    with pytest.raises(ValueError, match='duplicate'):
        audit([execution(), execution()])
    with pytest.raises(ValueError, match='duplicate'):
        audit([execution()], [gateway(), gateway()])
    first, second = execution(), execution(11, parent_process_vertex_id='process:direct')
    assert audit([first, second], [gateway()]) == audit([second, first], [gateway()])


@pytest.mark.parametrize('changes', [dict(boot_ns=True), dict(source_sequence=0), dict(executable_sha256='invalid'),
                                    dict(lineage_confirmed='yes')])
def test_malformed_native_facts_cannot_enter_comparison(changes):
    with pytest.raises(ValueError):
        execution(**changes)
