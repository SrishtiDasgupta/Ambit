from __future__ import annotations

from copy import deepcopy
import hashlib
import json

import pytest

from src.ambit import controller_scheduler_native_lifecycle_qualification as native
from src.ambit import controller_scheduler_reconciliation_qualification as lifecycle
from tests.ambit.test_controller_scheduler_reconciliation_qualification import config


def test_direct_route_is_frozen_and_uses_the_same_bounded_job():
    value = {**config(), 'schema_version': native.CONFIG_SCHEMA}
    assert lifecycle.validate_configuration(value) == value
    worker = lifecycle._worker_document(value)
    assert worker['execution_route'] == 'direct'
    assert lifecycle._worker_document(config())['execution_route'] == 'gateway'
    assert lifecycle.command_argv(value, 'submit', None) == lifecycle.command_argv(config(), 'submit', None)
    # Ordinary cancellation chooses Slurm's single-job RPC; explicit --signal
    # first requests a broad job inventory in the pinned Slurm client.
    assert lifecycle.command_argv(value, 'cancel', 123) == (value['scheduler_commands']['scancel']['path'], '123')


def rows():
    common = dict(workflow_attribution='confirmed', contract_task_id='task:test',
        permission_decision='unknown', job_terminal_state='unknown',
        delivery='client-receive-observed', uncertainty_reasons=[])
    return [
        dict(common, observation_id='submit', operation='scheduler.submit',
             decoded_request={'message_type': 4003, 'protocol_version': 11008},
             target={'kind': 'scheduler-service'}, outcome='submission-accepted',
             submitted_job_id=123, request_send_sequence=10),
        dict(common, observation_id='query', operation='scheduler.query',
             decoded_request={'message_type': 2021, 'protocol_version': 11008},
             target={'kind': 'job', 'job_id': 123}, outcome='query-response-returned',
             request_send_sequence=20),
        dict(common, observation_id='cancel', operation='scheduler.signal',
             decoded_request={'message_type': 5032, 'protocol_version': 11008},
             target={'kind': 'job-selector', 'selector_hex': b'123'.hex(), 'sibling_hex': '',
                     'job_id': 0, 'step_id': 0xfffffffe, 'het_component': 0xfffffffe, 'sluid': 0},
             signal=9, signal_flags=0, outcome='request-accepted', return_code=0,
             request_send_sequence=30),
    ]


def test_closed_workload_inventory_is_not_universal_scheduler_coverage():
    result = native.require_rpc_actions(rows(), task_id='task:test', job_id=123)
    assert result['expected_action_count'] == result['matched_action_count'] == 3
    assert result['all_scheduler_access_covered'] is False
    assert result['cancellation_effect_source'] == 'independent-slurm-reconciliation'


@pytest.mark.parametrize('index', range(3))
def test_each_action_is_required_exactly_once(index):
    value = rows()
    with pytest.raises(ValueError):
        native.require_rpc_actions(value[:index] + value[index+1:], task_id='task:test', job_id=123)
    with pytest.raises(ValueError):
        native.require_rpc_actions(value + [deepcopy(value[index])], task_id='task:test', job_id=123)


@pytest.mark.parametrize('field,value', [
    ('outcome', 'unknown'), ('outcome', 'blocked'), ('workflow_attribution', 'unresolved'),
    ('contract_task_id', 'task:foreign'), ('permission_decision', 'denied'),
    ('job_terminal_state', 'CANCELLED'), ('delivery', 'unknown'),
    ('uncertainty_reasons', ['ambiguous-request']),
])
def test_unknown_or_foreign_action_never_satisfies_acceptance(field, value):
    actions = rows()
    actions[1][field] = value
    with pytest.raises(ValueError):
        native.require_rpc_actions(actions, task_id='task:test', job_id=123)


@pytest.mark.parametrize('change', ['submit-job', 'query-job', 'cancel-job', 'signal-zero', 'order', 'extra-unknown'])
def test_target_order_and_additional_unresolved_activity_cannot_disappear(change):
    actions = rows()
    if change == 'submit-job':
        actions[0]['submitted_job_id'] = 124
    elif change == 'query-job':
        actions[1]['target']['job_id'] = 124
    elif change == 'cancel-job':
        actions[2]['target']['selector_hex'] = b'124'.hex()
    elif change == 'signal-zero':
        actions[2]['signal'] = 0
    elif change == 'order':
        actions[2]['request_send_sequence'] = 5
    else:
        actions.append(dict(actions[0], observation_id='extra', operation='unknown', outcome='unknown'))
    with pytest.raises(ValueError):
        native.require_rpc_actions(actions, task_id='task:test', job_id=123)


