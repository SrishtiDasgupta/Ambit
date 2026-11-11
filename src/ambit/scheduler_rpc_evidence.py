"""Closed scheduler request lifecycle contract; not a platform authority source.

Replays explicit producer-local incarnations. No identity is inferred from a
pointer, UID, path, endpoint, timestamp, or process name. Admission requires a
separately qualified producer, semantics adapter and client-binding mechanism.
"""
from __future__ import annotations

import hashlib
import json
import re

SCHEMA = 'ambit.scheduler-rpc-evidence/v0.1'
_MAX_BYTES = 64 * 1024 * 1024
_MAX_RECORDS = 100_000
_FIELDS = {
    'connection_open': {'connection_id'},
    'connection_close': {'connection_id'},
    'request_received': {'connection_id', 'request_id', 'ordinal', 'message_type', 'protocol_version'},
    'authentication': {'request_id', 'decision'},
    'dispatch': {'request_id'},
    'scheduler_result': {'request_id', 'outcome', 'result_code'},
    'reply_delivery': {'request_id', 'outcome'},
    'request_end': {'request_id'},
}


def _integer(value: object, minimum: int = 0, maximum: int = 2**63-1) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('invalid integer in RPC evidence')


def _digest(value: object) -> None:
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('invalid RPC evidence digest')


def _text(value: object) -> None:
    if (not isinstance(value, str) or not 1 <= len(value) <= 256
            or any(ord(c) < 33 or ord(c) > 126 for c in value)):
        raise ValueError('invalid RPC evidence identity')


def _fields(value: object, fields: set[str]) -> None:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError('RPC record fields disagree')


def _service(value: object) -> None:
    _fields(value, {'host', 'boot_id', 'invocation_id', 'pid', 'start_ticks', 'network_namespace'})
    for key in ('host', 'boot_id', 'invocation_id'):
        _text(value[key])
    for key in ('pid', 'start_ticks', 'network_namespace'):
        _integer(value[key], 1)


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate RPC JSON key')
        result[key] = value
    return result


def _decode(payload: bytes) -> list[dict]:
    if not isinstance(payload, bytes) or not 0 < len(payload) <= _MAX_BYTES or not payload.endswith(b'\n'):
        raise ValueError('RPC stream size or framing is invalid')
    lines = payload.splitlines(keepends=True)
    if not 2 <= len(lines) <= _MAX_RECORDS + 2:
        raise ValueError('RPC stream record count is invalid')
    records = []
    for line in lines:
        try:
            record = json.loads(line, object_pairs_hook=_unique)
            canonical = (json.dumps(record, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=True, allow_nan=False)+'\n').encode()
        except (ValueError, UnicodeError, TypeError, RecursionError) as exc:
            raise ValueError('invalid RPC JSON record') from exc
        if not isinstance(record, dict) or canonical != line:
            raise ValueError('noncanonical RPC JSON record')
        records.append(record)
    return records


