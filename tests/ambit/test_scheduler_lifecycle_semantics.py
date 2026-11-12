from __future__ import annotations

from copy import deepcopy
import pytest

from src.ambit.scheduler_boundary_pair_diagnostic import analyze_boundary_pair
from src.ambit.scheduler_boundary_semantics import LIFECYCLE_SCHEMA
from tests.ambit.test_scheduler_boundary_pair_diagnostic import split_capture
from tests.ambit.test_scheduler_boundary_semantics import upgrade


def lifecycle_pair(message=2021, response=2004):
    client, service = (upgrade(rows, message_type=message) for rows in split_capture())
    for rows in (client, service):
        rows[0].update(schema=LIFECYCLE_SCHEMA, capture_started_boot_ns=100,
                       frame_part_bytes=16384, frame_max_bytes=49152)
        rows[-1]['capture_finished_boot_ns'] = 200
        for row in rows[1:-1]:
            row.update(boot_ns=150, cgroup_id=42)
            if row['kind'] == 'frame':
                row['wire_data_response_valid'] = 0
    for row in service[1:-1]:
        if row.get('request') and message == 2049:
            row['request']['target_kind'] = 1
        if row.get('response_type') == 8001:
            row.update(response_type=response, code_valid=0, return_code=0)
            if row['kind'] == 'frame':
                row.update(wire_code_valid=0, wire_code=0, wire_data_response_valid=1)
    return client, service


@pytest.mark.parametrize('message,response,target', [
    (2021, 2004, {'kind': 'job', 'job_id': 42}),
    (2049, 2050, {'kind': 'scheduler-federation'}),
])
def test_typed_data_reply_has_a_narrow_meaning_and_independent_delivery(message, response, target):
    pair = lifecycle_pair(message, response)
    before = deepcopy(pair)
    row, = analyze_boundary_pair(*pair)['operation_observations']
    assert row['operation'] == 'scheduler.query' and row['target'] == target
    assert row['outcome'] == 'query-response-returned'
    assert row['return_code'] is None
    assert row['permission_decision'] == row['job_terminal_state'] == 'unknown'
    assert row['delivery'] == 'client-receive-observed'
    assert not row['uncertainty_reasons']
    assert pair == before


@pytest.mark.parametrize('change', ['wire-unconfirmed', 'wrong-reply', 'failed-send', 'different-delivery'])
def test_query_data_cannot_hide_bad_wire_or_delivery(change):
    client, service = lifecycle_pair()
    if change == 'wire-unconfirmed':
        for row in service:
            if row.get('wire_data_response_valid'):
                row['wire_data_response_valid'] = 0
    elif change == 'wrong-reply':
        for row in service:
            if row.get('response_type') == 2004:
                row['response_type'] = 2050
    elif change == 'failed-send':
        next(row for row in service if row.get('operation') == 'response' and row['phase'] == 'end')['result'] = 5
    else:
        next(row for row in client if row.get('direction') == 'receive')['message_sha256'] = 'f' * 64
    row, = analyze_boundary_pair(client, service)['operation_observations']
    if change in ('wire-unconfirmed', 'wrong-reply'):
        assert row['outcome'] == 'unknown' and row['uncertainty_reasons']
    else:
        assert row['delivery'] == 'unknown'
    assert row['permission_decision'] == row['job_terminal_state'] == 'unknown'


@pytest.mark.parametrize('length', [3073, 16000, 49152])
def test_larger_complete_frames_are_supported_only_by_the_declared_new_capture(length):
    pair = lifecycle_pair()
    for rows in pair:
        for row in rows:
            if row.get('kind') == 'frame':
                row['length'] = length
    sent = next(row for row in pair[0] if row.get('direction') == 'send')
    completed = next(row for row in pair[0] if row.get('kind') == 'call'
                     and row.get('call_id') == sent['call_id'] and row.get('phase') == 'end')
    # Slurm's successful client send includes the four-byte framing prefix.
    completed['result'] = length + 4
    assert analyze_boundary_pair(*pair)['operation_observations'][0]['delivery'] == 'client-receive-observed'
    pair[0][0]['frame_max_bytes'] = 1000000
    with pytest.raises(ValueError, match='bound'):
        analyze_boundary_pair(*pair)


def test_large_frame_with_the_old_short_send_result_cannot_confirm_delivery():
    pair = lifecycle_pair()
    for rows in pair:
        for row in rows:
            if row.get('kind') == 'frame':
                row['length'] = 16000
    # Matching endpoint frame hashes cannot override a contradictory send count.
    row, = analyze_boundary_pair(*pair)['operation_observations']
    assert row['delivery'] == 'unknown'
    assert row['client_identity'] is None
    assert 'client-request-attribution-unresolved' in row['uncertainty_reasons']


@pytest.mark.parametrize('change', ['oversized', 'loss', 'read-failure', 'missing-wire-field', 'boolean-wire-field', 'code-on-data-reply'])
def test_incomplete_lifecycle_capture_cannot_be_admitted(change):
    pair = lifecycle_pair()
    if change == 'oversized':
        next(row for row in pair[0] if row.get('kind') == 'frame')['length'] = 49153
    elif change == 'loss':
        pair[0][-1]['lost'] = 1
    elif change == 'read-failure':
        pair[0][-1]['read_failures'] = 1
    else:
        row = next(row for row in pair[1] if row.get('wire_data_response_valid'))
        if change == 'missing-wire-field':
            del row['wire_data_response_valid']
        elif change == 'boolean-wire-field':
            row['wire_data_response_valid'] = True
        else:
            row['code_valid'] = 1
    with pytest.raises(ValueError):
        analyze_boundary_pair(*pair)
