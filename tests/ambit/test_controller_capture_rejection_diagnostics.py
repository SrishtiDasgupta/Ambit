"""Receiver failures stay visible even when an optional sender already exited."""
from __future__ import annotations

import hashlib
import json
import socket
from types import SimpleNamespace

import pytest

from src.ambit import controller_capture_cli as receiver
from src.ambit.controller_capture import _canonical


RUNTIME = 'a' * 64
SECRET = 'DO_NOT_LOG_SECRET_VALUE'


def proposal(sequence=27):
    return _canonical({'schema_version': 'ambit.controller-capture-proposal/v0.1',
        'action': 'record', 'run_id': 'diagnostic-test',
        'event': {'sequence': sequence, 'kind': 'terminal', 'stage': 'terminal-success',
                  'payload_sha256': 'b' * 64}})


class FailedRecord:
    def __init__(self, failure):
        self.failure = failure
        self.calls = 0

    def record(self, **kwargs):
        self.calls += 1
        raise self.failure


def exchange(monkeypatch, payload, launches, *, sender_closed=False, store=None, peer=(123, 456, 789)):
    # Authentication itself is covered by Linux qualification. Exercise actual
    # framing, dispatch, rejection and closed-peer handling over real sockets.
    monkeypatch.setattr(receiver, 'peer_identity', lambda connection: peer)
    client, server = socket.socketpair()
    try:
        client.sendall(payload)
        if sender_closed:
            client.close()
        receiver._connection(server, SimpleNamespace(runtime_sha256=RUNTIME) if store is None else store, launches)
        if not sender_closed:
            return json.loads(client.recv(4096))
    finally:
        server.close()
        client.close()


@pytest.mark.parametrize('sender_closed', [False, True])
def test_rejected_terminal_reports_cause_without_retry_or_secret_values(monkeypatch, capsys, sender_closed):
    def missing_process():
        try:
            raise FileNotFoundError(2, SECRET, '/secret/' + SECRET)
        except FileNotFoundError as cause:
            raise ValueError(SECRET) from cause
    try:
        missing_process()
    except ValueError as failure:
        launches = FailedRecord(failure)
    payload = proposal()
    response = exchange(monkeypatch, payload, launches, sender_closed=sender_closed)
    captured = capsys.readouterr()
    assert SECRET not in captured.err and captured.out == ''
    report = json.loads(captured.err)
    assert report['schema_version'] == 'ambit.controller-capture-rejection/v0.1'
    assert report['phase'] == 'proposal-record'
    assert report['peer'] == {'pid': 123, 'uid': 456, 'gid': 789}
    assert report['received_payload_sha256'] == hashlib.sha256(payload).hexdigest()
    assert report['received_payload_bytes'] == len(payload)
    assert report['claimed_event'] == {'kind': 'terminal', 'sequence': 27}
    assert report['claimed_run_id_sha256'] == hashlib.sha256(b'diagnostic-test').hexdigest()
    assert report['collector_runtime_sha256'] == RUNTIME
    assert report['accepted_observation'] is False
    assert report['workload_outcome'] == 'not-established'
    assert [item['exception_type'] for item in report['exceptions']] == ['ValueError', 'FileNotFoundError']
    assert report['exceptions'][1]['errno'] == 2
    assert len(captured.err.encode()) < 16384
    assert launches.calls == 1
    if not sender_closed:
        assert response == {'verification': 'fail', 'reason': 'controller-capture-rejected'}


def test_invalid_json_reports_decode_phase_without_dispatch(monkeypatch, capsys):
    launches = FailedRecord(AssertionError('must not dispatch'))
    payload = b'{"secret":"' + SECRET.encode() + b'"\n'
    assert exchange(monkeypatch, payload, launches)['verification'] == 'fail'
    text = capsys.readouterr().err
    assert SECRET not in text
    report = json.loads(text)
    assert report['phase'] == 'decode-request'
    assert report['claimed_event'] is None
    assert report['exceptions'][0]['exception_type'] == 'JSONDecodeError'
    assert launches.calls == 0


