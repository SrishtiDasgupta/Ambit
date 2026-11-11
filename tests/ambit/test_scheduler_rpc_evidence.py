"""Contract tests do not qualify a producer or turn fixtures into platform truth."""
from __future__ import annotations

import copy
import hashlib
import json

import pytest

from src.ambit.scheduler_rpc_evidence import replay_scheduler_rpc_stream, SCHEMA

SERVICE = dict(host='host', boot_id='a'*32, invocation_id='b'*32, pid=42,
               start_ticks=123, network_namespace=456)


def context():
    return dict(record_kind='context', schema_version=SCHEMA, service=copy.deepcopy(SERVICE),
                producer_instance_id='c'*32, abi_sha256='d'*64, runtime_sha256='e'*64,
                semantics_sha256='f'*64)


def events(outcome=None, delivery='failed'):
    result = [dict(kind='connection_open', connection_id=1),
              dict(kind='request_received', connection_id=1, request_id=2, ordinal=1,
                   message_type=100, protocol_version=1),
              dict(kind='authentication', request_id=2, decision='accepted'),
              dict(kind='dispatch', request_id=2)]
    if outcome:
        result.append(dict(kind='scheduler_result', request_id=2, outcome=outcome,
                           result_code=0 if outcome == 'succeeded' else 7))
    result += [dict(kind='reply_delivery', request_id=2, outcome=delivery),
               dict(kind='request_end', request_id=2), dict(kind='connection_close', connection_id=1)]
    return result


def payload(items, *, losses=0, header=None, terminal_changes=None):
    terminal = dict(record_kind='terminal', events_observed=len(items)+losses,
        events_written=len(items), dropped_events=losses, identity_failures=0, write_failures=0)
    terminal.update(terminal_changes or {})
    records = [header or context()] + [dict(record_kind='event', sequence=i, **event)
        for i, event in enumerate(items, 1)] + [terminal]
    return b''.join((json.dumps(r, sort_keys=True, separators=(',', ':'))+'\n').encode() for r in records)


def replay(raw, **kwargs):
    args = dict(expected_sha256=hashlib.sha256(raw).hexdigest(), expected_service=SERVICE,
        expected_abi_sha256='d'*64, expected_runtime_sha256='e'*64,
        expected_semantics_sha256='f'*64)
    args.update(kwargs)
    return replay_scheduler_rpc_stream(raw, **args)


def test_unknown_outcome_never_becomes_blocked_from_failed_delivery():
    result = replay(payload(events()))
    request = result['requests'][0]
    assert request['scheduler_outcome'] == 'unknown'
    assert request['reply_outcome'] == 'failed'
    assert request['outcome_uncertain'] is True
    assert request['client_attribution'] == 'unresolved'
    assert result['measurement_admissible'] is False
    assert result['platform_qualified'] is False


@pytest.mark.parametrize('outcome', ['succeeded', 'failed', 'denied', 'unknown'])
def test_operation_outcome_and_delivery_are_independent(outcome):
    result = replay(payload(events(outcome, 'delivered')))
    request = result['requests'][0]
    assert request['scheduler_outcome'] == outcome
    assert request['outcome_uncertain'] is (outcome == 'unknown')
    assert request['reply_outcome'] == 'delivered'


def test_authentication_rejection_is_not_a_scheduler_operation_result():
    items=events()
    items[2]['decision']='rejected'
    del items[3]
    request=replay(payload(items))['requests'][0]
    assert request['authentication'] == 'rejected'
    assert request['scheduler_outcome'] == 'unknown'


def test_explicit_scheduler_admission_denial_can_precede_dispatch():
    items=events('denied')
    del items[3]
    request=replay(payload(items))['requests'][0]
    assert request['scheduler_outcome'] == 'denied'
    assert request['dispatched'] is False


def test_authentication_cannot_arrive_after_reply_delivery():
    items=events()
    del items[3]
    authentication=items.pop(2)
    items.insert(3, authentication)
    with pytest.raises(ValueError):
        replay(payload(items))


