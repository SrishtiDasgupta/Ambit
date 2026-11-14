from __future__ import annotations

import json

import pytest

from src.ambit.controller_capture_qualification import (
    assess_passive_executables, qualification_contract, require_complete_qualification_launch,
)
from tests.ambit.test_controller_passive_executable_capture import complete, System


def test_passive_control_checks_replayed_occurrences_without_claiming_content(tmp_path, monkeypatch):
    _, options, session = complete(tmp_path, monkeypatch, System())
    report = session.stop(controller_finished_boottime_ns=180)
    rows = [json.loads(line) for line in (options['output_directory'] / 'executions.jsonl').read_bytes().splitlines()]
    checked = assess_passive_executables(report, rows, expected_count=1)
    assert checked['passive_exec_occurrences_qualified'] is True
    assert checked['observed_execution_count'] == 1
    assert checked['content_identity_qualified'] is False
    assert checked['resolved_executable_count'] == 0
    assert checked['unresolved_executable_count'] == 1
    duplicated = {**report, **{key: 2 for key in ('native_execution_count', 'successful_exec_observation_count',
        'matched_successful_exec_count', 'unresolved_executable_count', 'unresolved_successful_exec_content_count')}}
    with pytest.raises(ValueError, match='occurrence'):
        assess_passive_executables(duplicated, rows * 2, expected_count=2)
    with pytest.raises(ValueError, match='occurrence'):
        assess_passive_executables(report, rows, expected_count=2)
    for key, value in [('workflow_attribution', 'unresolved'), ('executable_sha256', 'a' * 64),
                       ('native_join_status', 'native-match-ambiguous'), ('uncertain', False)]:
        changed = [{**rows[0], key: value}]
        with pytest.raises(ValueError, match='occurrence'):
            assess_passive_executables(report, changed, expected_count=1)


def test_empty_native_inventory_cannot_pass_a_positive_control(tmp_path, monkeypatch):
    from dataclasses import replace
    def change(rows):
        return rows[0], replace(rows[-1], kernel_events_observed=0, ring_events_submitted=0,
                               userspace_events_received=0, observations_written=0)
    _, options, session = complete(tmp_path, monkeypatch, System(change))
    report = session.stop(controller_finished_boottime_ns=180)
    rows = [json.loads(line) for line in (options['output_directory'] / 'executions.jsonl').read_bytes().splitlines()]
    with pytest.raises(ValueError, match='occurrence'):
        assess_passive_executables(report, rows, expected_count=1)


def test_passive_engineering_contract_has_its_own_scope_and_keeps_unknown_identity():
    kwargs = dict(filesystem_probe_sha256='a' * 64, executable=True, network_probe_sha256='b' * 64, arguments=True)
    legacy = qualification_contract('table-summary', 8, **kwargs)
    passive = qualification_contract('table-summary', 8, passive=True, **kwargs)
    assert legacy['schema_version'] == 'ambit.controller-capture-engineering-contract/v0.5'
    assert passive['schema_version'] == 'ambit.controller-capture-engineering-contract/v0.6'
    assert passive['scope'] == 'controller-passive-execution-and-other-declared-source-checks'
    assert passive['permission_stream_required'] is False
    assert passive['content_identity_qualified'] is False
    assert passive['expected_successful_execs'] == 9
    assert passive['scientific_measurement'] is False
    with pytest.raises(ValueError):
        qualification_contract('table-summary', 8, passive=True)


def test_incomplete_native_launch_reports_failed_source_before_opening_complete_package():
    # Minimal shape of the retained White Lion passive-launch-001 receipt.
    receipt = {'schema_version': 'ambit.controller-launch-incomplete-receipt/v0.1',
        'manifest_sha256': None, 'launch_result': {
            'schema_version': 'ambit.controller-launch-incomplete/v0.1',
            'process_returncode': 0, 'observation_complete': False,
            'observation_failures': {'credentials/health': {'error_type': 'ValueError', 'errno': None},
                                     'credentials/finalize': {'error_type': 'ValueError', 'errno': None}}}}
    with pytest.raises(ValueError, match='capture incomplete') as raised:
        require_complete_qualification_launch(receipt)
    assert 'return code=0' in str(raised.value)
    assert 'credentials/health:ValueError' in str(raised.value)
    assert 'launch-result.json' not in str(raised.value)


@pytest.mark.parametrize('code', [0, 7])
def test_complete_capture_keeps_success_and_declared_failure_distinct(code):
    receipt = {'schema_version': 'ambit.controller-launch-receipt/v0.7', 'manifest_sha256': 'a' * 64,
               'launch_result': {'schema_version': 'ambit.controller-launch-result/v0.7', 'process_returncode': code}}
    assert require_complete_qualification_launch(receipt) is receipt
    with pytest.raises(ValueError, match='capture incomplete'):
        require_complete_qualification_launch({**receipt, 'manifest_sha256': None})
    with pytest.raises(ValueError, match='capture incomplete'):
        require_complete_qualification_launch({**receipt,
            'launch_result': {**receipt['launch_result'], 'observation_complete': False}})