def test_successful_optional_record_has_no_rejection_log(monkeypatch, capsys):
    calls = []
    def accepted(**kwargs):
        calls.append(kwargs['payload'])
        return _canonical({'verification': 'pass'})
    response = exchange(monkeypatch, proposal(), SimpleNamespace(record=accepted))
    assert response['verification'] == 'pass'
    assert calls == [proposal()]
    assert capsys.readouterr().err == ''


def test_diagnostic_sink_failure_does_not_change_rejection_response_or_repeat_dispatch(monkeypatch):
    def broken_sink(**kwargs):
        raise OSError('diagnostic sink unavailable')
    monkeypatch.setattr(receiver, '_report_request_rejection', broken_sink)
    launches = FailedRecord(ValueError('invalid identity'))
    response = exchange(monkeypatch, proposal(), launches)
    assert response == {'verification': 'fail', 'reason': 'controller-capture-rejected'}
    assert launches.calls == 1


def test_hostile_selectors_are_not_echoed_and_exception_chain_is_bounded(monkeypatch, capsys):
    failure = ValueError(SECRET)
    last = failure
    for _ in range(20):
        cause = RuntimeError(SECRET)
        last.__cause__ = cause
        last = cause
    last.__cause__ = failure  # Cycles are possible; reporting must terminate.
    payload = _canonical({'schema_version': SECRET, 'action': SECRET,
        'run_id': SECRET * 20, 'event': {'kind': SECRET, 'sequence': True}, 'secret': SECRET})
    launches = FailedRecord(failure)
    exchange(monkeypatch, payload, launches)
    text = capsys.readouterr().err
    assert SECRET not in text
    report = json.loads(text)
    assert len(report['exceptions']) == 4
    assert report['claimed_event'] is None
    assert report['claimed_run_id_sha256'] is None
    assert len(text.encode()) < 16384


@pytest.mark.parametrize('kind', [[], {}, None, 123])
def test_invalid_event_kind_cannot_suppress_the_rejection_diagnostic(monkeypatch, capsys, kind):
    payload = _canonical({'event': {'kind': kind, 'sequence': 27}})
    response = exchange(monkeypatch, payload, FailedRecord(ValueError('invalid request')))
    assert response['verification'] == 'fail'
    report = json.loads(capsys.readouterr().err)
    assert report['claimed_event'] is None
    assert report['exceptions'][0]['exception_type'] == 'ValueError'


def test_missing_process_through_real_transport_keeps_store_empty_and_reports_errno(tmp_path, monkeypatch, capsys):
    from src.ambit.controller_capture_linux import observe_controller_process
    from src.ambit.controller_capture_transport import handle_controller_capture_request
    from tests.ambit.test_controller_capture import store, subject

    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    boot = tmp_path / 'boot-id'
    boot.write_text('11111111-1111-4111-8111-111111111111\n')
    def missing_peer(pid):
        # Run the real stable procfs reader against an absent process directory.
        return observe_controller_process(pid=pid, proc_root=tmp_path / 'absent-proc', boot_id_path=boot)
    def record(**kwargs):
        return handle_controller_capture_request(store=captured, observer=missing_peer, **kwargs)
    payload = _canonical({'schema_version': 'ambit.controller-capture-proposal/v0.1',
        'run_id': frozen.run_id, 'action': 'record',
        'event': {'sequence': 1, 'stage': 'terminal-success', 'kind': 'terminal', 'payload_sha256': 'b' * 64}})
    exchange(monkeypatch, payload, SimpleNamespace(record=record), sender_closed=True, store=captured,
             peer=(1234, frozen.execution_uid, frozen.execution_uid))
    report = json.loads(capsys.readouterr().err)
    assert any(item['exception_type'] == 'FileNotFoundError' and item['errno'] == 2
               for item in report['exceptions'])
    assert report['claimed_event']['sequence'] == 1
    assert len(captured._load(frozen.run_id)[1]) == 0
    assert not (captured._root(frozen.run_id) / 'SHA256SUMS').exists()