def test_missing_end_and_loss_remain_visible_even_after_known_result():
    result=replay(payload(events('succeeded')[:-2], losses=3))
    assert result['capture_complete'] is False
    assert result['trace_quality'] == 'incomplete'
    assert result['requests'][0]['scheduler_outcome'] == 'succeeded'
    assert result['requests'][0]['evidence_uncertain'] is True
    assert result['requests'][0]['ended'] is False


def test_reused_request_or_connection_id_and_foreign_reference_rejected():
    for change in ('duplicate', 'foreign', 'reuse', 'after_end', 'ordinal'):
        items=events()
        if change=='duplicate':
            items.insert(2, copy.deepcopy(items[1]))
        elif change=='foreign':
            items[3]['request_id']=99
        elif change=='reuse':
            items.append(dict(kind='connection_open', connection_id=1))
        elif change=='ordinal':
            items[1]['ordinal']=2
        else:
            items.insert(-1, dict(kind='scheduler_result', request_id=2, outcome='succeeded', result_code=0))
        with pytest.raises(ValueError):
            replay(payload(items))


def test_simultaneous_requests_are_joined_by_identity_not_arrival_proximity():
    items=[dict(kind='connection_open',connection_id=1),
           dict(kind='request_received',connection_id=1,request_id=2,ordinal=1,message_type=10,protocol_version=1),
           dict(kind='request_received',connection_id=1,request_id=3,ordinal=2,message_type=20,protocol_version=1),
           dict(kind='authentication',request_id=2,decision='accepted'),
           dict(kind='authentication',request_id=3,decision='accepted'),
           dict(kind='dispatch',request_id=2), dict(kind='dispatch',request_id=3),
           dict(kind='scheduler_result',request_id=3,outcome='failed',result_code=4),
           dict(kind='scheduler_result',request_id=2,outcome='succeeded',result_code=0),
           dict(kind='request_end',request_id=2),dict(kind='request_end',request_id=3),
           dict(kind='connection_close',connection_id=1)]
    result=replay(payload(items))
    assert [r['scheduler_outcome'] for r in result['requests']]==['succeeded','failed']


@pytest.mark.parametrize('change', ['service','abi','runtime','semantics','source'])
def test_all_external_pins_and_service_lifetime_must_match(change):
    raw=payload(events())
    args={}
    if change=='service':
        args['expected_service']={**SERVICE,'start_ticks':999}
    else:
        key={'abi':'expected_abi_sha256','runtime':'expected_runtime_sha256',
             'semantics':'expected_semantics_sha256','source':'expected_sha256'}[change]
        args[key]='0'*64
    with pytest.raises(ValueError):
        replay(raw,**args)


@pytest.mark.parametrize('changes', [dict(events_written=1),dict(events_observed=100),
    dict(dropped_events=-1),dict(identity_failures=True)])
def test_corrupt_terminal_counters_rejected(changes):
    with pytest.raises(ValueError):
        replay(payload(events(),terminal_changes=changes))


def test_duplicate_json_keys_noncanonical_fields_and_missing_terminal_rejected():
    raw=payload(events())
    for changed in (raw.replace(b'"pid":42', b'"pid":42,"pid":42'),
                    raw.replace(b'"pid":42', b'"pid":true'),
                    raw.rsplit(b'\n',2)[0]+b'\n', raw.replace(b'"pid":42', b'"extra":0,"pid":42')):
        with pytest.raises(ValueError):
            replay(changed)


def test_clean_empty_stream_does_not_prove_non_applicability():
    result=replay(payload([]))
    assert result['requests']==[]
    assert result['capture_complete'] is True
    assert result['scheduler_non_applicability_established'] is False


def test_invalid_state_transitions_do_not_publish_a_summary():
    for kind in ('dispatch','scheduler_result','reply_delivery'):
        items=events('succeeded')
        event=next(e for e in items if e['kind']==kind)
        items.insert(items.index(event),copy.deepcopy(event))
        with pytest.raises(ValueError):
            replay(payload(items))