def replay_scheduler_rpc_stream(payload: bytes, *, expected_sha256: str,
                                expected_service: dict, expected_abi_sha256: str,
                                expected_runtime_sha256: str,
                                expected_semantics_sha256: str) -> dict:
    """Validate pinned represented evidence and return a non-admitted summary.

    Connection IDs equal their open sequence, request IDs their receive sequence.
    IDs never recycle within a producer stream. Source digest plus sequence is
    the external reference namespace; interleaved requests need no time join.
    Scheduler outcomes are explicit adapter assertions, not derived from send
    status or authentication. All client attribution remains unresolved here.
    """
    for pin in (expected_sha256, expected_abi_sha256, expected_runtime_sha256, expected_semantics_sha256):
        _digest(pin)
    _service(expected_service)
    if not isinstance(payload, bytes) or hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ValueError('RPC stream digest disagrees')
    records = _decode(payload)
    context, terminal = records[0], records[-1]
    _fields(context, {'record_kind', 'schema_version', 'service', 'producer_instance_id',
                      'abi_sha256', 'runtime_sha256', 'semantics_sha256'})
    _service(context['service'])
    _text(context['producer_instance_id'])
    if (context['record_kind'] != 'context' or context['schema_version'] != SCHEMA
            or context['service'] != expected_service or context['abi_sha256'] != expected_abi_sha256
            or context['runtime_sha256'] != expected_runtime_sha256
            or context['semantics_sha256'] != expected_semantics_sha256):
        raise ValueError('RPC context or external identity pin disagrees')
    _fields(terminal, {'record_kind', 'events_observed', 'events_written', 'dropped_events',
                       'identity_failures', 'write_failures'})
    if terminal['record_kind'] != 'terminal':
        raise ValueError('RPC terminal is missing')
    for key in set(terminal)-{'record_kind'}:
        _integer(terminal[key])
    if (terminal['events_written'] != len(records)-2
            or terminal['events_observed'] != terminal['events_written']+terminal['dropped_events']):
        raise ValueError('RPC terminal accounting disagrees')
    clean = not any(terminal[k] for k in ('dropped_events', 'identity_failures', 'write_failures'))
    connections, requests = {}, {}
    for sequence, event in enumerate(records[1:-1], 1):
        kind = event.get('kind')
        if not isinstance(kind, str) or kind not in _FIELDS:
            raise ValueError('unsupported RPC event kind')
        _fields(event, {'record_kind', 'sequence', 'kind'} | _FIELDS[kind])
        _integer(event['sequence'], 1)
        if event['record_kind'] != 'event' or event['sequence'] != sequence:
            raise ValueError('RPC event sequence disagrees')
        if kind == 'connection_open':
            identity = event['connection_id']
            _integer(identity, 1)
            if identity != sequence or identity in connections:
                raise ValueError('RPC connection incarnation disagrees')
            connections[identity] = dict(open=True, ordinal=0, active=set())
            continue
        if kind in ('connection_close', 'request_received'):
            identity = event['connection_id']
            _integer(identity, 1)
            connection = connections.get(identity)
            if connection is None or not connection['open']:
                raise ValueError('RPC connection is unknown or closed')
            if kind == 'connection_close':
                if connection['active']:
                    raise ValueError('RPC connection closed with unterminated requests')
                connection['open'] = False
                continue
            identity = event['request_id']
            _integer(identity, 1)
            _integer(event['ordinal'], 1)
            _integer(event['message_type'], 0, 65535)
            _integer(event['protocol_version'], 0, 65535)
            if identity != sequence or identity in requests or event['ordinal'] != connection['ordinal']+1:
                raise ValueError('RPC request incarnation or ordinal disagrees')
            connection['ordinal'] = event['ordinal']
            connection['active'].add(identity)
            requests[identity] = dict(request_id=identity, connection_id=event['connection_id'],
                ordinal=event['ordinal'], message_type=event['message_type'],
                protocol_version=event['protocol_version'], authentication='unknown',
                dispatched=False, scheduler_outcome='unknown', result_code=None,
                reply_outcome='unknown', ended=False, source_sequences=[sequence],
                stages=set())
            continue
        identity = event['request_id']
        _integer(identity, 1)
        request = requests.get(identity)
        if request is None or request['ended'] or kind in request['stages']:
            raise ValueError('RPC request is unknown, ended or has duplicate stage')
        if kind == 'authentication':
            if (event['decision'] not in ('accepted', 'rejected', 'unknown')
                    or request['dispatched'] or 'reply_delivery' in request['stages']):
                raise ValueError('invalid RPC authentication transition')
            request['authentication'] = event['decision']
        elif kind == 'dispatch':
            if (request['authentication'] != 'accepted'
                    or request['stages'] & {'reply_delivery', 'scheduler_result'}):
                raise ValueError('RPC dispatch lacks accepted authentication or follows reply')
            request['dispatched'] = True
        elif kind == 'scheduler_result':
            if (request['authentication'] != 'accepted' or 'reply_delivery' in request['stages']
                    or event['outcome'] not in ('succeeded', 'failed', 'denied', 'unknown')):
                raise ValueError('invalid scheduler result transition')
            if not request['dispatched'] and event['outcome'] not in ('denied', 'unknown'):
                raise ValueError('non-denial scheduler result requires dispatch')
            if event['result_code'] is not None:
                _integer(event['result_code'], -(2**31), 2**32-1)
            elif event['outcome'] != 'unknown':
                raise ValueError('known scheduler result requires retained result code')
            request['scheduler_outcome'] = event['outcome']
            request['result_code'] = event['result_code']
        elif kind == 'reply_delivery':
            if event['outcome'] not in ('delivered', 'failed', 'unknown'):
                raise ValueError('invalid reply delivery outcome')
            request['reply_outcome'] = event['outcome']
        elif kind == 'request_end':
            request['ended'] = True
            connections[request['connection_id']]['active'].remove(identity)
        request['stages'].add(kind)
        request['source_sequences'].append(sequence)
    complete = clean and all(not c['open'] for c in connections.values()) and all(r['ended'] for r in requests.values())
    result = []
    for request in requests.values():
        request.pop('stages')
        request.update(source_sha256=expected_sha256, client_attribution='unresolved',
            outcome_uncertain=request['scheduler_outcome'] == 'unknown',
            evidence_uncertain=not complete)
        result.append(request)
    return dict(schema_version='ambit.scheduler-rpc-contract-replay/v0.1',
        source_sha256=expected_sha256, context=context, requests=result, terminal=terminal,
        capture_complete=complete, trace_quality='clean' if complete else 'incomplete',
        measurement_admissible=False, platform_qualified=False,
        scheduler_non_applicability_established=False)