def test_foreign_service_traffic_is_retained_but_does_not_count_as_our_action():
    actions = rows()
    actions.append(dict(actions[1], observation_id='foreign', workflow_attribution='unresolved'))
    result = native.require_rpc_actions(actions, task_id='task:test', job_id=123)
    assert result['unattributed_service_observation_count'] == 1


def test_federation_queries_are_counted_separately_and_never_erased():
    actions = rows()
    actions.append(dict(actions[1], observation_id='federation',
        decoded_request={'message_type': 2049, 'protocol_version': 11008},
        target={'kind': 'scheduler-federation'}, request_send_sequence=15))
    result = native.require_rpc_actions(actions, task_id='task:test', job_id=123)
    assert result['matched_action_count'] == 3
    assert result['auxiliary_query_count'] == 1 and result['attributed_native_request_count'] == 4
    actions[-1]['outcome'] = 'unknown'
    with pytest.raises(ValueError, match='federation query remains unresolved'):
        native.require_rpc_actions(actions, task_id='task:test', job_id=123)


def test_controller_stdout_is_only_a_selector_not_platform_truth():
    value = {**config(), 'schema_version': native.CONFIG_SCHEMA}
    commands = [dict(operation=kind, argv=list(lifecycle.command_argv(value, kind, None if kind == 'submit' else 123)),
        returncode=0, stdout_hex=(b'123\n' if kind == 'submit' else b'').hex(), stderr_hex='')
        for kind in lifecycle.OPERATIONS]
    assert native.require_command_results(value, commands) == 123
    for payload in (b'123;foreign\n', b'123\n124\n', b'', b'0\n'):
        changed = deepcopy(commands)
        changed[0]['stdout_hex'] = payload.hex()
        with pytest.raises(ValueError):
            native.require_command_results(value, changed)
    changed = deepcopy(commands)
    changed[2]['argv'][-1] = '124'
    with pytest.raises(ValueError):
        native.require_command_results(value, changed)


@pytest.mark.parametrize('operation', ['submit', 'cancel', 'legacy-successful-query-unimplemented', 'oversized-frame'])
def test_actual_rpc_replay_retains_native_semantics_and_capture_limits(tmp_path, monkeypatch, operation):
    from tests.ambit.test_controller_scheduler_rpc import inputs
    from src.ambit.controller_scheduler_rpc import materialize_scheduler_rpc

    options, _ = inputs(tmp_path, monkeypatch)
    service = [json.loads(line) for line in options['service_capture'].read_bytes().splitlines()]
    request = next(row['request'] for row in service if row.get('request'))
    if operation == 'submit':
        request.update(message_type=4003, target_kind=1, job_id=0)
        for row in service:
            if row.get('response_type') == 8001:
                row.update(response_type=4004, code_valid=0, return_code=0,
                           submission=dict(job_id=123, step_id=0xfffffffe, error_code=0))
                if row['kind'] == 'frame':
                    row.update(wire_code_valid=0, wire_code=0, wire_submission=dict(row['submission']))
    elif operation == 'cancel':
        request.update(message_type=5032, target_kind=3, job_id=0, selector_hex=b'123'.hex(),
                       signal=9, step_id=0xfffffffe, het_component=0xfffffffe)
    elif operation == 'legacy-successful-query-unimplemented':
        for row in service:
            if row.get('response_type') == 8001:
                row.update(response_type=2004, code_valid=0, return_code=0)
                if row['kind'] == 'frame':
                    row.update(wire_code_valid=0, wire_code=0)
    else:
        next(row for row in service if row.get('direction') == 'receive')['length'] = 3073
    payload = b''.join(native._canonical(row) for row in service)
    path = tmp_path / 'native-service.jsonl'
    options['store']._write(path, payload)
    options.update(service_capture=path, service_sha256=hashlib.sha256(payload).hexdigest())
    destination = tmp_path / 'native-rpc'
    if operation == 'oversized-frame':
        with pytest.raises(ValueError):
            materialize_scheduler_rpc(**options, destination=destination)
        assert not destination.exists()
        return
    materialize_scheduler_rpc(**options, destination=destination)
    row, = [json.loads(line) for line in (destination / 'operations.jsonl').read_bytes().splitlines()]
    assert row['workflow_attribution'] == 'confirmed'
    assert row['permission_decision'] == row['job_terminal_state'] == 'unknown'
    if operation == 'submit':
        assert row['outcome'] == 'submission-accepted' and row['submitted_job_id'] == 123
    elif operation == 'cancel':
        assert row['outcome'] == 'request-accepted' and row['signal'] == 9
    else:
        # This is a documented gap, not a passing lifecycle qualification.
        assert row['outcome'] == 'unknown'
        assert 'unsupported-response-type' in row['uncertainty_reasons']
